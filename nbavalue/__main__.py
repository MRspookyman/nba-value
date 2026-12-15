"""CLI: python -m nbavalue {due,daily,report,account,show,historico,backtest-cuotas,futbol}"""

from __future__ import annotations

import argparse
import dataclasses
import os
import shutil
import sys
import webbrowser
from pathlib import Path

import pandas as pd
import requests

from . import avisos, cloud, futbol, futbol_diario, horario, nba_data, signals, theoddsapi
from .config import Config, load_config
from .html_report import write_app_files, write_html, write_signals
from .injuries import Injury, build_injuries, fetch_injuries
from .oddspapi import OddsPapi, OddsPapiError, QuotaError
from .selection import (BF_MAX_MARGIN, EXPLORE_MIN_EV, FAIR_EV, FOOTBALL_LEAGUES, FOOTBALL_MIN_ODDS, MAX_EXPLORE,
                        MAX_EXPLORE_FUTBOL, Rules, daily_plan, explore_candidates, grade_frame, plan_candidates)
from .store import Store
from .theoddsapi import OddsApiError, TheOddsApi
from .value import (LOCAL_TZ, GameContext, RunStats, ValueSettings, build_contexts, check_spread_sign, evaluate,
                    pinnacle_columns, winner_market)

PARTICIPANTS_KEY = "oddspapi:participants:renovados"  # la lista de equipos se renueva como mucho una vez al día
ODDS_API_NBA_KEY = "theoddsapi:nba"  # la última respuesta de The Odds API de la NBA, en la caché como las de OddsPapi


def _now_et() -> pd.Timestamp:
    """Los game logs usan fechas de la costa este sin zona horaria."""
    return pd.Timestamp.now(tz="America/New_York").tz_localize(None)


def _injuries(store: Store, teams, plogs, asof) -> tuple[dict[int, list[Injury]], str | None]:
    raw, warning = fetch_injuries(store)
    return build_injuries(raw, teams, plogs, asof), warning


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


def _odds_api_nba(cfg: Config, store: Store, bet: list[dict], bet_slug: str, markets: dict, now: pd.Timestamp,
                  hours: float, cache_min: float) -> dict[str, list[dict]] | None:
    """Betfair y Pinnacle del ganador NBA de The Odds API (1 crédito; en la caché de data/ como las de OddsPapi, para
    que las de bet365 y las de Betfair sean de la misma consulta), con la forma de OddsPapi
    (`theoddsapi.winner_fixtures`). None si no hay THE_ODDS_API_KEY, falla o no empareja ningún partido: entonces
    Betfair sale de OddsPapi, como antes."""
    winner = winner_market(bet, bet_slug, markets) if cfg.odds_api_key else None
    if winner is None:
        return None
    events = store.cache_get(ODDS_API_NBA_KEY, cache_min * 60)
    if events is None:
        try:
            events = TheOddsApi(cfg.odds_api_key, cfg.odds_api_budget).odds(theoddsapi.NBA, now,
                                                                             now + pd.Timedelta(hours=hours))
        except (OddsApiError, requests.RequestException, ValueError) as exc:
            print(f"[aviso] NBA: sin Betfair de The Odds API ({exc}); se pide a OddsPapi")
            return None
        store.cache_put(ODDS_API_NBA_KEY, events)
    refs = theoddsapi.winner_fixtures(bet, events, *winner)
    if not refs["betfair-ex"]:
        print("[aviso] NBA: The Odds API no trae Betfair de estos partidos; se pide a OddsPapi")
        return None
    return refs


def nba_starts(sched: pd.DataFrame, now: pd.Timestamp) -> list[pd.Timestamp]:
    """Hora de inicio de los partidos de la NBA por jugar según el calendario de ESPN, de antes a después."""
    return sorted(sched.loc[(sched["status"] == 1) & (sched["start_utc"] > now), "start_utc"])


def _nba_plan(cfg: Config, args, sched: pd.DataFrame, now: pd.Timestamp, estado: dict | None,
              forced: bool) -> tuple[float | None, bool]:
    """(minutos de caché de las cuotas NBA, si es la consulta que apunta docs/estado.json); None: hoy no hay NBA.
    Fuera de la nube (`estado` None), las de siempre. En la ejecución de cada hora se piden si algún partido las pide
    (`horario.pending`) o, a mano (`forced`), si alguno empieza dentro del alcance; si no, se reutilizan las de la última
    consulta mientras valgan (`horario.fresh`: siguen en la caché de data/, sin gastar; `_nba` les pone su hora en
    `cuotas_de`), y si no, no hay NBA."""
    if estado is None:
        return (0 if args.refresh_odds else cfg.odds_cache_minutes), False
    starts, last = nba_starts(sched, now), estado.get("nba")
    if horario.pending(starts, last, now) or (forced and starts and starts[0] <= now + pd.Timedelta(hours=args.hours)):
        return cfg.odds_cache_minutes, True
    if horario.fresh(last, now):
        print(f"NBA: se usan las cuotas pedidas a las {last.tz_convert(LOCAL_TZ):%H:%M}")
        return (now - last).total_seconds() / 60 + 1, False
    print("NBA: ningún partido pide cuotas ahora"
          + (f"; el siguiente empieza el {starts[0].tz_convert(LOCAL_TZ):%d/%m a las %H:%M}" if starts else ""))
    return None, False


def _nba_odds(cfg: Config, args, api: OddsPapi, store: Store, now: pd.Timestamp, sched: pd.DataFrame,
              cache_min: float) -> tuple[pd.DataFrame, str | None, str | None, int]:
    """Cuotas de la NBA evaluadas (vacío si bet365 no tiene), casa, referencias y número de partidos."""
    teams = nba_data.teams_from_schedule(sched)
    plogs, asof = nba_data.player_logs(cfg, args.refresh), _now_et()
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
        return pd.DataFrame(), None, None, 0

    refs: list[tuple[str, list[dict]]] = []
    pin: list[dict] = []
    wanted_refs = [] if args.no_ref else [s.strip() for s in cfg.ref_bookmaker.split(",") if s.strip()]
    # Betfair de The Odds API (sin gastar OddsPapi): solo el ganador, el mercado de las recomendadas. Sin hándicap ni
    # puntos totales (The Odds API no los da de Betfair), que eran de prueba.
    if wanted_refs[:1] == ["betfair-ex"] and \
            (toa := _odds_api_nba(cfg, store, bet, bet_slug, markets, now, args.hours, cache_min)) is not None:
        refs.append(("betfair-ex", toa["betfair-ex"]))
        pin = toa["pinnacle"]
        wanted_refs = wanted_refs[1:]
        print(f"NBA: Betfair y Pinnacle de The Odds API ({len(toa['betfair-ex'])} partidos), solo el ganador")
    for wanted in wanted_refs:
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

    # Equipos que no están en la lista de OddsPapi, de los partidos del informe: se renueva (1 petición) como mucho una
    # vez al día, por si el que falta es un «por decidir» que seguirá faltando
    horizon = now + pd.Timedelta(hours=args.hours)
    unknown = {str(f[f"participant{s}Id"]) for f in bet for s in (1, 2)
               if now <= pd.to_datetime(f.get("startTime"), utc=True, errors="coerce") <= horizon} - set(participants)
    if unknown and store.cache_get(PARTICIPANTS_KEY, 24 * 3600) is None:
        store.cache_put(PARTICIPANTS_KEY, sorted(unknown))
        participants = api.participants(refresh=True)

    stats = RunStats()
    injuries, inj_warning = _injuries(store, teams, plogs, asof)
    if inj_warning:
        stats.warnings.append(inj_warning)
    sign, agree, disagree = check_spread_sign(bet, bet_slug, markets)
    if sign < 0:
        stats.warnings.append(f"Convención de hándicap invertida detectada ({disagree} vs {agree}); se corrige el signo")
    settings = ValueSettings(cfg.kelly_fraction, cfg.initial_bankroll, sign, cfg.nba_offer)
    ctxs = build_contexts(bet, participants, sched, teams, now, args.hours, stats, injuries)
    if not ctxs:
        print(_nba_window_note(bet, bet_slug, now, args.hours))
        print(_nba_fixture_sample(bet))
    df = pinnacle_columns(evaluate(bet, bet_slug, refs, markets, ctxs, settings, stats), pin, markets)

    used, limit = api.usage()
    print(f"Casa: {bet_slug} | referencia: {ref_label or '-'} | partidos: {len(ctxs)} | "
          f"peticiones OddsPapi: {used}/{limit}")
    if bet_slug and not api.has_player_props(bet_slug) and (api.subscription().get("bookmakers") or {}):
        print("[info] Tu plan no incluye props de jugadores para esta casa; solo se analizan mercados de equipo.")
    for w in stats.warnings:
        print(f"[aviso] {w}")
    print("Selecciones: " + ", ".join(f"{k}={v}" for k, v in sorted(stats.counts.items())))
    _print_injuries(ctxs)
    return df, bet_slug, ref_label, len(ctxs)


def _nba(cfg: Config, args, api: OddsPapi, store: Store, now: pd.Timestamp, estado: dict | None,
         forced: bool) -> tuple[pd.DataFrame, str | None, str | None, int]:
    """La parte de la NBA del informe (`_nba_plan` y `_nba_odds`). Un fallo de OddsPapi o de la red no tumba el
    informe: sale sin la NBA. La consulta queda apuntada en `estado` si se hizo, o si el presupuesto no la deja (no se
    reintenta cada hora); tras otro error, la ejecución siguiente la repite."""
    sched = nba_data.schedule(cfg, args.refresh)
    cache_min, scheduled = _nba_plan(cfg, args, sched, now, estado, forced)
    if cache_min is None:
        return pd.DataFrame(), None, None, 0
    try:
        out = _nba_odds(cfg, args, api, store, now, sched, cache_min)
        done = True
    except (OddsPapiError, requests.RequestException) as exc:
        print(f"[aviso] NBA: sin cuotas de OddsPapi ({exc}); el informe sale sin la NBA")
        out, done = (pd.DataFrame(), None, None, 0), isinstance(exc, QuotaError)
    if scheduled and done:
        estado["nba"] = now
    # La hora de las cuotas, como en el fútbol: reutilizadas, pueden tener hasta 4 h. Con más de signals.STALE la app
    # no las apuesta y la página avisa de cuándo son.
    seen = now if scheduled or estado is None else estado.get("nba")
    if not out[0].empty and seen is not None:
        out[0]["cuotas_de"] = seen.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
    return out


def _football(cfg: Config, api: OddsPapi, now: pd.Timestamp, hours: float, estado: dict | None = None,
              forced: bool = False) -> pd.DataFrame:
    """Cuotas 1X2 de fútbol evaluadas (futbol_diario), con FUTBOL=1. Un fallo no tumba el informe de la NBA. En la
    nube (`estado`), se piden cuando algún partido las pide (`horario`) y, a mano (`forced`), las de las ligas que juegan
    dentro del alcance si no se pidieron hace menos de ODDS_CACHE_MINUTES; la consulta queda apuntada en `estado`."""
    if not cfg.football:
        return pd.DataFrame()
    ref = next((s.strip() for s in cfg.ref_bookmaker.split(",") if s.strip()), "betfair-ex")
    path = Path("docs") / futbol_diario.FILE
    odds_api = TheOddsApi(cfg.odds_api_key, cfg.odds_api_budget) if cfg.odds_api_key and ref == "betfair-ex" else None
    last = estado.get("futbol") if estado is not None else None
    recent = last is not None and now - last < pd.Timedelta(minutes=cfg.odds_cache_minutes)
    try:
        if estado is None or (forced and not recent):
            snap, done = futbol_diario.refresh(api, path, now, hours, cfg.bet_bookmaker, ref, odds_api=odds_api)
        else:
            snap, done = futbol_diario.refresh(api, path, now, horario.ANTES_MAX / pd.Timedelta(hours=1),
                                               cfg.bet_bookmaker, ref, scheduled=True, last=last, odds_api=odds_api)
        if done and estado is not None:
            estado["futbol"] = now
        fut = futbol_diario.rows(snap, now, hours, cfg.football_offer, cfg.initial_bankroll, cfg.kelly_fraction)
    except Exception as exc:  # noqa: BLE001 - sin fútbol, el informe de la NBA sale igual
        print(f"[aviso] fútbol: {exc}")
        return pd.DataFrame()
    games = fut["partido"].nunique() if not fut.empty else 0
    print(f"Fútbol: {games} partidos por empezar en las próximas {hours:.0f} h con cuotas de las últimas "
          f"{horario.CONSULTA_ANTES_H[1]} h"
          + ("" if cfg.football_offer else " (sin el pago anticipado: FUTBOL_PAGO_ANTICIPADO=0)"))
    return fut


def cmd_report(cfg: Config, args, signals_summary: dict | None = None, estado: dict | None = None,
               forced: bool = False, prior=()) -> pd.DataFrame | None:
    """Informe del día: evalúa las cuotas de la NBA y, con FUTBOL=1, las del fútbol, elige las ganadoras (en_plan) y
    las apuestas de prueba (en_explorar) y escribe la página. Devuelve las cuotas evaluadas (None si no hay) para el
    registro de señales. `signals_summary` es el resumen del registro que va en los datos de la página (si no, el de
    docs/senales.json si existe). `estado` (docs/estado.json, en la nube) dice cuándo se pidieron las últimas cuotas de
    cada deporte, para pedirlas solo cuando toca (`horario`); `forced`, la ejecución lanzada a mano, que las pide igual.
    `prior`: las apuestas de la app de ejecuciones anteriores (`signals.placed`), que cuentan para los topes."""
    min_ev = cfg.min_ev if args.min_ev is None else args.min_ev
    rules = dataclasses.replace(_rules(cfg), min_ev=min_ev)
    if signals_summary is None:
        signals_summary = _signals_summary(Path("docs") / signals.FILE, rules)
    store = Store(cfg.data_dir / "nbavalue.sqlite")
    api = OddsPapi(cfg.oddspapi_key, store, cfg.monthly_budget)
    now = pd.Timestamp.now(tz="UTC")
    until = now + pd.Timedelta(hours=args.hours)  # el alcance: los partidos que empiezan antes
    df, bet_slug, ref_label, n_games = _nba(cfg, args, api, store, now, estado, forced)
    fut = _football(cfg, api, now, args.hours, estado, forced)
    book = bet_slug or cfg.bet_bookmaker
    if not fut.empty:
        df = pd.concat([df, fut], ignore_index=True) if not df.empty else fut
        ref_label = ref_label or fut["casa_ref"].iloc[0]
    if df.empty:
        print("Sin cuotas que analizar.")
        _empty_index(cfg, book, signals_summary, until, min_ev)
        return None

    bank = {"actual": cfg.initial_bankroll, "en_juego": 0.0}  # banca nominal: la página da el % de la banca
    df = grade_frame(df.sort_values("EV", ascending=False), rules)
    plan = daily_plan(df, rules, bank, ("A", "B"))
    # en_plan: elegida por el plan sin mirar el importe (la página lo da en % de la banca y en euros con 100 €);
    # stake_plan: el importe para la banca nominal.
    taken = plan_candidates(df, rules, ("A", "B"), prior)
    df["en_plan"] = df.index.isin(taken)
    df["stake_plan"] = plan["stake"].reindex(df.index)
    df["redondeada"] = plan["redondeada"].reindex(df.index)
    # en_explorar: apuestas de prueba con el importe mínimo (la misma lógica donde aún no hay pruebas). Solo con
    # APUESTAS_PRUEBA=1: si no, la página solo propone recomendadas y el registro de señales mide igual las de prueba
    df["en_explorar"] = (df.index.isin(explore_candidates(df, rules, taken, prior=prior)) if cfg.explore_bets
                         else False)
    stamp = pd.Timestamp.now().strftime("%Y%m%d_%H%M")
    out = cfg.reports_dir / f"value_{stamp}.csv"
    df.to_csv(out, index=False, encoding="utf-8-sig")
    n_fut = fut["partido"].nunique() if not fut.empty else 0
    games = f"{n_games} partidos NBA" + (f" y {n_fut} de fútbol" if n_fut else "")
    meta = (f"{pd.Timestamp.now(tz=LOCAL_TZ).strftime('%d/%m/%Y %H:%M')} | {book} frente a "
            f"{ref_label or 'sin referencia'} | {games} | {len(df)} cuotas analizadas")
    html = write_html(df, out.with_suffix(".html"), meta, book, _page_state(cfg, min_ev, until), signals_summary)
    shutil.copyfile(html, cfg.reports_dir / "index.html")  # última versión, la que se publica en docs/

    _print_plan(plan, cfg.initial_bankroll)
    _print_explore(df[df["en_explorar"]], cfg.min_stake)
    view = df if args.all else df[(df["EV"] >= min_ev) & (df["cuota"] <= cfg.max_odds)]
    if not args.all:
        view = view[(view["nota"] != "X") & ~view.index.isin(plan.index)]
    view = view.sort_values(["score", "EV"], ascending=False).head(args.top)
    print(f"\nOtras apuestas no descartadas con EV >= {min_ev:.1%} (cuota <= {cfg.max_odds}), por puntuación: "
          f"{len(view)}\n")
    if not view.empty:
        pct = lambda x: "" if pd.isna(x) else f"{x:.1%}"  # noqa: E731
        cols = ["id", "nota", "score", "partido", "mercado", "seleccion", "cuota", "p", "EV", "stake", "casa_ref",
                "aviso"]
        print(view[cols].to_string(index=False, formatters={"p": pct, "EV": pct, "cuota": lambda x: f"{x:.2f}"}))
    print(f"\nInforme completo: {html}  (CSV: {out})")
    if not args.no_open:
        webbrowser.open(html.resolve().as_uri())
    return df


REPO = "MRspookyman/nba-value"  # el repositorio de GitHub donde corre la nube (GITHUB_REPOSITORY en Actions)
WORKFLOW = "daily.yml"


def _site_url() -> str:
    """La página en GitHub Pages (https://<usuario>.github.io/<repositorio>/): a donde lleva tocar el aviso."""
    owner, name = (os.environ.get("GITHUB_REPOSITORY") or REPO).split("/", 1)
    return f"https://{owner.lower()}.github.io/{name}/"


def _page_state(cfg: Config, min_ev: float, until: pd.Timestamp | None = None) -> dict:
    """Reglas que usa la página (Kelly, mínimos y filtros del stake), cuándo se generó (para avisar si las
    cuotas son viejas), hasta qué hora de inicio mira el informe (`until`, el alcance), la banca de la app, cuántas
    horas antes de cada partido se piden sus cuotas (`horario`) y el enlace al workflow en GitHub Actions
    (`actualizar`, el botón «Actualizar» de la página: allí se lanza a mano)."""
    rules = _rules(cfg)
    repo = os.environ.get("GITHUB_REPOSITORY") or REPO
    run = f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{repo}/actions/workflows/{WORKFLOW}"
    return {"banca_nominal": cfg.initial_bankroll, "kelly": cfg.kelly_fraction, "min_stake": cfg.min_stake,
            "max_exposure": cfg.max_exposure, "min_ev": min_ev, "max_odds": cfg.max_odds,
            "min_odds": rules.min_odds, "max_gap": rules.max_gap, "explore_min_ev": EXPLORE_MIN_EV,
            "max_explore": MAX_EXPLORE, "max_explore_futbol": MAX_EXPLORE_FUTBOL, "graduar_n": signals.GRADUATE_N,
            "futbol": cfg.football, "futbol_oferta": cfg.football_offer, "futbol_ligas": FOOTBALL_LEAGUES,
            "futbol_min_odds": FOOTBALL_MIN_ODDS, "fair_ev": FAIR_EV, "bf_max_margin": BF_MAX_MARGIN,
            "generado": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"),
            "hasta_utc": until.isoformat(timespec="seconds") if until is not None else None,
            "banca": float(signals.BANK), "consulta_antes_h": list(horario.CONSULTA_ANTES_H), "actualizar": run,
            "pruebas": cfg.explore_bets}


def _empty_index(cfg: Config, book: str, signals_summary: dict | None, until: pd.Timestamp, min_ev: float) -> None:
    """Sin cuotas de bet365: la misma página «Qué apostar», sin apuestas."""
    meta = pd.Timestamp.now(tz=LOCAL_TZ).strftime("%d/%m/%Y %H:%M")
    write_html(pd.DataFrame({"stake_plan": []}), cfg.reports_dir / "index.html", meta, book,
               _page_state(cfg, min_ev, until), signals_summary)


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


def _print_injuries(ctxs: dict[str, GameContext]) -> None:
    """Bajas del parte de ESPN de cada partido que valen algo (impacto > 0: venían jugando)."""
    print("\nLesiones (ESPN):")
    for c in sorted(ctxs.values(), key=lambda c: c.start):
        hurt = [i for lst in c.injuries.values() for i in lst if i.impact > 0]
        names = ", ".join(f"{i.player} ({i.status}, {i.impact:.1f})" for i in hurt)
        print(f"  {c.label}: {names or 'sin bajas relevantes'}")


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


def _starts(cfg: Config, now: pd.Timestamp) -> dict[str, list[pd.Timestamp]]:
    """Hora de inicio de los partidos por jugar de cada deporte, de ESPN (gratis): la NBA, del calendario de la
    temporada (en la caché de data/ si es reciente); el fútbol, con FUTBOL=1, los de las ligas del informe en las
    próximas horas. Si ESPN no responde, ese deporte sale vacío (lo dice el registro)."""
    out: dict[str, list[pd.Timestamp]] = {"nba": [], "futbol": []}
    try:
        out["nba"] = nba_starts(nba_data.schedule(cfg), now)
    except (RuntimeError, requests.RequestException) as exc:
        print(f"[aviso] ESPN: sin el calendario de la NBA ({exc})")
    if cfg.football:
        futbol_diario.upcoming(now, horario.ANTES_MAX / pd.Timedelta(hours=1), starts=out["futbol"])
    return out


def cmd_due(cfg: Config, args) -> None:
    """¿Toca la actualización completa en esta ejecución de cada hora? (`horario`, sin peticiones de OddsPapi). En
    GitHub Actions lo escribe en $GITHUB_OUTPUT: due=true|false y motivo."""
    now = pd.Timestamp.now(tz="UTC")
    plan = horario.plan(now, _starts(cfg, now), horario.load(Path("docs") / horario.FILE))
    reason = plan.reason()
    print(f"{'Toca' if plan.due else 'No toca'} actualizar: {reason}")
    if out := os.environ.get("GITHUB_OUTPUT"):
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(f"due={'true' if plan.due else 'false'}\nmotivo={reason}\n")


def cmd_daily(cfg: Config, args) -> None:
    """Actualización completa en GitHub Actions: informe, registro de apuestas y resultados en docs/ (GitHub Pages).
    La lanza el workflow cuando toca (`due`) o a mano (`--forzar`); el commit de docs/ lo hace el workflow
    (.github/workflows/daily.yml)."""
    start = pd.Timestamp.now(tz="UTC")
    print(f"=== {start:%Y-%m-%d %H:%M} UTC actualización" + (" lanzada a mano" if args.forzar else ""))
    site = Path("docs")
    site.mkdir(exist_ok=True)
    estado = horario.load(site / horario.FILE)
    rules = _rules(cfg)
    # Primero los resultados y las cuotas de cierre (las de los partidos con señales, aunque no salgan en la lista de
    # terminados de la liga): con ellas el registro de señales mide el CLV de lo de anoche y el resumen de la página
    # sale al día.
    log_path = site / signals.FILE
    try:
        log = signals.load(log_path)
    except Exception as exc:  # noqa: BLE001 - el registro es para medir: sin él, el informe sale igual
        print(f"[aviso] registro de señales: {exc}")
        log = None
    res = cloud.update(cfg, site / "resultados.json", wanted=signals.closing_wanted(log, start) if log else None)
    closed = 0
    if log is not None:
        try:
            closed = signals.settle(log, res.get("cierre") or {}, pd.Timestamp.now(tz="UTC"),
                                    res.get("partidos") or {})
        except Exception as exc:  # noqa: BLE001
            print(f"[aviso] registro de señales: {exc}")
            log = None
    if log is not None:
        try:
            _pinnacle(cfg, log)
        except Exception as exc:  # noqa: BLE001 - la comprobación con Pinnacle es solo para medir
            print(f"[aviso] Pinnacle: {exc}")
    summary = signals.summary(log, rules) if log is not None else {}
    report_args = argparse.Namespace(hours=cfg.hours_ahead, min_ev=None, top=15, all=False, no_ref=False,
                                     refresh_odds=False, refresh=True, no_open=True)
    prior = signals.placed(log, start) if log is not None else ()
    try:
        df = cmd_report(cfg, report_args, signals_summary=summary, estado=estado, forced=args.forzar, prior=prior)
    except Exception:
        # Las consultas hechas quedan apuntadas (el workflow sube docs/ aunque falle): si no, cada hora se volverían
        # a pedir y pagar las mismas cuotas mientras dure el fallo. El error sigue: GitHub avisa por correo.
        horario.save(site / horario.FILE, estado)
        raise
    shutil.copyfile(cfg.reports_dir / "index.html", site / "index.html")
    write_app_files(site)
    if log is not None:
        try:
            now = pd.Timestamp.now(tz="UTC")
            new = signals.record(log, df, now, rules)
            signals.save(log_path, log, now)
            sent = avisos.notify(cfg.ntfy_server, cfg.ntfy_topic, signals.new_bets(log, now), now, signals.BANK,
                                 rules.min_ev, _site_url())
            if sent:
                print(f"Aviso al móvil (ntfy): {sent} apuesta(s) nueva(s)")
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
    estado["ultima"] = start
    horario.save(site / horario.FILE, estado)
    print(f"Página lista en {site}/")


def cmd_historico(cfg: Config, args) -> None:
    """Descarga una temporada de ESPN (partidos, cajas de jugadores y líneas de cierre) y la guarda en CSV."""
    from . import espn

    season = args.season or cfg.season
    store = Store(cfg.data_dir / "nbavalue.sqlite")
    print(f"Descargando la temporada {season} de ESPN (la primera vez tarda unos minutos)...")
    games = espn.season_games(store, season)
    with_lines = sum(g["total"] is not None for g in games)
    print(f"{len(games)} partidos con estadísticas, {with_lines} con línea de total")
    espn.export(games, args.export, season)
    print(f"Exportado a {args.export}")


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
        print(f"Descargando historial de cuotas (gratis, ~16 s por partido nuevo) de {len(fixtures)} partidos...")
        print(f"Partidos nuevos o completados: {backtest_cuotas.fetch(api, markets, fixtures, hist)}")
    rows = backtest_cuotas.build_rows(hist, tlogs, teams, markets, args.decision_hours)
    if rows.empty:
        sys.exit("No hay partidos con historial de cuotas para el backtest")
    print(f"\nPrecisión {args.decision_hours:g} h antes del inicio, línea principal (log loss, menor es mejor):")
    print(backtest_cuotas.accuracy(rows).round(4).to_string())
    print("\nEV al cierre (CLV) de apostar en bet365 cuando Betfair sin margen da EV ≥ umbral (solo en el ganador). "
          "Fila '—' = apostar todo (lo que cuesta el margen):")
    print(backtest_cuotas.strategies(rows).round(3).to_string(index=False))
    text = backtest_cuotas.others_report(rows, args.decision_hours)
    by_hour = {h: rows if h == args.decision_hours else backtest_cuotas.build_rows(hist, tlogs, teams, markets, h)
               for h in backtest_cuotas.HOURS}
    text += backtest_cuotas.devig_report(by_hour)
    text += backtest_cuotas.band_report(by_hour)
    text += backtest_cuotas.hours_report(by_hour)
    (cfg.reports_dir / "cuotas_otras_casas.md").write_text(text, encoding="utf-8")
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
        text = futbol.discover(api, cfg.bet_bookmaker, cfg.ref_bookmaker.split(",")[0].strip(), _rules(cfg),
                               cfg.football_offer)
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
    rep.add_argument("--no-ref", action="store_true", help="No pide la casa de referencia (ahorra 1 petición)")
    rep.add_argument("--refresh-odds", action="store_true", help="Ignora la caché de cuotas")
    rep.add_argument("--refresh", action="store_true", help="Vuelve a descargar estadísticas NBA")
    rep.add_argument("--no-open", action="store_true", help="No abre el informe HTML en el navegador")

    acc = sub.add_parser("account", help="Cuota usada y casas disponibles en OddsPapi (no consume peticiones)")
    acc.add_argument("--detalle", action="store_true",
                     help="Lista de casas, campos de las cuotas en caché e historial gratis de otras casas")
    sub.add_parser("show", help="Abre en el navegador el último informe HTML")

    sub.add_parser("due", help="¿Toca actualizar en esta ejecución de cada hora? Sin peticiones de OddsPapi "
                               "(GitHub Actions: due=true|false en $GITHUB_OUTPUT)")
    dy = sub.add_parser("daily", help="Actualización de la nube (GitHub Actions): informe, registro y resultados en "
                                      "docs/")
    dy.add_argument("--forzar", action="store_true",
                    help="Lanzada a mano: pide las cuotas de los partidos del alcance aunque no les toque")

    hi = sub.add_parser("historico",
                        help="Descarga una temporada de ESPN (partidos, jugadores y líneas de cierre) en CSV")
    hi.add_argument("--season", help="Temporada, p. ej. 2025-26 (por defecto la actual)")
    hi.add_argument("--export", default="historico", help="Carpeta de destino (por defecto historico)")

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
        {"due": cmd_due, "report": cmd_report, "account": cmd_account, "show": cmd_show, "daily": cmd_daily,
         "historico": cmd_historico, "backtest-cuotas": cmd_backtest_odds,
         "futbol": cmd_futbol}[args.cmd](cfg, args)
    except OddsPapiError as exc:
        sys.exit(f"Error OddsPapi: {exc}")


if __name__ == "__main__":
    main()
