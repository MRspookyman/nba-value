"""Fútbol en el informe diario: el resultado final (1X2) de las cinco grandes ligas y la Championship con el pago
anticipado de bet365.

La regla (ESTUDIO.md, «Fútbol: la regla y el pago anticipado»): apostar al 1 o al 2 en bet365 cuando Betfair Exchange
sin margen, más lo que añade el pago anticipado (bet365 da por ganada la apuesta si el equipo se pone dos goles por
delante, aunque luego no gane), ve al menos un 3 % de ventaja, con los filtros de las ganadoras de la NBA (cuota de
1,30 a 5; Betfair y bet365 sin margen a menos de 12 puntos). En el backtest (8 ligas, 2024-25 a 2026-27) batió al
cierre un +3,9 % de media en 700 apuestas (intervalo del 95 %: +3,2 % a +4,6 %); sin la oferta, −4,0 %: toda la
ventaja es la oferta. Por liga (`selection.football_rule`): recomendada en la Premier League, LaLiga, la Bundesliga y
la Ligue 1 con cuota de 2,50 o más; de prueba (con el mínimo) en la Serie A y por debajo de 2,50. El registro de
señales mide su CLV.

- `refresh`: cuotas 1X2 de bet365 y de Betfair de las ligas que, según ESPN (gratis), juegan en las próximas horas,
  cuando sus partidos las piden (`horario`: entre 1 y 4 h antes de cada partido; una consulta sirve para los que
  empiezan seguidos), si quedan peticiones para la NBA y para el fútbol de los días que faltan del mes. Se guardan en
  docs/futbol.json, que también dice qué partidos hay que liquidar.
- `rows`: las cuotas recientes (de menos de `horario.ANTES_MAX`) de los partidos por empezar, con las columnas de las
  de la NBA (`value.evaluate`).
- `update_results`: goles (ESPN) y cuotas de cierre de bet365 (historial de OddsPapi, gratis) de los partidos ya
  terminados, en docs/resultados.json, para que la página liquide sola y mida el CLV.

docs/futbol.json: {"generado": ISO UTC de la última consulta con cuotas, "casa", "referencia",  (visto: la de cada partido)
                   "partidos": [{fixture_id, torneo, liga, inicio_utc, p1, p2, local, visitante, enlace, visto,
                                 casa: {outcomeId: cuota}, ref: {outcomeId: cuota},
                                 bolsa: {outcomeId: {bf_dinero, bf_venta, bf_dinero_venta}} (libro de Betfair),
                                 forma_local, forma_visitante (de ESPN, si la da)}, ...]}  # uno por línea
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from . import horario, theoddsapi
from .futbol import ESPN, ODDSPAPI_LEAGUES, _rows, leads, name_score, parse_goals
from .oddspapi import OddsPapiError, QuotaError
from .probability import devig, expected_value, kelly
from .value import BOOK_MAX_OVERROUND, LOCAL_TZ, REF_MAX_OVERROUND, exchange_depth, market_prices, pick_id

FILE = "futbol.json"
MARKET = "101"                                 # «Full Time Result» de OddsPapi: el 1X2 a 90 minutos
SIDES = {"101": "1", "102": "X", "103": "2"}   # outcomeId -> resultado
MARKET_NAME = "Resultado final"
LEAGUES = ODDSPAPI_LEAGUES                     # id de torneo en OddsPapi -> (nombre, liga en ESPN)
REF_CHUNK = 3        # Betfair: ligas por petición (3 a la vez funcionó en el sondeo; más no se ha probado)
# Reservas del presupuesto mensual (ver el cálculo en horario.py): la NBA, unas 2 consultas por noche de 2 peticiones y
# la lista de partidos terminados para los cierres; el fútbol, de media 2 al día (unas 60 al mes).
NBA_PER_DAY = 5
FUTBOL_PER_DAY = 2
KEEP_AHEAD = pd.Timedelta(hours=12)      # se guardan los partidos hasta 12 h más allá del horizonte del informe
WINDOW = pd.Timedelta(days=21)           # partidos jugados que se guardan para liquidar (como resultados.json)
END_AFTER = pd.Timedelta(hours=2, minutes=15)  # un partido, con el descanso, dura unas dos horas
MATCH_SLACK = pd.Timedelta(hours=6)      # diferencia máxima de hora de inicio entre OddsPapi y ESPN
GAME_PREFIX = "fut:"                     # clave de los partidos de fútbol en resultados.json
MAX_CLOSING_PER_RUN = 60                 # /historical-odds tarda 5,1 s por llamada
EMPTY_RETRY_S = 24 * 3600
# Pago anticipado: P(ponerse dos goles por delante y no ganar) según la probabilidad de ganar. Tabla de ESTUDIO.md
# (21.628 partidos de 8 ligas, de 2019-20 a 2026-27, con el cierre sin margen), en el centro de cada tramo de 10
# puntos; el de 90-100 % (43 partidos) no entra. Fuera de los extremos se toma el valor del extremo.
OFFER_P = (0.05, 0.15, 0.25, 0.35, 0.45, 0.55, 0.65, 0.75, 0.85)
OFFER_X = (0.0216, 0.0209, 0.0192, 0.0175, 0.0186, 0.0161, 0.0207, 0.0121, 0.0128)


def offer_extra(p: float) -> float:
    """Lo que el pago anticipado añade a la probabilidad de cobrar una apuesta al 1 o al 2 que gana con prob. `p`."""
    return float(np.interp(p, OFFER_P, OFFER_X))


def _iso(ts) -> str:
    return pd.Timestamp(ts).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def _int(x) -> int | None:
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------------------------------------ docs/futbol.json
def load(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return {"generado": data.get("generado"), "casa": data.get("casa"), "referencia": data.get("referencia"),
            "fuente_ref": data.get("fuente_ref"),
            "partidos": [f for f in data.get("partidos") or [] if isinstance(f, dict) and f.get("fixture_id")]}


def save(path: Path, snap: dict) -> Path:
    """Un partido por línea, por hora de inicio (los diffs de git se leen bien)."""
    items = sorted(snap["partidos"], key=lambda f: (f["inicio_utc"], str(f["fixture_id"])))
    body = ",\n".join(json.dumps(f, ensure_ascii=False, separators=(",", ":"), sort_keys=True) for f in items)
    head = json.dumps({k: snap.get(k) for k in ("generado", "casa", "referencia", "fuente_ref")}, ensure_ascii=False,
                      separators=(",", ":"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(head[:-1] + f',"partidos":[\n{body}\n]}}\n', encoding="utf-8")
    return path


def fixture_ids(snap: dict, since: pd.Timestamp | None = None) -> set[str]:
    """Ids de los partidos de `snap` (que empiezan desde `since`, si se da)."""
    return {str(f["fixture_id"]) for f in snap["partidos"]
            if since is None or pd.Timestamp(f["inicio_utc"]) >= since}


# ------------------------------------------------------------------------------------------------------ cuotas
def _espn(get, slug: str, dates: str) -> list[dict]:
    resp = get(ESPN.format(slug=slug), params={"dates": dates, "limit": 1000}, timeout=30,
               headers={"User-Agent": "Mozilla/5.0"})
    resp.raise_for_status()
    return resp.json().get("events") or []


def _espn_window(get, slug: str, start: pd.Timestamp, end: pd.Timestamp) -> list[dict]:
    """Partidos de ESPN de `slug` en los meses que van de `start` a `end`: una petición por mes (dates=AAAAMM, como el
    estudio y el calendario de la NBA). En el fútbol ESPN rechaza los rangos de días (400). Si falla un mes, se piden
    sus días de la ventana uno a uno (dates=AAAAMMDD); si también fallan, el error sube."""
    s, e = (pd.Timestamp(t).tz_convert("UTC").tz_localize(None) for t in (start, end))
    out, ids = [], set()
    for month in pd.period_range(s.to_period("M"), e.to_period("M"), freq="M"):
        try:
            events = _espn(get, slug, month.strftime("%Y%m"))
        except (requests.RequestException, ValueError):
            days = pd.date_range(max(s.normalize(), month.start_time), min(e.normalize(), month.end_time.normalize()))
            events = [ev for d in days for ev in _espn(get, slug, f"{d:%Y%m%d}")]
        for ev in events:  # por si ESPN repite un partido en el borde de dos meses
            if ev.get("id") is None or ev["id"] not in ids:
                ids.add(ev.get("id"))
                out.append(ev)
    return out


def upcoming(now: pd.Timestamp, hours: float, get=None, log=print, keep: list[dict] | None = None,
             starts: list[pd.Timestamp] | None = None) -> dict[int, int | None]:
    """Partidos de cada liga que empiezan en las próximas `hours` horas según ESPN (gratis); None si ESPN no responde
    para esa liga. Con `keep`, le añade esos partidos con los nombres y la forma de cada equipo (`scheduled`); con
    `starts`, su hora de inicio (la que usa `horario`)."""
    get = get or requests.get
    end = now + pd.Timedelta(hours=hours)
    out: dict[int, int | None] = {}
    for tid, (_, slug) in LEAGUES.items():
        try:
            events = _espn_window(get, slug, now, end)
        except (requests.RequestException, ValueError) as exc:
            log(f"[aviso] ESPN {slug}: {exc}")
            out[tid] = None
            continue
        n = 0
        for e in events:
            start = pd.to_datetime(e.get("date"), utc=True, errors="coerce")
            state = ((e.get("status") or {}).get("type") or {}).get("state")
            if not (pd.notna(start) and now < start <= end and state in (None, "pre")):
                continue
            n += 1
            if starts is not None:
                starts.append(start)
            if keep is not None and (s := scheduled(e)) is not None:
                keep.append(s)
        out[tid] = n
    return out


def _form(c: dict) -> str:
    """Los últimos resultados de un equipo según ESPN («WWDLW»: ganó, empató, perdió), o '' si no los da."""
    form = str(c.get("form") or "").strip().upper()
    return form if 0 < len(form) <= 10 and set(form) <= set("WDL") else ""


def scheduled(e: dict) -> dict | None:
    """Partido de ESPN por jugar, con lo que necesita `match_event` y la forma de cada equipo (`forma_l`, `forma_v`)."""
    comp = (e.get("competitions") or [{}])[0]
    side = {c.get("homeAway"): c for c in comp.get("competitors") or [] if isinstance(c, dict)}
    start = pd.to_datetime(e.get("date") or comp.get("date"), utc=True, errors="coerce")
    if set(side) != {"home", "away"} or pd.isna(start):
        return None
    team = {h: side[h].get("team") or {} for h in side}
    return {"_inicio": start, "local": team["home"].get("displayName") or "",
            "local_corto": team["home"].get("shortDisplayName") or "",
            "visitante": team["away"].get("displayName") or "",
            "visitante_corto": team["away"].get("shortDisplayName") or "",
            "forma_l": _form(side["home"]), "forma_v": _form(side["away"])}


def attach_form(snap: dict, events: list[dict], now: pd.Timestamp) -> int:
    """Pone en los partidos por empezar de `snap` la forma de cada equipo según ESPN (`forma_local`, `forma_visitante`,
    en el orden de OddsPapi). Es contexto para la ficha de la página: no entra en la decisión (ESTUDIO.md: la forma ya
    está en la cuota de cierre). Devuelve en cuántos partidos la ha puesto."""
    n = 0
    for f in snap["partidos"]:
        if pd.Timestamp(f["inicio_utc"]) <= now:
            continue
        m = match_event(f, events)
        if m is None:
            continue
        e, swapped = m
        home, away = (e["forma_v"], e["forma_l"]) if swapped else (e["forma_l"], e["forma_v"])
        if home or away:
            f.update(forma_local=home, forma_visitante=away)
            n += 1
    return n


def _days_left(now: pd.Timestamp) -> int:
    """Días del mes que quedan después de hoy (el plan gratuito se cuenta por mes)."""
    return (now.normalize() + pd.offsets.MonthEnd(0)).day - now.day


def nba_reserve(now: pd.Timestamp) -> int:
    """Peticiones que necesita la NBA el resto del mes, hoy incluido."""
    return NBA_PER_DAY * (_days_left(now) + 1)


def football_reserve(now: pd.Timestamp) -> int:
    """Peticiones del fútbol de cada día que queda del mes, sin contar hoy: las consultas de hoy no pueden dejar sin
    cuotas otro día."""
    return FUTBOL_PER_DAY * _days_left(now)


def _prices(f: dict, slug: str) -> dict[str, float] | None:
    """Las tres cuotas 1X2 activas de una casa en un partido de /odds-by-tournaments, o None."""
    book = (f.get("bookmakerOdds") or {}).get(slug) or {}
    if book.get("suspended") or book.get("bookmakerIsActive") is False:
        return None
    market = (book.get("markets") or {}).get(MARKET)
    if not market or not market.get("marketActive", True):
        return None
    prices = market_prices(market, "0")
    return prices if set(prices) == set(SIDES) else None


def _depth(f: dict, slug: str) -> dict[str, dict]:
    """Dinero de la bolsa en el 1X2 de un partido: {outcomeId: exchange_depth} de los resultados con libro."""
    market = ((((f.get("bookmakerOdds") or {}).get(slug) or {}).get("markets") or {}).get(MARKET) or {})
    out = {}
    for oid, oc in (market.get("outcomes") or {}).items():
        if d := exchange_depth((oc.get("players") or {}).get("0")):
            out[str(oid)] = d
    return out


def alt_reference(book: list[dict], events: list[dict]) -> dict[str, dict]:
    """Betfair (y Pinnacle, si está) de The Odds API para los partidos de bet365 de OddsPapi: {fixture_id: {"ref":
    {outcomeId: cuota}, "pin": ...}}. Se emparejan como con ESPN (`match_event`: hora y nombres); si The Odds API da
    los equipos al revés, se giran el 1 y el 2."""
    evs = [{"_inicio": pd.to_datetime(e.get("commence_time"), utc=True), "local": e.get("home_team") or "",
            "local_corto": e.get("home_team") or "", "visitante": e.get("away_team") or "",
            "visitante_corto": e.get("away_team") or "", "_ev": e} for e in events if e.get("commence_time")]
    out: dict[str, dict] = {}
    for f in book:
        start = pd.to_datetime(f.get("startTime"), utc=True, errors="coerce")
        if pd.isna(start) or not f.get("fixtureId"):
            continue
        m = match_event({"inicio_utc": start.isoformat(), "local": f.get("participant1Name") or "",
                         "visitante": f.get("participant2Name") or ""}, evs)
        if m is None:
            continue
        e, swapped = m[0]["_ev"], m[1]
        entry = {}
        for key, book_key in (("ref", theoddsapi.BETFAIR), ("pin", theoddsapi.PINNACLE)):
            if (p := theoddsapi.prices(e, book_key)) is not None:
                one, two = (p["away"], p["home"]) if swapped else (p["home"], p["away"])
                entry[key] = {"101": one, "102": p["draw"], "103": two}
        if "ref" in entry:
            out[str(f["fixtureId"])] = entry
    return out


def merge(snap: dict, book: list[dict], exch: list[dict], bet: str, ref: str, now: pd.Timestamp,
          until: pd.Timestamp, alt: dict[str, dict] | None = None) -> int:
    """Añade o actualiza en `snap` los partidos por empezar (hasta `until`) con las cuotas 1X2 de las dos casas, y
    quita los de hace más de WINDOW. Betfair sale de `exch` (OddsPapi, con su libro de órdenes) o, con `alt`
    (`alt_reference`), de The Odds API, con Pinnacle si lo da (`pin`). Devuelve cuántos partidos tienen cuotas
    nuevas; `generado` (y las casas) solo cambia si hay alguno."""
    ex = {str(f.get("fixtureId")): f for f in exch}
    by_id = {str(f["fixture_id"]): f for f in snap["partidos"]}
    n = 0
    for f in book:
        fid, tid = str(f.get("fixtureId") or ""), _int(f.get("tournamentId"))
        start = pd.to_datetime(f.get("startTime"), utc=True, errors="coerce")
        if not fid or tid not in LEAGUES or pd.isna(start) or not now < start <= until:
            continue
        if f.get("participant1Id") is None or f.get("participant2Id") is None:
            continue
        other = (alt or {}).get(fid) or {}
        b = _prices(f, bet)
        x = other.get("ref") if alt is not None else _prices(ex.get(fid) or {}, ref)
        if b is None or x is None:
            continue
        entry = {**by_id.get(fid, {}), "fixture_id": fid, "torneo": tid, "liga": LEAGUES[tid][0],
                 "inicio_utc": _iso(start), "p1": f["participant1Id"], "p2": f["participant2Id"],
                 "local": f.get("participant1Name") or "", "visitante": f.get("participant2Name") or "",
                 "enlace": ((f.get("bookmakerOdds") or {}).get(bet) or {}).get("fixturePath") or "",
                 "visto": _iso(now), "casa": b, "ref": x,
                 "bolsa": {} if alt is not None else _depth(ex.get(fid) or {}, ref)}
        entry.pop("pin", None)
        if other.get("pin"):
            entry["pin"] = other["pin"]
        by_id[fid] = entry
        n += 1
    snap["partidos"] = [f for f in by_id.values() if pd.Timestamp(f["inicio_utc"]) >= now - WINDOW]
    if n:
        snap.update(generado=_iso(now), casa=bet, referencia=ref,
                    fuente_ref="the-odds-api" if alt is not None else "oddspapi")
    return n


def _alt_events(odds_api, leagues: list[int], now: pd.Timestamp, hours: float, log) -> list[dict] | None:
    """Los partidos de `leagues` con Betfair y Pinnacle de The Odds API (1 crédito por liga con partidos), o None si
    no hay cliente o falla alguna liga: entonces Betfair sale de OddsPapi, como antes."""
    if odds_api is None:
        return None
    end = now + pd.Timedelta(hours=hours)
    try:
        events = [e for t in leagues for e in odds_api.h2h(t, now, end)]
    except (theoddsapi.OddsApiError, requests.RequestException, ValueError) as exc:
        log(f"[aviso] Fútbol: sin Betfair de The Odds API ({exc}); se pide a OddsPapi")
        return None
    return events


def refresh(api, path: Path, now: pd.Timestamp, hours: float, bet_wanted: str, ref_wanted: str, log=print,
            get=None, scheduled: bool = False, last: pd.Timestamp | None = None,
            odds_api=None) -> tuple[dict, bool]:
    """docs/futbol.json al día: pide las cuotas 1X2 de bet365 y de Betfair de las ligas con partidos en las próximas
    `hours` horas según ESPN. Con `scheduled` (la ejecución de cada hora), solo si alguno de esos partidos pide ya sus
    cuotas (`horario.pending`; `last`, la última consulta del fútbol).

    Nunca toca la reserva de la NBA para el resto del mes (`nba_reserve`) ni la del fútbol de los días que quedan
    (`football_reserve`). Cuesta 1 petición de OddsPapi para bet365 (todas las ligas) y, para Betfair, 1 por cada
    REF_CHUNK ligas o ninguna si Betfair sale de The Odds API (`odds_api`, `theoddsapi`). Devuelve el contenido y si
    la consulta queda hecha: pedida, aunque no traiga cuotas, o imposible por el presupuesto. Si falla OddsPapi o no
    llega ningún precio de Betfair, no se guarda nada y queda por hacer (la ejecución siguiente lo reintenta)."""
    snap = load(path)
    events: list[dict] = []
    starts: list[pd.Timestamp] = []
    ahead = upcoming(now, hours, get, log, keep=events, starts=starts)
    if scheduled and not horario.pending(starts, last, now):
        log("Fútbol: ningún partido pide cuotas ahora")
        return snap, False
    leagues = [t for t, n in ahead.items() if n]
    if not leagues:
        log(f"Fútbol: ningún partido de las ligas del informe en las próximas {hours:.0f} h; no se piden cuotas")
        return snap, False
    alt_events = _alt_events(odds_api, leagues, now, hours, log)
    need = 1 if alt_events is not None else 1 + math.ceil(len(leagues) / REF_CHUNK)
    try:
        used, limit = api.usage()
        cap = min(api.monthly_budget, limit or api.monthly_budget)
        nba, fut = nba_reserve(now), football_reserve(now)
        if used + need + nba + fut > cap:
            log(f"[aviso] Fútbol: no se piden cuotas. Van {used} peticiones de {cap} este mes y hay que guardar unas "
                f"{nba} para la NBA y {fut} para el fútbol de los días que quedan; ahora se gastarían {need}")
            return snap, True
        bet, ref = api.resolve_bookmaker(bet_wanted), api.resolve_bookmaker(ref_wanted)
        if not bet or not ref:
            log("[aviso] Fútbol: bet365 o Betfair no están en el plan de OddsPapi")
            return snap, True
        book = api.odds_by_tournaments(leagues, bet)
    except (OddsPapiError, requests.RequestException) as exc:
        log(f"[aviso] Fútbol: sin cuotas de bet365 ({exc})")
        return snap, isinstance(exc, QuotaError)
    exch: list[dict] = []
    alt = alt_reference(_rows(book), alt_events) if alt_events is not None else None
    if alt is not None and not alt:
        log("[aviso] Fútbol: The Odds API no trae Betfair de estos partidos; se pide a OddsPapi")
        alt = None
    ok = alt is not None
    for i in range(0, len(leagues) if alt is None else 0, REF_CHUNK):
        part = leagues[i:i + REF_CHUNK]
        try:
            exch += api.odds_by_tournaments(part, ref)
            ok = True
        except (OddsPapiError, requests.RequestException) as exc:
            log(f"[aviso] Fútbol: sin cuotas de Betfair de las ligas {part} ({exc})")
    if not ok:
        log("[aviso] Fútbol: sin Betfair no se guarda nada; se reintenta en la ejecución siguiente")
        return snap, False
    n = merge(snap, _rows(book), _rows(exch), bet, ref, now, now + pd.Timedelta(hours=hours) + KEEP_AHEAD, alt)
    form = attach_form(snap, events, now)
    if n:
        save(path, snap)
    try:
        spent = f"; van {api.usage()[0]} peticiones de {cap} este mes"
    except (OddsPapiError, requests.RequestException):
        spent = ""
    names = ", ".join(LEAGUES[t][0] for t in leagues)
    source = f" de The Odds API ({odds_api.used} créditos este mes)" if alt is not None else ""
    log(f"Fútbol: cuotas 1X2 de {n} partidos, de {bet} y {ref}{source} ({names}){spent}; forma de ESPN en {form}")
    return snap, True


def rows(snap: dict, now: pd.Timestamp, hours: float, offer: bool, bankroll: float,
         kelly_fraction: float) -> pd.DataFrame:
    """Las cuotas 1X2 de los partidos que empiezan en las próximas `hours` horas, de las pedidas hace menos de
    `horario.ANTES_MAX` (`cuotas_de` es la hora de las de cada partido), con las columnas
    de `value.evaluate` (más `deporte`, `liga`, `suma_ref`, `suma_casa`, `cuotas_de`, la forma de ESPN, `forma_local`
    y `forma_visitante`, y el dinero de Betfair, `bf_dinero`, `bf_venta` y `bf_dinero_venta`, si OddsPapi da el
    libro de órdenes). La probabilidad es la de Betfair sin margen; `p_extra`, lo que añade el pago anticipado al 1
    y al 2 (si `offer`)."""
    end = now + pd.Timedelta(hours=hours)
    bet, ref = snap.get("casa") or "bet365", snap.get("referencia") or "betfair-ex"
    order = list(SIDES)
    out = []
    for f in snap["partidos"]:
        start = pd.Timestamp(f["inicio_utc"])
        b, x = f.get("casa") or {}, f.get("ref") or {}
        seen = f.get("visto")
        if not seen or not 0 <= (now - pd.Timestamp(seen)) / horario.ANTES_MAX < 1 or not now < start <= end \
                or set(b) != set(SIDES) or set(x) != set(SIDES):
            continue
        s_ref, s_book = sum(1 / x[o] for o in order), sum(1 / b[o] for o in order)
        if not 0.98 <= s_ref <= REF_MAX_OVERROUND:
            continue  # Betfair sin liquidez en este partido: su precio no sirve de referencia
        p_ref = dict(zip(order, devig([x[o] for o in order])))
        p_book = dict(zip(order, devig([b[o] for o in order]))) if 0.98 <= s_book <= BOOK_MAX_OVERROUND else {}
        pin = f.get("pin") or {}
        # Pinnacle en el momento de la decisión (con The Odds API): se apunta para medir si confirmar con él mejora la
        # regla, como en el estudio de fútbol (+5 % de CLV cuando también veía ventaja, +1 % cuando no). No decide.
        p_pin = dict(zip(order, devig([pin[o] for o in order]))) if set(pin) == set(SIDES) else {}
        names = {"1": f["local"], "X": "Empate", "2": f["visitante"]}
        for oid, side in SIDES.items():
            price, p = float(b[oid]), p_ref[oid]
            extra = offer_extra(p) if offer and side != "X" else 0.0
            p_paid = min(p + extra, 1.0)
            info = {"kind": "1x2", "deporte": "futbol", "period": "game", "ot": False, "line": 0.0, "outcome": side,
                    "home": f["p1"], "away": f["p2"]}
            if side != "X":
                info["team"] = f["p1"] if side == "1" else f["p2"]
            if extra:
                info["early2"] = True
            out.append({
                "inicio": start.tz_convert(LOCAL_TZ).strftime("%d/%m %H:%M"),
                "partido": f"{f['local']} – {f['visitante']}",
                "mercado": MARKET_NAME, "seleccion": names[side], "cuota": price, "p_ref": p,
                "p": p, "p_push": 0.0, "p_extra": p_paid - p, "cuota_justa": 1 / p_paid,
                "EV": expected_value(p_paid, 0.0, price),
                "stake": round(bankroll * kelly_fraction * kelly(p_paid, 0.0, price), 2),
                "casa_ref": ref, "cuota_ref": float(x[oid]), "cuota_ref_otra": None, "cuota_otra": None,
                "suma_ref": round(s_ref, 4), "suma_casa": round(s_book, 4), "ref_fiable": "sharp",
                "p_casa": p_book.get(oid), "aviso": "", "link": f.get("enlace") or "",
                "id": pick_id(f["fixture_id"], MARKET, oid, "0"), "bookmaker": bet, "fixture_id": f["fixture_id"],
                "market_id": MARKET, "outcome_id": oid, "player_key": "0", "game_id": GAME_PREFIX + f["fixture_id"],
                "inicio_utc": start.isoformat(), "liquidacion": json.dumps(info), "deporte": "futbol",
                "liga": f.get("liga") or "", "cuotas_de": seen, "forma_local": f.get("forma_local") or "",
                "forma_visitante": f.get("forma_visitante") or "",
                **((f.get("bolsa") or {}).get(oid) or {}),
                **({"p_pin_vivo": p_pin[oid],
                    "ev_pin_vivo": expected_value(min(p_pin[oid] + (offer_extra(p_pin[oid]) if extra else 0.0), 1.0),
                                                  0.0, price)} if p_pin else {}),
            })
    return pd.DataFrame(out)


# ------------------------------------------------------------------------------------------ resultados y cierre
def _finished(snap: dict, now: pd.Timestamp) -> list[dict]:
    return [f for f in snap["partidos"] if now - WINDOW <= pd.Timestamp(f["inicio_utc"]) <= now - END_AFTER]


def match_event(f: dict, events: list[dict]) -> tuple[dict, bool] | None:
    """El partido de ESPN de `f`: misma hora de inicio (± MATCH_SLACK) y los nombres más parecidos, en el orden de
    OddsPapi o al revés (True si ESPN da como local a participant2). None si no hay uno claro."""
    start = pd.Timestamp(f["inicio_utc"])
    scored = []
    for n, e in enumerate(events):
        if abs(e["_inicio"] - start) > MATCH_SLACK:
            continue
        same = (name_score(f["local"], e["local"], e["local_corto"])
                + name_score(f["visitante"], e["visitante"], e["visitante_corto"])) / 2
        swap = (name_score(f["local"], e["visitante"], e["visitante_corto"])
                + name_score(f["visitante"], e["local"], e["local_corto"])) / 2
        scored += [(same, n, False), (swap, n, True)]
    if not scored:
        return None
    best, n, swapped = max(scored)
    rival = max((s for s, m, _ in scored if m != n), default=0.0)
    alone = all(m == n for _, m, _ in scored)
    if best - rival >= 0.1 and (best >= 0.5 or (alone and best >= 0.3)):
        return events[n], swapped
    return None


def result_entry(f: dict, event: dict, swapped: bool) -> dict:
    """Entrada de resultados.json: goles y máxima ventaja de cada equipo, por id de participante de OddsPapi (los de
    `liquidacion`). Sin la secuencia de goles no hay `max_lead` y el pago anticipado se marca a mano."""
    g1, g2 = (event["gv"], event["gl"]) if swapped else (event["gl"], event["gv"])
    k1, k2 = str(f["p1"]), str(f["p2"])
    out = {"inicio_utc": pd.Timestamp(f["inicio_utc"]).isoformat(), "deporte": "futbol", "pts": {k1: g1, k2: g2}}
    if event.get("goles") is not None:
        home, away = leads(event["goles"])
        l1, l2 = (away, home) if swapped else (home, away)
        out["max_lead"] = {k1: int(l1), k2: int(l2)}
    return out


def _results(data: dict, done: list[dict], get, log) -> None:
    todo = [f for f in done if GAME_PREFIX + str(f["fixture_id"]) not in data["partidos"]]
    by_league: dict[int, list[dict]] = {}
    for f in todo:
        by_league.setdefault(f["torneo"], []).append(f)
    found = 0
    for tid, fs in by_league.items():
        if tid not in LEAGUES:
            continue
        slug = LEAGUES[tid][1]
        starts = [pd.Timestamp(f["inicio_utc"]) for f in fs]
        try:
            raw = _espn_window(get, slug, min(starts) - pd.Timedelta(days=1), max(starts) + pd.Timedelta(days=1))
        except (requests.RequestException, ValueError) as exc:
            log(f"[aviso] ESPN {slug}: sin resultados de fútbol ({exc}); se reintentará")
            continue
        events = []
        for e in raw:
            g = parse_goals(e)
            start = pd.to_datetime(e.get("date"), utc=True, errors="coerce")
            if g and pd.notna(start):
                events.append({**g, "_inicio": start})
        for f in fs:
            m = match_event(f, events)
            if m is not None:
                data["partidos"][GAME_PREFIX + str(f["fixture_id"])] = result_entry(f, *m)
                found += 1
    if todo:
        log(f"Fútbol: {found} de {len(todo)} partidos terminados con resultado de ESPN")


def _closing(data: dict, done: list[dict], api, store, books: list[str], log) -> None:
    from .cloud import closing_prices  # cloud importa este módulo

    have = {k.split("|", 1)[0] for k in data["cierre"]}
    todo = [f for f in done if str(f["fixture_id"]) not in have
            and store.cache_get(f"cierre:vacio:{f['fixture_id']}", EMPTY_RETRY_S) is None]
    todo = sorted(todo, key=lambda f: f["inicio_utc"], reverse=True)[:MAX_CLOSING_PER_RUN]
    n = 0
    for f in todo:
        fid, start = str(f["fixture_id"]), pd.Timestamp(f["inicio_utc"])
        prices: dict[str, float] = {}
        try:
            for slug in books:
                prices = closing_prices(api.price_history(fid, slug), {MARKET}, start)
                if len(prices) == len(SIDES):
                    break
        except (OddsPapiError, requests.RequestException) as exc:
            log(f"[aviso] OddsPapi: historial de {fid} no disponible ({exc}); se reintentará en la próxima ejecución")
            return
        if len(prices) == len(SIDES):  # sin las tres no se puede quitar el margen
            data["cierre"].update({f"{fid}|{k}": v for k, v in prices.items()})
            n += 1
        else:
            store.cache_put(f"cierre:vacio:{fid}", True)
    if todo:
        log(f"Fútbol: cuotas de cierre de {n} de {len(todo)} partidos")


def update_results(data: dict, snap: dict, now: pd.Timestamp, api, store, books: list[str], log=print,
                   get=None) -> None:
    """Completa `data` (resultados.json) con los partidos de fútbol de `snap` ya terminados: resultado y máxima
    ventaja de cada equipo (clave fut:<fixture_id>) y cuotas de cierre de bet365 del 1X2 ("cierre")."""
    done = _finished(snap, now)
    if not done:
        return
    _results(data, done, get or requests.get, log)
    _closing(data, done, api, store, books, log)
