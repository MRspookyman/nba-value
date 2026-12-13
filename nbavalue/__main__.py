"""CLI: python -m nbavalue {daily,report,predict,ratings,account,show,backtest,backtest-cuotas}"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import webbrowser
from pathlib import Path

import pandas as pd
import requests

from . import cloud, futbol, futbol_diario, nba_data, signals
from .config import Config, load_config
from .context import TeamContext
from .html_report import write_app_files, write_html, write_signals
from .injuries import build_injuries, fetch_injuries
from .lineup import LINEUP_PREV_SEASONS, LineupModel, Lineups
from .matchup import MatchupStats
from .oddspapi import OddsPapi, OddsPapiError
from .player_model import PlayerModel
from .probability import norm_cdf
from .selection import (BF_MAX_MARGIN, EXPLORE_MIN_EV, FAIR_EV, FOOTBALL_LEAGUES, FOOTBALL_MIN_ODDS, MAX_EXPLORE,
                        MAX_EXPLORE_FUTBOL, Rules, daily_plan, explore_candidates, grade_frame, plan_candidates)
from .store import Store
from .team_model import GamePrediction, TeamModel
from .value import (LOCAL_TZ, RunStats, ValueSettings, adjust_for_injuries, build_contexts, check_spread_sign,
                    evaluate, game_cards)


# Horas UTC de las ejecuciones programadas de .github/workflows/daily.yml (la página calcula la próxima). Tras la
# hora, los días de la semana del cron si no son todos (0 = domingo, 6 = sábado).
RUN_TIMES_UTC = ("17:17", "22:17", "10:17 0,6")
# La NBA solo pide cuotas (2 peticiones) si su primer partido empieza en las próximas 8 h: así la revisión de las
# 10:17 de los fines de semana, que es para el fútbol, solo las pide si hay partido de tarde (17:00–18:00 UTC), y los
# días sin partidos no se pide nada. Las de las 17:17 y las 22:17 cubren los partidos de la noche (desde las 0:00 UTC).
NBA_ODDS_WITHIN = pd.Timedelta(hours=8)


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
    """Modelo de alineaciones con la temporada actual y las dos anteriores (si ESPN responde)."""
    try:
        past = nba_data.previous_seasons(cfg.season, LINEUP_PREV_SEASONS)
        all_t = pd.concat([nba_data.team_logs(cfg, season=s) for s in past] + [tlogs])
        all_p = pd.concat([nba_data.player_logs(cfg, season=s) for s in past] + [plogs])
        return Lineups(LineupModel.from_nba_logs(all_t, all_p, asof), plogs, asof), None
    except Exception as exc:  # noqa: BLE001 - sin él se sigue con el modelo de equipos
        return None, f"Sin modelo de alineaciones ({exc}); solo modelo de equipos"


def _team_context(cfg: Config, teams: pd.DataFrame, tlogs: pd.DataFrame, plogs: pd.DataFrame,
                  asof) -> tuple[TeamContext | None, str | None]:
    """Contexto de la ficha de cada partido. Los fichajes y salidas necesitan la temporada anterior; sin ella, la
    ficha sale sin ellos."""
    warning = None
    try:
        prev = nba_data.player_logs(cfg, season=nba_data.previous_seasons(cfg.season, 1)[0])
    except Exception as exc:  # noqa: BLE001 - solo es contexto
        prev, warning = None, f"Sin la temporada anterior ({exc}): la ficha no enseña fichajes ni salidas"
    try:
        return TeamContext(tlogs, plogs, prev, dict(zip(teams["team_id"], teams["tri"])), asof), warning
    except Exception as exc:  # noqa: BLE001
        return None, f"Sin contexto de equipos para la ficha ({exc})"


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
    if getattr(args, "detalle", False):
        from . import sondeo
        print("\n".join(sondeo.run(api, store, Path("docs"), pd.Timestamp.now(tz="UTC"))))


def _nba_window_note(fixtures: list[dict], slug: str, now: pd.Timestamp, hours: float) -> str:
    """Qué partidos NBA tiene la casa cuando ninguno entra en el informe: build_contexts descarta sin aviso los ya
    empezados y los que quedan fuera de las próximas `hours` horas."""
    horizon = now + pd.Timedelta(hours=hours)
    pending = sorted(pd.Timestamp(f["startTime"]) for f in fixtures if f.get("statusId", 0) == 0)
    inside = sum(now <= t <= horizon for t in pending)
    later = [t for t in pending if t > horizon]
    note = (f"[aviso] {slug}: {len(fixtures)} partidos NBA en OddsPapi; {inside} por empezar en las próximas "
            f"{hours:.0f} h, {len(fixtures) - len(pending)} empezados o terminados")
    return note + (f"; el siguiente, el {later[0].tz_convert(LOCAL_TZ):%d/%m a las %H:%M}" if later else "")


def _nba_fixture_sample(fixtures: list[dict], n: int = 8) -> str:
    """Muestra de lo que devuelve OddsPapi (estado, inicio y equipos), para el log cuando no entra ningún partido."""
    states: dict = {}
    for f in fixtures:
        states[f.get("statusId")] = states.get(f.get("statusId"), 0) + 1
    rows = sorted(fixtures, key=lambda f: str(f.get("startTime")))[:n]
    lines = [f"    estado {f.get('statusId')!r} · {f.get('startTime')} · {f.get('participant1Name')} – "
             f"{f.get('participant2Name')} · torneo {f.get('tournamentId')}" for f in rows]
    return "\n".join([f"    estados (statusId: partidos): {states}"] + lines)


EXTRA_LOOKUP_HOURS = 12  # bet365 saca las cuotas NBA con ~1 día de antelación


def _espn_missing(sched: pd.DataFrame, fixtures: list[dict], participants: dict[str, str], teams: pd.DataFrame,
                  now: pd.Timestamp, hours: float) -> pd.DataFrame:
    """Partidos NBA del calendario de ESPN que empiezan en las próximas `hours` horas y no están entre los
    `fixtures` de OddsPapi (con o sin cuotas de la casa)."""
    have = set()
    for f in fixtures:
        names = [participants.get(str(f.get(f"participant{s}Id"))) or f.get(f"participant{s}Name") for s in (1, 2)]
        ids = {nba_data.match_team(n, teams) if n else None for n in names}
        if None not in ids and len(ids) == 2:
            have.add(frozenset(ids))
    win = sched[(sched["status"] == 1) & sched["start_utc"].between(now, now + pd.Timedelta(hours=hours))]
    return win[[frozenset((h, a)) not in have for h, a in zip(win["home_id"], win["away_id"])]]


def _games(df: pd.DataFrame) -> str:
    return ", ".join(f"{r.away_tri} @ {r.home_tri} ({r.start_utc.tz_convert(LOCAL_TZ):%d/%m %H:%M})"
                     for r in df.itertuples())


def _nba_tournament_ids(cfg: Config, api: OddsPapi, sched: pd.DataFrame, teams: pd.DataFrame,
                        participants: dict[str, str], now: pd.Timestamp, cache_min: float) -> list[int]:
    """Torneos de OddsPapi que se piden: la liga regular (NBA_TOURNAMENT_ID) y, si ESPN tiene partidos en las
    próximas EXTRA_LOOKUP_HOURS horas que no vienen en ella (la fase final de la Copa NBA), los demás torneos NBA con
    partidos. Normalmente no gasta nada: la liga se pide igual después y queda en caché."""
    ids = [cfg.tournament_id]
    slug = next((s for w in dict.fromkeys((cfg.bet_bookmaker, cfg.bet_bookmaker_fallback))
                 if (s := api.resolve_bookmaker(w))), None)
    if slug is None:
        return ids
    missing = _espn_missing(sched, api.odds_by_tournament(cfg.tournament_id, slug, cache_min), participants, teams,
                            now, EXTRA_LOOKUP_HOURS)
    if missing.empty:
        return ids
    print(f"[aviso] ESPN tiene {len(missing)} partido(s) NBA en las próximas {EXTRA_LOOKUP_HOURS} h que no vienen en "
          f"el torneo {cfg.tournament_id} de OddsPapi: {_games(missing)}")
    try:
        extra = [t for t in api.nba_tournaments() if int(t["tournamentId"]) not in ids]
    except (OddsPapiError, requests.RequestException) as exc:
        print(f"[aviso] OddsPapi: sin la lista de torneos NBA ({exc})")
        return ids
    print("    otros torneos NBA con partidos en OddsPapi: "
          + (", ".join(f"{t['tournamentId']} ({t.get('tournamentName')})" for t in extra) or "ninguno"))
    return ids + [int(t["tournamentId"]) for t in extra]


def _feed(api: OddsPapi, ids: list[int], slug: str, cache_min: float) -> list[dict]:
    """Partidos de los torneos `ids` con las cuotas de una casa (1 petición por torneo; la liga, en caché)."""
    out, seen = [], set()
    for tid in ids:
        for f in api.odds_by_tournament(tid, slug, cache_min):
            if f.get("fixtureId") not in seen:
                seen.add(f.get("fixtureId"))
                out.append(f)
    return out


def next_nba_start(sched: pd.DataFrame, now: pd.Timestamp) -> pd.Timestamp | None:
    """Hora del primer partido de la NBA por jugar según el calendario de ESPN; None si no tiene ninguno (entonces
    se piden las cuotas como siempre: sin calendario no se sabe)."""
    ahead = sched.loc[(sched["status"] == 1) & (sched["start_utc"] > now), "start_utc"]
    return ahead.min() if not ahead.empty else None


def _nba_odds(cfg: Config, args, api: OddsPapi, store: Store,
              now: pd.Timestamp) -> tuple[pd.DataFrame, list[dict], str | None, str | None, int]:
    """Cuotas de la NBA evaluadas (vacío si bet365 no tiene), fichas de los partidos, casa, referencias y número de
    partidos."""
    sched, teams, tm, pm, tlogs, plogs, asof = _models(cfg, args.refresh)
    first = next_nba_start(sched, now)
    if first is not None and first - now > NBA_ODDS_WITHIN and not args.refresh_odds:
        print(f"NBA: el primer partido empieza el {first.tz_convert(LOCAL_TZ):%d/%m a las %H:%M}, dentro de más de "
              f"{NBA_ODDS_WITHIN.total_seconds() / 3600:.0f} h; sus cuotas se piden en una revisión más cercana")
        return pd.DataFrame(), [], None, None, 0
    cache_min = 0 if args.refresh_odds else cfg.odds_cache_minutes
    markets = api.markets()
    participants = api.participants()
    ids = _nba_tournament_ids(cfg, api, sched, teams, participants, now, cache_min)

    bet_slug, bet = None, []
    for wanted in dict.fromkeys((cfg.bet_bookmaker, cfg.bet_bookmaker_fallback)):
        slug = api.resolve_bookmaker(wanted)
        if slug is None:
            continue
        bet = _feed(api, ids, slug, cache_min)
        if any((f.get("bookmakerOdds") or {}).get(slug) for f in bet):
            bet_slug = slug
            break
        print(f"[aviso] {slug} no tiene cuotas NBA ahora mismo")
    if bet_slug is None:
        print("Ninguna casa principal tiene cuotas NBA disponibles en este momento.")
        return pd.DataFrame(), [], None, None, 0

    refs: list[tuple[str, list[dict]]] = []
    for wanted in ([] if args.no_ref else [s.strip() for s in cfg.ref_bookmaker.split(",") if s.strip()]):
        slug = api.resolve_bookmaker(wanted)
        if slug is None:
            print(f"[aviso] referencia {wanted} no disponible en tu plan")
            continue
        data = _feed(api, ids, slug, cache_min)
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
    team_ctx, ctx_warning = _team_context(cfg, teams, tlogs, plogs, asof)
    stats.warnings += [w for w in (inj_warning, lu_warning, ctx_warning) if w]
    matchup = MatchupStats(tlogs, asof)
    sign, agree, disagree = check_spread_sign(bet, bet_slug, markets)
    if sign < 0:
        stats.warnings.append(f"Convención de hándicap invertida detectada ({disagree} vs {agree}); se corrige el signo")
    early = cfg.early_payout_until is not None and pd.Timestamp.now(tz=LOCAL_TZ).date() <= cfg.early_payout_until
    settings = ValueSettings(cfg.model_weight, cfg.kelly_fraction, cfg.initial_bankroll, sign, early)
    ctxs = build_contexts(bet, participants, sched, teams, tm, now, args.hours, stats, injuries, lineups)
    if not ctxs:
        print(_nba_window_note(bet, bet_slug, now, args.hours))
        print(_nba_fixture_sample(bet))
    df = evaluate(bet, bet_slug, refs, markets, ctxs, pm, matchup, settings, stats)
    cards = game_cards(ctxs, teams, tm, matchup, team_ctx)

    used, limit = api.usage()
    print(f"Casa: {bet_slug} | referencia: {ref_label or '-'} | partidos: {len(ctxs)} | "
          f"peticiones OddsPapi: {used}/{limit}")
    if bet_slug and not api.has_player_props(bet_slug) and (api.subscription().get("bookmakers") or {}):
        print("[info] Tu plan no incluye props de jugadores para esta casa; solo se analizan mercados de equipo.")
    for w in stats.warnings:
        print(f"[aviso] {w}")
    print("Selecciones: " + ", ".join(f"{k}={v}" for k, v in sorted(stats.counts.items())))
    _print_injuries(cards)
    return df, cards, bet_slug, ref_label, len(ctxs)


def _football(cfg: Config, api: OddsPapi, now: pd.Timestamp, hours: float) -> pd.DataFrame:
    """Cuotas 1X2 de fútbol evaluadas (futbol_diario), con FUTBOL=1. Un fallo no tumba el informe de la NBA."""
    if not cfg.football:
        return pd.DataFrame()
    ref = next((s.strip() for s in cfg.ref_bookmaker.split(",") if s.strip()), "betfair-ex")
    try:
        snap = futbol_diario.refresh(api, Path("docs") / futbol_diario.FILE, now, hours, cfg.bet_bookmaker, ref)
        fut = futbol_diario.rows(snap, now, hours, cfg.football_offer, cfg.initial_bankroll, cfg.kelly_fraction)
    except Exception as exc:  # noqa: BLE001 - sin fútbol, el informe de la NBA sale igual
        print(f"[aviso] fútbol: {exc}")
        return pd.DataFrame()
    games = fut["partido"].nunique() if not fut.empty else 0
    print(f"Fútbol: {games} partidos por empezar en las próximas {hours:.0f} h con cuotas de hoy"
          + ("" if cfg.football_offer else " (sin el pago anticipado: FUTBOL_PAGO_ANTICIPADO=0)"))
    return fut


def cmd_report(cfg: Config, args, signals_summary: dict | None = None) -> pd.DataFrame | None:
    """Informe del día: evalúa las cuotas de la NBA y, con FUTBOL=1, las del fútbol, elige las ganadoras (en_plan) y
    las apuestas de prueba (en_explorar) y escribe la página. Devuelve las cuotas evaluadas (None si no hay) para el
    registro de señales. `signals_summary` es el resumen del registro que va en los datos de la página (si no, el de
    docs/senales.json si existe)."""
    if signals_summary is None:
        signals_summary = _signals_summary(Path("docs") / signals.FILE, _rules(cfg))
    store = Store(cfg.data_dir / "nbavalue.sqlite")
    api = OddsPapi(cfg.oddspapi_key, store, cfg.monthly_budget)
    now = pd.Timestamp.now(tz="UTC")
    until = now + pd.Timedelta(hours=args.hours)  # el alcance: los partidos que empiezan antes
    df, cards, bet_slug, ref_label, n_games = _nba_odds(cfg, args, api, store, now)
    fut = _football(cfg, api, now, args.hours)
    book = bet_slug or cfg.bet_bookmaker
    if not fut.empty:
        df = pd.concat([df, fut], ignore_index=True) if not df.empty else fut
        ref_label = ref_label or fut["casa_ref"].iloc[0]
    if df.empty:
        print("Sin cuotas que analizar.")
        _empty_index(cfg, book, cards, signals_summary, until)
        return None

    rules = _rules(cfg)
    bank = {"actual": cfg.initial_bankroll, "en_juego": 0.0}  # banca nominal: la página da el % de la banca
    min_ev = cfg.min_ev if args.min_ev is None else args.min_ev
    df = grade_frame(df.sort_values("EV", ascending=False), rules)
    plan = daily_plan(df, rules, bank, ("A", "B"))
    # en_plan: elegida por el plan sin mirar el importe (la página lo da en % de la banca y en euros con 100 €);
    # stake_plan: el importe para la banca nominal.
    taken = plan_candidates(df, rules, ("A", "B"))
    df["en_plan"] = df.index.isin(taken)
    df["stake_plan"] = plan["stake"].reindex(df.index)
    df["redondeada"] = plan["redondeada"].reindex(df.index)
    # en_explorar: apuestas de prueba con el importe mínimo (la misma lógica donde aún no hay pruebas)
    df["en_explorar"] = df.index.isin(explore_candidates(df, rules, taken))
    stamp = pd.Timestamp.now().strftime("%Y%m%d_%H%M")
    out = cfg.reports_dir / f"value_{stamp}.csv"
    df.to_csv(out, index=False, encoding="utf-8-sig")
    n_fut = fut["partido"].nunique() if not fut.empty else 0
    games = f"{n_games} partidos NBA" + (f" y {n_fut} de fútbol" if n_fut else "")
    meta = (f"{pd.Timestamp.now(tz=LOCAL_TZ).strftime('%d/%m/%Y %H:%M')} | {book} frente a {ref_label or 'solo modelo'} "
            f"| {games} | {len(df)} cuotas analizadas")
    html = write_html(df, out.with_suffix(".html"), meta, book, cards, _page_state(cfg, min_ev, until), signals_summary)
    shutil.copyfile(html, cfg.reports_dir / "index.html")  # última versión, la que se publica en docs/

    _print_plan(plan, cfg.initial_bankroll)
    _print_explore(df[df["en_explorar"]], cfg.min_stake)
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
    print(f"\nInforme completo: {html}  (CSV: {out})")
    if not args.no_open:
        webbrowser.open(html.resolve().as_uri())
    return df


def _page_state(cfg: Config, min_ev: float, until: pd.Timestamp | None = None) -> dict:
    """Reglas que usa la página (Kelly, mínimos y filtros del stake), cuándo se generó (para avisar si las
    cuotas son viejas), hasta qué hora de inicio mira el informe (`until`, el alcance), las horas de las próximas
    ejecuciones y, en GitHub Actions, el enlace para lanzar una."""
    rules = _rules(cfg)
    repo = os.environ.get("GITHUB_REPOSITORY")
    run = (f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{repo}/actions/workflows/daily.yml"
           if repo else None)
    return {"banca_nominal": cfg.initial_bankroll, "kelly": cfg.kelly_fraction, "min_stake": cfg.min_stake,
            "max_exposure": cfg.max_exposure, "peso_modelo": cfg.model_weight, "min_ev": min_ev, "max_odds": cfg.max_odds,
            "min_odds": rules.min_odds, "max_gap": rules.max_gap, "explore_min_ev": EXPLORE_MIN_EV,
            "max_explore": MAX_EXPLORE, "max_explore_futbol": MAX_EXPLORE_FUTBOL, "graduar_n": signals.GRADUATE_N,
            "futbol": cfg.football, "futbol_oferta": cfg.football_offer, "futbol_ligas": FOOTBALL_LEAGUES,
            "futbol_min_odds": FOOTBALL_MIN_ODDS, "fair_ev": FAIR_EV, "bf_max_margin": BF_MAX_MARGIN,
            "generado": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"),
            "hasta_utc": until.isoformat(timespec="seconds") if until is not None else None,
            "revisiones_utc": list(RUN_TIMES_UTC), "actualizar": run}


def _empty_index(cfg: Config, book: str, cards: list[dict], signals_summary: dict | None = None,
                 until: pd.Timestamp | None = None) -> None:
    """Sin cuotas de bet365: la misma página «Qué apostar», sin apuestas."""
    meta = pd.Timestamp.now(tz=LOCAL_TZ).strftime("%d/%m/%Y %H:%M")
    write_html(pd.DataFrame({"stake_plan": []}), cfg.reports_dir / "index.html", meta, book, cards,
               _page_state(cfg, cfg.min_ev, until), signals_summary)


def _signals_summary(path: Path, rules: Rules) -> dict:
    """Resumen del registro de señales que haya en `path` (vacío si no hay o no se puede leer)."""
    try:
        return signals.summary(signals.load(path), rules)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"[aviso] registro de señales ilegible ({exc}); el resumen de la página sale vacío")
        return {}


def _rules(cfg: Config) -> Rules:
    return Rules(min_ev=cfg.min_ev, max_odds=cfg.max_odds, kelly_fraction=cfg.kelly_fraction,
                 min_stake=cfg.min_stake, max_picks=cfg.max_picks, max_exposure=cfg.max_exposure)


def _print_plan(plan: pd.DataFrame, bankroll: float) -> None:
    if plan.empty:
        print("\nPlan del día: ninguna apuesta cumple los criterios. Hoy no se apuesta.")
        return
    print(f"\nPLAN DEL DÍA (banca nominal {bankroll:.2f} €): {len(plan)} apuestas, {plan['stake'].sum():.2f} € "
          f"en total, ganancia esperada {plan['ganancia_esperada'].sum():+.2f} €")
    for r in plan.itertuples():
        rounded = f" (Kelly {r.stake_kelly:.2f} €: se sube al mínimo)" if r.redondeada else ""
        print(f"\n  [{r.nota} {r.score}] {r.id}  {r.partido} · {r.seleccion} ({r.mercado}) @ {r.cuota:.2f}"
              f"  stake {r.stake:.2f} €{rounded}  EV {r.EV:+.1%}  P {r.p:.0%}")
        for txt in filter(None, r.a_favor.split(" | ")):
            print(f"      + {txt}")
        for txt in filter(None, r.en_contra.split(" | ")):
            print(f"      - {txt}")


def _print_explore(picks: pd.DataFrame, min_stake: float) -> None:
    if picks.empty:
        print("\nDe prueba: ninguna apuesta de prueba hoy.")
        return
    print(f"\nDE PRUEBA ({min_stake:.2f} € cada una): {len(picks)}")
    for r in picks.itertuples():
        print(f"  [{r.explorar_tipo}] {r.id}  {r.partido} · {r.seleccion} ({r.mercado}) @ {r.cuota:.2f}"
              f"  Betfair {r.ev_mercado:+.1%}")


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


def _pinnacle(cfg: Config, log: dict) -> int:
    """Comprueba con el historial gratuito de Pinnacle las señales de los partidos terminados (`signals.pinnacle`);
    sin clave de OddsPapi, nada. Devuelve cuántas ha comprobado."""
    if not cfg.oddspapi_key:
        return 0
    api = OddsPapi(cfg.oddspapi_key, Store(cfg.data_dir / "nbavalue.sqlite"), cfg.monthly_budget)
    n = signals.pinnacle(log, api, pd.Timestamp.now(tz="UTC"))
    ps = signals.pinnacle_summary(log, _rules(cfg))
    yes = sum(t["confirma"]["n"] for t in ps["tipos"])
    print(f"Pinnacle a posteriori: {n} señales comprobadas ahora; {ps['comprobadas']} en total ({yes} partidos y "
          f"mercados en los que Pinnacle también veía ventaja), {ps['sin_pin']} sin precio de Pinnacle, "
          f"{ps['pendientes']} por comprobar")
    return n


def cmd_daily(cfg: Config, args) -> None:
    """Ejecución diaria en GitHub Actions: informe, registro de apuestas y resultados en docs/ (GitHub Pages).
    El commit de docs/ lo hace el workflow (.github/workflows/daily.yml)."""
    print(f"=== {pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%d %H:%M')} UTC ejecución diaria")
    site = Path("docs")
    site.mkdir(exist_ok=True)
    rules = _rules(cfg)
    # Primero los resultados y las cuotas de cierre: con ellas el registro de señales mide el CLV de lo de anoche y
    # el resumen de la página sale al día.
    res = cloud.update(cfg, site / "resultados.json")
    log_path = site / signals.FILE
    try:
        log = signals.load(log_path)
        closed = signals.settle(log, res.get("cierre") or {}, pd.Timestamp.now(tz="UTC"), res.get("partidos") or {})
    except Exception as exc:  # noqa: BLE001 - el registro es para medir: sin él, el informe sale igual
        print(f"[aviso] registro de señales: {exc}")
        log, closed = None, 0
    if log is not None:
        try:
            _pinnacle(cfg, log)
        except Exception as exc:  # noqa: BLE001 - la comprobación con Pinnacle es solo para medir
            print(f"[aviso] Pinnacle: {exc}")
    summary = signals.summary(log, rules) if log is not None else {}
    report_args = argparse.Namespace(hours=cfg.hours_ahead, min_ev=None, top=15, all=False, source=None,
                                     no_ref=False, refresh_odds=False, refresh=True, no_open=True)
    df = cmd_report(cfg, report_args, signals_summary=summary)
    shutil.copyfile(cfg.reports_dir / "index.html", site / "index.html")
    write_app_files(site)
    if log is not None:
        try:
            now = pd.Timestamp.now(tz="UTC")
            new = signals.record(log, df, now, rules)
            signals.save(log_path, log, now)
            write_signals(site / "index.html", signals.summary(log, rules))  # con las apuestas de este informe
            print(f"Registro de señales: {new} nuevas, {closed} con CLV, {len(log['senales'])} en total -> {log_path}")
            b = signals.bank(log)
            t, y = b["total"], b["total"]["yield"]
            print(f"La app con {signals.BANK:.0f} €: banca {b['banca']:.2f} €, {t['liquidadas']} liquidadas "
                  f"({t['ganadas']} ganadas), {t['pendientes']} pendientes ({t['en_juego']:.2f} € en juego), "
                  f"yield {'–' if y is None else format(y, '+.1%')}")
        except Exception as exc:  # noqa: BLE001
            print(f"[aviso] registro de señales: {exc}")
    (site / ".nojekyll").touch()
    print(f"Página lista en {site}/")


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
        if args.solo_cache:  # los partidos terminados de la caché del informe diario: no gasta peticiones
            fixtures = api.cached_finished()
        else:
            since = pd.Timestamp(args.since) if args.since else tlogs["GAME_DATE"].min()
            fixtures = api.finished_fixtures(cfg.tournament_id, since)
        print(f"Descargando historial de cuotas (gratis, ~11 s por partido nuevo) de {len(fixtures)} partidos...")
        print(f"Partidos nuevos o completados: {backtest_cuotas.fetch(api, markets, fixtures, hist)}")
    rows = backtest_cuotas.build_rows(hist, tlogs, teams, markets, args.decision_hours)
    if rows.empty:
        sys.exit("No hay partidos con historial de cuotas para el backtest")
    print(f"\nPrecisión {args.decision_hours:g} h antes del inicio, línea principal (log loss, menor es mejor). "
          f"w = peso del modelo en la mezcla con bet365 sin margen:")
    print(backtest_cuotas.accuracy(rows).round(4).to_string())
    print("\nEV al cierre (CLV) de apostar en bet365 cuando la probabilidad da EV ≥ umbral. "
          "Fila '—' = apostar todo (lo que cuesta el margen):")
    print(backtest_cuotas.strategies(rows).round(3).to_string(index=False))
    text = backtest_cuotas.others_report(rows, args.decision_hours)
    by_hour = {h: rows if h == args.decision_hours else backtest_cuotas.build_rows(hist, tlogs, teams, markets, h)
               for h in backtest_cuotas.HOURS}
    text += backtest_cuotas.hours_report(by_hour)
    Path("reports").mkdir(exist_ok=True)
    Path("reports/cuotas_otras_casas.md").write_text(text, encoding="utf-8")
    print("\n" + text)


def cmd_futbol(cfg: Config, args) -> None:
    """Estudio de fútbol: backtest gratuito con football-data.co.uk (y el orden de los goles de ESPN para el pago
    anticipado) y, con --oddspapi, sondeo de las ligas en OddsPapi (unas 5 peticiones). Escribe reports/futbol_*.md
    y los imprime."""
    leagues = args.ligas or list(futbol.LEAGUES)
    paths = futbol.download(cfg.data_dir / "futbol", leagues, args.temporadas or futbol.SEASONS)
    df = futbol.load(paths)
    if not args.sin_goles and not df.empty:  # orden de los goles (ESPN), para medir el pago anticipado
        df["goles"] = futbol.attach_goals(df, futbol.espn_goals(cfg.data_dir / "futbol" / "espn", df))
    text = futbol.backtest_report(df)
    (cfg.reports_dir / "futbol_backtest.md").write_text(text, encoding="utf-8")
    print(text)
    if args.oddspapi:
        api = OddsPapi(cfg.oddspapi_key, Store(cfg.data_dir / "nbavalue.sqlite"), cfg.monthly_budget)
        text = futbol.discover(api, cfg.bet_bookmaker, cfg.ref_bookmaker.split(",")[0].strip())
        (cfg.reports_dir / "futbol_oddspapi.md").write_text(text, encoding="utf-8")
        print(text)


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

    acc = sub.add_parser("account", help="Cuota usada y casas disponibles en OddsPapi (no consume peticiones)")
    acc.add_argument("--detalle", action="store_true",
                     help="Lista de casas, campos de las cuotas en caché e historial gratis de otras casas")
    sub.add_parser("show", help="Abre en el navegador el último informe HTML")

    sub.add_parser("daily", help="Ejecución diaria (GitHub Actions): informe, registro y resultados en docs/")

    bt = sub.add_parser("backtest", help="Backtest del modelo con resultados y líneas de cierre de ESPN")
    bt.add_argument("--season", help="Temporada, p. ej. 2025-26 (por defecto la actual)")
    bt.add_argument("--export", help="Solo descarga y guarda la temporada en CSV en esta carpeta")

    bo = sub.add_parser("backtest-cuotas",
                        help="Backtest con cuotas históricas de bet365, Betfair y Pinnacle: precisión y EV al cierre "
                             "(1 petición; ninguna con --solo-cache)")
    bo.add_argument("--since", help="Fecha inicial AAAA-MM-DD (por defecto, inicio de temporada)")
    bo.add_argument("--decision-hours", type=float, default=7.0,
                    help="Horas antes del inicio a las que se decide la apuesta (informe de las 18:00 ≈ 7)")
    bo.add_argument("--no-fetch", action="store_true", help="Usa solo el historial ya descargado")
    bo.add_argument("--solo-cache", action="store_true",
                    help="Solo los partidos terminados que ya están en la caché (no gasta la petición de /fixtures)")
    bo.add_argument("--refresh", action="store_true", help="Vuelve a descargar estadísticas NBA")

    fb = sub.add_parser("futbol", help="Estudio: la regla de Betfair frente a bet365 en las ligas de fútbol")
    fb.add_argument("--ligas", nargs="+", choices=list(futbol.LEAGUES), help="Códigos de football-data.co.uk")
    fb.add_argument("--temporadas", nargs="+", help="Temporadas, p. ej. 2425 2526")
    fb.add_argument("--oddspapi", action="store_true", help="Sondea también OddsPapi (unas 5 peticiones)")
    fb.add_argument("--sin-goles", action="store_true", help="No pide a ESPN el orden de los goles (pago anticipado)")

    args = ap.parse_args()
    cfg = load_config()
    if getattr(args, "hours", None) is None:
        args.hours = cfg.hours_ahead
    try:
        {"report": cmd_report, "predict": cmd_predict, "ratings": cmd_ratings, "account": cmd_account,
         "show": cmd_show, "daily": cmd_daily,
         "backtest": cmd_backtest, "backtest-cuotas": cmd_backtest_odds, "futbol": cmd_futbol}[args.cmd](cfg, args)
    except OddsPapiError as exc:
        sys.exit(f"Error OddsPapi: {exc}")


if __name__ == "__main__":
    main()
