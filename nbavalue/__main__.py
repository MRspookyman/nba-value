"""CLI: python -m nbavalue {report,predict,ratings,account}"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

import pandas as pd

from . import nba_data
from .bets import PENDING, SETTLE_DELAY, STATUSES, BetBook, find_pick, linescores_loader, summary
from .config import Config, load_config
from .html_report import write_bets_html, write_html
from .injuries import build_injuries, fetch_injuries
from .lineup import LINEUP_PREV_SEASONS, LineupModel, Lineups
from .matchup import MatchupStats
from .oddspapi import OddsPapi, OddsPapiError
from .player_model import PlayerModel
from .probability import norm_cdf
from .selection import Rules, bankroll_state, daily_plan, grade_frame, phase
from .store import Store
from .team_model import GamePrediction, TeamModel
from .value import (LOCAL_TZ, RunStats, ValueSettings, adjust_for_injuries, build_contexts, check_spread_sign,
                    evaluate, game_cards)


def _now_et() -> pd.Timestamp:
    """Los game logs usan fechas de la costa este sin zona horaria."""
    return pd.Timestamp.now(tz="America/New_York").tz_localize(None)


def _models(cfg: Config, refresh: bool):
    sched = nba_data.schedule(cfg, refresh)
    teams = nba_data.teams_from_schedule(sched)
    asof = _now_et()
    tlogs, plogs = nba_data.team_logs(cfg, refresh), nba_data.player_logs(cfg, refresh)
    return sched, teams, TeamModel(tlogs, asof), PlayerModel(plogs, asof), tlogs, plogs, asof


def _lineups(cfg: Config, tlogs: pd.DataFrame, plogs: pd.DataFrame, asof) -> tuple[Lineups | None, str | None]:
    """Modelo de alineaciones con la temporada actual y las dos anteriores (si stats.nba.com responde)."""
    try:
        past = nba_data.previous_seasons(cfg.season, LINEUP_PREV_SEASONS)
        all_t = pd.concat([nba_data.team_logs(cfg, season=s) for s in past] + [tlogs])
        all_p = pd.concat([nba_data.player_logs(cfg, season=s) for s in past] + [plogs])
        return Lineups(LineupModel.from_nba_logs(all_t, all_p, asof), plogs, asof), None
    except Exception as exc:  # noqa: BLE001 - sin él se sigue con el modelo de equipos
        return None, f"Sin modelo de alineaciones ({exc}); solo modelo de equipos"


def _injuries(store: Store, teams, plogs, pm: PlayerModel, asof) -> tuple[dict, str | None]:
    raw, warning = fetch_injuries(store)
    return build_injuries(raw, teams, plogs, pm, asof), warning


def cmd_predict(cfg: Config, args) -> None:
    sched, teams, tm, pm, tlogs, plogs, asof = _models(cfg, args.refresh)
    store = Store(cfg.data_dir / "nbavalue.sqlite")
    injuries, inj_warning = _injuries(store, teams, plogs, pm, asof)
    lineups, lu_warning = _lineups(cfg, tlogs, plogs, asof)
    for w in (inj_warning, lu_warning):
        if w:
            print(f"[aviso] {w}")
    now = pd.Timestamp.now(tz="UTC")
    upcoming = sched[(sched["start_utc"] >= now) & (sched["start_utc"] <= now + pd.Timedelta(hours=args.hours))]
    upcoming = upcoming.sort_values("start_utc")
    rows = []
    for g in upcoming.itertuples():
        try:
            base = tm.predict(g.home_id, g.away_id, g.date_et)
        except KeyError:
            continue
        p, adj = adjust_for_injuries(base, g.home_id, g.away_id, injuries, lineups)
        m = p.home_pts - p.away_pts
        rows.append({
            "inicio": g.start_utc.tz_convert(LOCAL_TZ).strftime("%d/%m %H:%M"),
            "partido": f"{g.away_tri} @ {g.home_tri}",
            "pts_visit": round(p.away_pts, 1), "pts_local": round(p.home_pts, 1),
            "spread_local": round(-m, 1), "total": round(p.home_pts + p.away_pts, 1),
            "P_local": f"{norm_cdf(m / p.margin_sd):.1%}",
            "bajas(pts)": f"{g.away_tri} -{adj[g.away_id]:.1f} / {g.home_tri} -{adj[g.home_id]:.1f}",
            "b2b": "/".join(t for t, b in ((g.away_tri, tm.is_b2b(g.away_id, g.date_et)),
                                           (g.home_tri, tm.is_b2b(g.home_id, g.date_et))) if b),
        })
    spread = GamePrediction(0.0, 0.0, tm.sd, tm.rho)
    print(f"Modelo ajustado con {tm.games_used} partidos | ventaja local {tm.home_advantage_pts:.1f} pts | "
          f"sd margen {spread.margin_sd:.1f} | sd total {spread.total_sd:.1f} | lesiones: ESPN")
    print(pd.DataFrame(rows).to_string(index=False) if rows else f"No hay partidos en las próximas {args.hours} h")


def cmd_ratings(cfg: Config, args) -> None:
    _, teams, tm, *_ = _models(cfg, args.refresh)
    print(tm.ratings(teams).round(1).to_string())


def cmd_account(cfg: Config, args) -> None:
    store = Store(cfg.data_dir / "nbavalue.sqlite")
    api = OddsPapi(cfg.oddspapi_key, store, cfg.monthly_budget)
    sub = api.subscription()
    used, limit = api.usage()
    print(f"Peticiones usadas: {used}/{limit} (presupuesto local {cfg.monthly_budget})")
    books = sub.get("bookmakers") or {}
    print(f"Casas en el plan: {len(books) or 'todas'}")
    for slug in (cfg.bet_bookmaker, cfg.bet_bookmaker_fallback, cfg.ref_bookmaker):
        real = api.resolve_bookmaker(slug)
        print(f"  {slug:12s} -> {real or 'NO disponible'}"
              + (f" | props: {'sí' if api.has_player_props(real) else 'no'}" if real and books else ""))


def cmd_report(cfg: Config, args) -> None:
    sched, teams, tm, pm, tlogs, plogs, asof = _models(cfg, args.refresh)
    store = Store(cfg.data_dir / "nbavalue.sqlite")
    api = OddsPapi(cfg.oddspapi_key, store, cfg.monthly_budget)
    cache_min = 0 if args.refresh_odds else cfg.odds_cache_minutes
    markets = api.markets()
    participants = api.participants()

    bet_slug, bet = None, []
    for wanted in dict.fromkeys((cfg.bet_bookmaker, cfg.bet_bookmaker_fallback)):
        slug = api.resolve_bookmaker(wanted)
        if slug is None:
            continue
        bet = api.odds_by_tournament(cfg.tournament_id, slug, cache_min)
        if any((f.get("bookmakerOdds") or {}).get(slug) for f in bet):
            bet_slug = slug
            break
        print(f"[aviso] {slug} no tiene cuotas NBA ahora mismo")
    if bet_slug is None:
        sys.exit("Ninguna casa principal tiene cuotas NBA disponibles en este momento.")

    refs: list[tuple[str, list[dict]]] = []
    for wanted in ([] if args.no_ref else [s.strip() for s in cfg.ref_bookmaker.split(",") if s.strip()]):
        slug = api.resolve_bookmaker(wanted)
        if slug is None:
            print(f"[aviso] referencia {wanted} no disponible en tu plan")
            continue
        data = api.odds_by_tournament(cfg.tournament_id, slug, cache_min)
        if any((f.get("bookmakerOdds") or {}).get(slug) for f in data):
            refs.append((slug, data))
        else:
            print(f"[aviso] referencia {slug} sin cuotas NBA")
    ref_label = " + ".join(slug for slug, _ in refs) or None

    if any(str(f[f"participant{s}Id"]) not in participants for f in bet for s in (1, 2)):
        participants = api.participants(refresh=True)

    stats = RunStats()
    injuries, inj_warning = _injuries(store, teams, plogs, pm, asof)
    lineups, lu_warning = _lineups(cfg, tlogs, plogs, asof)
    stats.warnings += [w for w in (inj_warning, lu_warning) if w]
    matchup = MatchupStats(tlogs, asof)
    sign, agree, disagree = check_spread_sign(bet, bet_slug, markets)
    if sign < 0:
        stats.warnings.append(f"Convención de hándicap invertida detectada ({disagree} vs {agree}); se corrige el signo")
    bank, rules, ph = _bank_state(cfg, store)
    settings = ValueSettings(cfg.model_weight, cfg.kelly_fraction, bank["actual"], sign)
    now = pd.Timestamp.now(tz="UTC")
    ctxs = build_contexts(bet, participants, sched, teams, tm, now, args.hours, stats, injuries, lineups)
    df = evaluate(bet, bet_slug, refs, markets, ctxs, pm, matchup, settings, stats)
    cards = game_cards(ctxs, teams, tm, matchup)

    used, limit = api.usage()
    print(f"Casa: {bet_slug} | referencia: {ref_label or '-'} | partidos: {len(ctxs)} | "
          f"peticiones OddsPapi: {used}/{limit}")
    if bet_slug and not api.has_player_props(bet_slug) and (api.subscription().get("bookmakers") or {}):
        print("[info] Tu plan no incluye props de jugadores para esta casa; solo se analizan mercados de equipo.")
    for w in stats.warnings:
        print(f"[aviso] {w}")
    print("Selecciones: " + ", ".join(f"{k}={v}" for k, v in sorted(stats.counts.items())))
    _print_injuries(cards)
    if df.empty:
        print("Sin cuotas que analizar.")
        (cfg.reports_dir / "index.html").write_text(
            f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>Apuestas con valor NBA</title><body style="font-family:system-ui;padding:24px">'
            f'<h1>Apuestas con valor NBA</h1><p>{pd.Timestamp.now(tz=LOCAL_TZ).strftime("%d/%m/%Y %H:%M")}: '
            f'bet365 no tiene cuotas NBA en las próximas {args.hours:g} h. Hoy no hay plan.</p>'
            f'<p><a href="apuestas.html">Mis apuestas</a></p></body>', encoding="utf-8")
        return

    min_ev = cfg.min_ev if args.min_ev is None else args.min_ev
    df = grade_frame(df.sort_values("EV", ascending=False), rules)
    plan = daily_plan(df, rules, bank, ph["notas"])
    df["stake_plan"] = plan["stake"].reindex(df.index)
    stamp = pd.Timestamp.now().strftime("%Y%m%d_%H%M")
    out = cfg.reports_dir / f"value_{stamp}.csv"
    df.to_csv(out, index=False, encoding="utf-8-sig")
    meta = (f"{pd.Timestamp.now(tz=LOCAL_TZ).strftime('%d/%m/%Y %H:%M')} | {bet_slug} frente a {ref_label or 'solo modelo'} "
            f"| {len(ctxs)} partidos | {len(df)} cuotas analizadas")
    html = write_html(df, out.with_suffix(".html"), meta, min_ev, cfg.max_odds, bet_slug, cards,
                      {"banca": bank, "fase": ph, "kelly": cfg.kelly_fraction, "peso_modelo": cfg.model_weight})
    shutil.copyfile(html, cfg.reports_dir / "index.html")  # última versión, enlazada desde el panel de apuestas

    _print_plan(plan, bank, ph)
    view = df if args.all else df[(df["EV"] >= min_ev) & (df["cuota"] <= cfg.max_odds)]
    # Sin ninguna probabilidad de mercado el EV depende solo del modelo (no ve lesiones ni minutos): se ocultan
    # salvo que se pidan con --source modelo.
    sources = args.source or ["modelo+ref", "modelo+casa", "ref"]
    if not args.all:
        view = view[view["fuente"].isin(sources) & (view["nota"] != "X") & ~view.index.isin(plan.index)]
    view = view.sort_values(["score", "EV"], ascending=False).head(args.top)
    print(f"\nOtras apuestas no descartadas con EV >= {min_ev:.1%} (cuota <= {cfg.max_odds}), por puntuación: "
          f"{len(view)}\n")
    if not view.empty:
        pct = lambda x: "" if pd.isna(x) else f"{x:.1%}"  # noqa: E731
        cols = ["id", "nota", "score", "partido", "mercado", "seleccion", "cuota", "p", "EV", "stake", "fuente",
                "casa_ref", "aviso"]
        print(view[cols].to_string(index=False, formatters={"p": pct, "EV": pct, "cuota": lambda x: f"{x:.2f}"}))
    print("\nPara guardar una apuesta: python -m nbavalue bet add <id> [--stake <€>] [--odds <cuota real>]")
    print(f"\nInforme completo: {html}  (CSV: {out})")
    if not args.no_open:
        webbrowser.open(html.resolve().as_uri())


def _rules(cfg: Config) -> Rules:
    return Rules(min_ev=cfg.min_ev, max_odds=cfg.max_odds, kelly_fraction=cfg.kelly_fraction,
                 min_stake=cfg.min_stake, max_picks=cfg.max_picks, max_exposure=cfg.max_exposure,
                 validation_bets=cfg.validation_bets)


def _bank_state(cfg: Config, store: Store) -> tuple[dict, Rules, dict]:
    bets = BetBook(store).frame()
    bank = bankroll_state(bets, cfg.initial_bankroll)
    rules = _rules(cfg)
    return bank, rules, phase(bets, bank, rules)


def _print_plan(plan: pd.DataFrame, bank: dict, ph: dict) -> None:
    print(f"\nBanca: {bank['actual']:.2f} € (inicial {bank['inicial']:.2f} €, máximo {bank['maximo']:.2f} €, "
          f"en juego {bank['en_juego']:.2f} €) | {ph['fase']}")
    for r in ph["revisiones"]:
        print(f"[revisión] {r}")
    if plan.empty:
        print("Plan del día: ninguna apuesta cumple los criterios. Hoy no se apuesta.")
        return
    print(f"\nPLAN DEL DÍA: {len(plan)} apuestas, {plan['stake'].sum():.2f} € en total, "
          f"ganancia esperada {plan['ganancia_esperada'].sum():+.2f} €")
    for r in plan.itertuples():
        print(f"\n  [{r.nota} {r.score}] {r.id}  {r.partido} · {r.seleccion} ({r.mercado}) @ {r.cuota:.2f}"
              f"  stake {r.stake:.2f} €  EV {r.EV:+.1%}  P {r.p:.0%}")
        for txt in filter(None, r.a_favor.split(" | ")):
            print(f"      + {txt}")
        for txt in filter(None, r.en_contra.split(" | ")):
            print(f"      - {txt}")


def _print_injuries(cards: list[dict]) -> None:
    """Resumen por partido de las bajas que mueven el modelo (impacto > 0)."""
    print("\nLesiones (ESPN) que ajustan el modelo:")
    for c in cards:
        parts = []
        for t in c["equipos"]:
            hurt = [b for b in t["bajas"] if b["impacto"] > 0]
            if hurt:
                names = ", ".join(f"{b['jugador']} ({b['estado']}, {b['impacto']:.1f})" for b in hurt)
                parts.append(f"{t['tri']} -{t['ajuste_lesiones']:.1f} pts: {names}")
        p = c["pred"]
        moved = f" | total {p['visit_base'] + p['local_base']:.1f} -> {p['total']:.1f}" if parts else ""
        print(f"  {c['partido']}: " + ("; ".join(parts) if parts else "sin bajas relevantes") + moved)


def cmd_show(cfg: Config, args) -> None:
    reports = sorted(cfg.reports_dir.glob("value_*.html"))
    if not reports:
        sys.exit("Todavía no hay informes. Ejecuta: python -m nbavalue report")
    print(f"Abriendo {reports[-1]}")
    webbrowser.open(reports[-1].resolve().as_uri())


def cmd_bet(cfg: Config, args) -> None:
    book = BetBook(Store(cfg.data_dir / "nbavalue.sqlite"))
    if args.action == "add":
        pick = find_pick(cfg.reports_dir, args.pick_id)
        if pick is None:
            sys.exit(f"No encuentro la selección {args.pick_id} en los informes de {cfg.reports_dir}")
        stake = args.stake
        if stake is None:
            stake = pick.get("stake_plan") if pd.notna(pick.get("stake_plan")) else pick.get("stake")
            if not stake or pd.isna(stake) or stake <= 0:
                sys.exit("Esta selección no tiene stake recomendado (no tiene valor); indica --stake")
        bet_id = book.add(pick, float(stake), args.odds)
        price = args.odds or pick["cuota"]
        print(f"Apuesta #{bet_id} guardada: {pick['partido']} · {pick['seleccion']} ({pick['mercado']}) "
              f"@ {price:.2f}, {float(stake):.2f} € · nota {pick.get('nota', '?')}")
    elif args.action == "settle":
        book.set_result(args.bet_id, args.estado, "manual")
        print(f"Apuesta #{args.bet_id} marcada como {args.estado}")
    elif args.action == "remove":
        print(f"Apuesta #{args.bet_id} borrada" if book.remove(args.bet_id) else f"No existe la apuesta #{args.bet_id}")


def _settle_and_panel(cfg: Config, store: Store) -> tuple[pd.DataFrame, dict, dict, dict, Path]:
    """Liquida las pendientes terminadas, completa cuotas de cierre y escribe el panel de apuestas."""
    book = BetBook(store)
    df = book.frame()
    now = pd.Timestamp.now(tz="UTC")
    due = df[(df["estado"] == PENDING) & (pd.to_datetime(df["inicio_utc"], utc=True) + SETTLE_DELAY <= now)]
    if not due.empty:
        tlogs, plogs = nba_data.team_logs(cfg), nba_data.player_logs(cfg)
        if not due["game_id"].isin(tlogs["GAME_ID"]).all():  # partidos recién terminados: datos frescos
            tlogs, plogs = nba_data.team_logs(cfg, refresh=True), nba_data.player_logs(cfg, refresh=True)
        for note in book.settle_pending(tlogs, plogs, linescores_loader(store)):
            print(f"[info] {note}")
    if cfg.oddspapi_key and not df.empty:
        book.fill_closing_odds(OddsPapi(cfg.oddspapi_key, store, cfg.monthly_budget))
    df = book.frame()
    s = summary(df)
    bank = bankroll_state(df, cfg.initial_bankroll)
    ph = phase(df, bank, _rules(cfg))
    html = write_bets_html(df, s, cfg.reports_dir / "apuestas.html", bank, ph)
    return df, s, bank, ph, html


def cmd_bets(cfg: Config, args) -> None:
    df, s, bank, ph, html = _settle_and_panel(cfg, Store(cfg.data_dir / "nbavalue.sqlite"))
    if df.empty:
        sys.exit("Aún no has guardado apuestas. Usa: python -m nbavalue bet add <ID>")
    clv = "–" if s["clv"] is None else f"{s['clv']:+.1%}"
    print(f"Apuestas: {s['apuestas']} ({s['liquidadas']} liquidadas, {s['pendientes']} pendientes, "
          f"{s['pendiente_en_juego']:.2f} € en juego)")
    print(f"Apostado {s['apostado']:.2f} € | beneficio {s['beneficio']:+.2f} € | ROI {s['roi']:+.1%} | "
          f"acierto {s['acierto']:.0%} | beneficio esperado {s['beneficio_esperado']:+.2f} € | CLV medio {clv}")
    print(f"Banca: {bank['actual']:.2f} € (inicial {bank['inicial']:.2f} €, máximo {bank['maximo']:.2f} €, "
          f"caída {bank['caida']:.0%}) | {ph['fase']}")
    for r in ph["revisiones"]:
        print(f"[revisión] {r}")
    cols = ["id", "nota", "inicio_utc", "partido", "seleccion", "cuota", "stake", "estado", "resultado", "beneficio",
            "cuota_cierre"]
    print(df[cols].tail(args.last).to_string(index=False))
    print(f"\nPanel de apuestas: {html}")
    if not args.no_open:
        webbrowser.open(html.resolve().as_uri())


def cmd_daily(cfg: Config, args) -> None:
    """Ejecución diaria: liquida apuestas, genera el informe y lo publica en GitHub Pages (carpeta docs/)."""
    print(f"=== {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')} ejecución diaria")
    _settle_and_panel(cfg, Store(cfg.data_dir / "nbavalue.sqlite"))
    report_args = argparse.Namespace(hours=cfg.hours_ahead, min_ev=None, top=15, all=False, source=None,
                                     no_ref=False, refresh_odds=False, refresh=True, no_open=True)
    cmd_report(cfg, report_args)
    if not args.no_publish:
        publish(cfg)


def cmd_backtest(cfg: Config, args) -> None:
    """Backtest del modelo de equipos con resultados y líneas de cierre de ESPN (ver nbavalue/backtest.py)."""
    import os

    from . import backtest, espn

    season = args.season or cfg.season
    store = Store(cfg.data_dir / "nbavalue.sqlite")
    print(f"Descargando la temporada {season} de ESPN (la primera vez tarda unos minutos)...")
    games = espn.season_games(store, season)
    with_lines = sum(g["total"] is not None for g in games)
    print(f"{len(games)} partidos con estadísticas, {with_lines} con línea de total")
    if args.export:
        espn.export(games, args.export, season)
        print(f"Exportado a {args.export}")
        return
    df = backtest.walk_forward(espn.team_logs_from_games(games), games)
    if df.empty:
        sys.exit("No hay partidos suficientes para el backtest.")
    md = backtest.report(df, season, cfg.model_weight, cfg.min_ev)
    out = cfg.reports_dir / f"backtest_{season}.md"
    out.write_text(md, encoding="utf-8")
    df.to_csv(out.with_suffix(".csv"), index=False, encoding="utf-8-sig")
    print(md)
    print(f"\nGuardado en {out} (y el detalle por partido en {out.with_suffix('.csv')})")
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(md + "\n")


def cmd_backtest_odds(cfg: Config, args) -> None:
    """Backtest con las cuotas históricas reales de bet365 y Betfair (ver nbavalue/backtest_cuotas.py)."""
    from . import backtest_cuotas

    sched = nba_data.schedule(cfg, args.refresh)
    teams = nba_data.teams_from_schedule(sched)
    tlogs = nba_data.team_logs(cfg, args.refresh)
    api = OddsPapi(cfg.oddspapi_key, Store(cfg.data_dir / "nbavalue.sqlite"), cfg.monthly_budget)
    markets = api.markets()
    hist = cfg.data_dir / "historical"
    if not args.no_fetch:
        since = pd.Timestamp(args.since) if args.since else tlogs["GAME_DATE"].min()
        print("Descargando historial de cuotas (gratis, ~11 s por partido nuevo)...")
        print(f"Partidos nuevos: {backtest_cuotas.fetch(api, markets, cfg.tournament_id, since, hist)}")
    rows = backtest_cuotas.build_rows(hist, tlogs, teams, markets, args.decision_hours)
    if rows.empty:
        sys.exit("No hay partidos con historial de cuotas para el backtest")
    print(f"\nPrecisión {args.decision_hours:g} h antes del inicio, línea principal (log loss, menor es mejor). "
          f"w = peso del modelo en la mezcla con bet365 sin margen:")
    print(backtest_cuotas.accuracy(rows).round(4).to_string())
    print("\nEV al cierre (CLV) de apostar en bet365 cuando la probabilidad da EV ≥ umbral. "
          "Fila '—' = apostar todo (lo que cuesta el margen):")
    print(backtest_cuotas.strategies(rows).round(3).to_string(index=False))


def publish(cfg: Config) -> None:
    """Copia la página del día y el panel a docs/ y los sube al repositorio (GitHub Pages sirve docs/)."""
    git = ["git", "-C", str(Path.cwd())]
    # Trae antes los cambios de GitHub (código o página subidos desde otro sitio) para que el push no falle.
    if subprocess.run([*git, "pull", "--ff-only", "--quiet"]).returncode != 0:
        print("[aviso] git pull no pudo avanzar sin conflictos; se intentará integrar después del commit")
    site = Path("docs")
    site.mkdir(exist_ok=True)
    for name in ("index.html", "apuestas.html"):
        src = cfg.reports_dir / name
        if src.exists():
            shutil.copyfile(src, site / name)
    (site / ".nojekyll").touch()
    subprocess.run([*git, "add", "docs"], check=True)
    if subprocess.run([*git, "diff", "--cached", "--quiet"]).returncode == 0:
        print("Publicación: sin cambios")
        return
    stamp = pd.Timestamp.now().strftime("%Y-%m-%d %H:%M")
    subprocess.run([*git, "commit", "-m", f"Informe diario {stamp}", "--", "docs"], check=True)
    if subprocess.run([*git, "push"]).returncode != 0:
        # Alguien subió algo mientras tanto: se integra (en docs/ manda la página recién generada) y se reintenta.
        subprocess.run([*git, "pull", "--rebase", "-X", "theirs"], check=True)
        subprocess.run([*git, "push"], check=True)
    print("Publicación: subida a GitHub")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="nbavalue", description="Value betting NBA con datos y cuotas gratuitos")
    sub = ap.add_subparsers(dest="cmd", required=True)

    rep = sub.add_parser("report", help="Busca apuestas con valor en bet365 (unas 4 peticiones de OddsPapi)")
    rep.add_argument("--hours", type=float, default=None, help="Horizonte en horas (por defecto HOURS_AHEAD)")
    rep.add_argument("--min-ev", type=float, default=None, help="EV mínimo, p. ej. 0.05")
    rep.add_argument("--top", type=int, default=40)
    rep.add_argument("--all", action="store_true", help="Muestra todas las selecciones, también sin valor")
    rep.add_argument("--source", nargs="+", choices=["modelo+ref", "modelo+casa", "modelo", "ref"],
                     help="Filtra por origen de la probabilidad")
    rep.add_argument("--no-ref", action="store_true", help="No pide la casa de referencia (ahorra 1 petición)")
    rep.add_argument("--refresh-odds", action="store_true", help="Ignora la caché de cuotas")
    rep.add_argument("--refresh", action="store_true", help="Vuelve a descargar estadísticas NBA")
    rep.add_argument("--no-open", action="store_true", help="No abre el informe HTML en el navegador")

    pre = sub.add_parser("predict", help="Predicciones del modelo para los próximos partidos (sin cuotas)")
    pre.add_argument("--hours", type=float, default=None)
    pre.add_argument("--refresh", action="store_true")

    rat = sub.add_parser("ratings", help="Ratings ataque/defensa/ritmo ajustados por rival")
    rat.add_argument("--refresh", action="store_true")

    sub.add_parser("account", help="Cuota usada y casas disponibles en OddsPapi (no consume peticiones)")
    sub.add_parser("show", help="Abre en el navegador el último informe HTML")

    bet = sub.add_parser("bet", help="Guarda, liquida o borra una apuesta")
    bet_sub = bet.add_subparsers(dest="action", required=True)
    add = bet_sub.add_parser("add", help="Guarda una apuesta a partir del ID del informe")
    add.add_argument("pick_id", help="ID de la selección (columna id del informe)")
    add.add_argument("--stake", type=float, help="Importe apostado en € (por defecto, el del plan del día)")
    add.add_argument("--odds", type=float, help="Cuota a la que apostaste, si no es la del informe")
    st = bet_sub.add_parser("settle", help="Liquida a mano una apuesta")
    st.add_argument("bet_id", type=int)
    st.add_argument("estado", choices=list(STATUSES))
    rm = bet_sub.add_parser("remove", help="Borra una apuesta")
    rm.add_argument("bet_id", type=int)

    bets = sub.add_parser("bets", help="Liquida las apuestas terminadas y muestra el balance")
    bets.add_argument("--last", type=int, default=20, help="Apuestas a listar en consola")
    bets.add_argument("--no-open", action="store_true", help="No abre el panel en el navegador")

    daily = sub.add_parser("daily", help="Ejecución diaria: liquida, genera el informe y lo publica en GitHub Pages")
    daily.add_argument("--no-publish", action="store_true", help="No sube la página a GitHub")

    bt = sub.add_parser("backtest", help="Backtest del modelo con resultados y líneas de cierre de ESPN")
    bt.add_argument("--season", help="Temporada, p. ej. 2025-26 (por defecto la actual)")
    bt.add_argument("--export", help="Solo descarga y guarda la temporada en CSV en esta carpeta")

    bo = sub.add_parser("backtest-cuotas",
                        help="Backtest con cuotas históricas de bet365 y Betfair: precisión y EV al cierre (1 petición)")
    bo.add_argument("--since", help="Fecha inicial AAAA-MM-DD (por defecto, inicio de temporada)")
    bo.add_argument("--decision-hours", type=float, default=7.0,
                    help="Horas antes del inicio a las que se decide la apuesta (informe de las 18:00 ≈ 7)")
    bo.add_argument("--no-fetch", action="store_true", help="Usa solo el historial ya descargado")
    bo.add_argument("--refresh", action="store_true", help="Vuelve a descargar estadísticas NBA")

    args = ap.parse_args()
    cfg = load_config()
    if getattr(args, "hours", None) is None:
        args.hours = cfg.hours_ahead
    try:
        {"report": cmd_report, "predict": cmd_predict, "ratings": cmd_ratings, "account": cmd_account,
         "show": cmd_show, "bet": cmd_bet, "bets": cmd_bets, "daily": cmd_daily,
         "backtest": cmd_backtest, "backtest-cuotas": cmd_backtest_odds}[args.cmd](cfg, args)
    except OddsPapiError as exc:
        sys.exit(f"Error OddsPapi: {exc}")


if __name__ == "__main__":
    main()
