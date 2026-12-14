"""docs/resultados.json: resultados y cuotas de cierre de los últimos días, para liquidar las apuestas de la app y
medir el CLV del registro de señales.

{"generado": ISO UTC,
 "partidos": {game_id ESPN: {"inicio_utc", "pts", "quarters", "overtime", "max_lead" o, sin jugada a jugada,
                             "max_lead_aprox" (la ventaja al final de cada cuarto: cota inferior)},  # por team_id ESPN
              "fut:<fixture_id>": {"inicio_utc", "deporte": "futbol", "pts", "max_lead"}},  # por participante
 "cierre": {"fixture_id|market_id|outcome_id": cuota de bet365 justo antes del inicio}}

El fútbol (futbol_diario) sale de docs/futbol.json: los partidos que mostró la página, con sus goles de ESPN y el
cierre del 1X2 de bet365.

Cada ejecución fusiona con el archivo anterior, añade lo nuevo y descarta lo de hace más de WINDOW. Si ESPN u OddsPapi
fallan se conserva lo que había (la página sigue liquidando con eso) y se avisa.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import requests

from . import futbol_diario, nba_data
from .config import Config
from .markets import classify
from .oddspapi import OddsPapi, OddsPapiError
from .store import Store

WINDOW = pd.Timedelta(days=21)
KINDS = ("moneyline", "spread", "total")
GAME_FIELDS = ("pts", "quarters", "overtime", "max_lead", "max_lead_aprox")
# /historical-odds tarda 5,1 s por llamada: la primera ejecución completa la ventana en varias pasadas
MAX_FIXTURES_PER_RUN = 40
EMPTY_RETRY_S = 24 * 3600  # partido sin historial de bet365: no se vuelve a pedir hasta el día siguiente


def load(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return {"partidos": data.get("partidos") or {}, "cierre": data.get("cierre") or {}}


def game_markets(catalog: dict[str, dict]) -> set[str]:
    """Mercados de partido completo que la página sabe liquidar (ganador, hándicap y total)."""
    return {mid for mid, m in catalog.items() if (s := classify(m)) and s.period == "game" and s.kind in KINDS}


def closing_prices(history: dict, keep: set[str], start: pd.Timestamp) -> dict[str, float]:
    """{"market_id|outcome_id": última cuota activa publicada antes del inicio} de /historical-odds."""
    out = {}
    for mid, market in history.items():
        if mid not in keep:
            continue
        for oid, outcome in (market.get("outcomes") or {}).items():
            before = [h for h in (outcome.get("players") or {}).get("0") or []
                      if h.get("active") and pd.Timestamp(h["createdAt"]) <= start]
            if before:
                out[f"{mid}|{oid}"] = max(before, key=lambda h: pd.Timestamp(h["createdAt"]))["price"]
    return out


def _game_entry(game: dict) -> dict:
    entry = {"inicio_utc": pd.to_datetime(game["inicio_utc"], utc=True).isoformat()}
    for field in GAME_FIELDS:
        entry[field] = {str(team): value for team, value in (game.get(field) or {}).items()}
    return entry


def prune_games(partidos: dict, since: pd.Timestamp) -> dict:
    return {gid: g for gid, g in partidos.items() if pd.Timestamp(g["inicio_utc"]) >= since}


def _update_games(cfg: Config, data: dict, since: pd.Timestamp, log) -> None:
    try:
        games = nba_data.game_results(cfg, since)
    except (requests.RequestException, RuntimeError, ValueError, KeyError) as exc:
        log(f"[aviso] ESPN: sin resultados nuevos ({exc}); se conservan los anteriores")
        return
    data["partidos"].update({str(gid): _game_entry(g) for gid, g in games.items()})


def _books(cfg: Config, api: OddsPapi) -> list[str]:
    wanted = dict.fromkeys((cfg.bet_bookmaker, cfg.bet_bookmaker_fallback))
    return [s for w in wanted if (s := api.resolve_bookmaker(w))]


def _update_closing(cfg: Config, data: dict, since: pd.Timestamp, store: Store, api: OddsPapi, log,
                    football: set[str] = frozenset(), wanted: dict[str, str] | None = None) -> None:
    """Cierres NBA de los partidos terminados de la ventana. Poda los de partidos que ya no están en ella, salvo los
    de `football` (los partidos de fútbol de la ventana, que no salen en la lista de la NBA).

    `wanted` ({fixture_id: inicio}, `signals.closing_wanted`): los partidos NBA con señales que esperan su cierre. Van
    primero y no dependen de la lista de terminados de la liga (1 petición al día, en caché 24 h): esa lista no trae
    los torneos aparte (la fase final de la Copa NBA) y, pedida de madrugada, aún no tiene los partidos de esa noche.
    El historial de cada partido es gratis."""
    wanted = {str(k): v for k, v in (wanted or {}).items()}
    try:
        catalog = api.markets()
        books = _books(cfg, api)
    except (OddsPapiError, requests.RequestException) as exc:
        log(f"[aviso] OddsPapi: sin cuotas de cierre nuevas ({exc}); se conservan las anteriores")
        return
    try:
        fixtures = api.finished_fixtures(cfg.tournament_id, since)
        live = {str(f["fixtureId"]) for f in fixtures} | set(football) | set(wanted)
        data["cierre"] = {k: v for k, v in data["cierre"].items() if k.split("|", 1)[0] in live}
    except (OddsPapiError, requests.RequestException) as exc:
        log(f"[aviso] OddsPapi: sin la lista de partidos terminados ({exc}); solo los cierres de las señales")
        fixtures = []
    listed = {str(f["fixtureId"]) for f in fixtures}
    fixtures = [{"fixtureId": fid, "startTime": start} for fid, start in wanted.items() if fid not in listed] + fixtures
    done = {k.split("|", 1)[0] for k in data["cierre"]}
    todo = [f for f in fixtures if str(f["fixtureId"]) not in done
            and store.cache_get(f"cierre:vacio:{f['fixtureId']}", EMPTY_RETRY_S) is None]
    # Primero los de las señales y, dentro, lo reciente primero
    todo = sorted(todo, key=lambda f: (str(f["fixtureId"]) in wanted, f["startTime"]), reverse=True)
    todo = todo[:MAX_FIXTURES_PER_RUN]
    keep = game_markets(catalog)
    for f in todo:
        fid, start = str(f["fixtureId"]), pd.Timestamp(f["startTime"])
        prices = {}
        try:
            for slug in books:
                prices = closing_prices(api.price_history(fid, slug), keep, start)
                if prices:
                    break
        except (OddsPapiError, requests.RequestException) as exc:
            log(f"[aviso] OddsPapi: historial de {fid} no disponible ({exc}); se reintentará en la próxima ejecución")
            return
        if prices:
            data["cierre"].update({f"{fid}|{k}": v for k, v in prices.items()})
        else:
            store.cache_put(f"cierre:vacio:{fid}", True)
    names = ", ".join(f"{f.get('participant1Name') or '?'} – {f.get('participant2Name') or '?'}" for f in todo[:8])
    log(f"Cuotas de cierre: {len(todo)} partidos nuevos{f' ({names})' if names else ''}, "
        f"{len(data['cierre'])} cuotas en la ventana")


def _update_football(cfg: Config, data: dict, snap: dict, now: pd.Timestamp, store: Store, api: OddsPapi,
                     log) -> None:
    if not snap["partidos"]:
        return
    try:
        futbol_diario.update_results(data, snap, now, api, store, _books(cfg, api), log)
    except Exception as exc:  # noqa: BLE001 - el fútbol no puede dejar sin resultados a la NBA
        log(f"[aviso] fútbol: sin resultados nuevos ({exc}); se conservan los anteriores")


def update(cfg: Config, path: Path, now: pd.Timestamp | None = None, log=print,
           wanted: dict[str, str] | None = None) -> dict:
    """Actualiza y escribe `path`; devuelve el contenido escrito. `wanted`: ver `_update_closing`."""
    now = now if now is not None else pd.Timestamp.now(tz="UTC")
    since = (now - WINDOW).normalize()
    data = load(path)
    _update_games(cfg, data, since, log)
    data["partidos"] = prune_games(data["partidos"], since)
    store = Store(cfg.data_dir / "nbavalue.sqlite")
    api = OddsPapi(cfg.oddspapi_key, store, cfg.monthly_budget)
    try:
        snap = futbol_diario.load(Path(path).with_name(futbol_diario.FILE))
    except (OSError, ValueError) as exc:
        log(f"[aviso] {futbol_diario.FILE} ilegible ({exc}); sin resultados de fútbol")
        snap = {"partidos": []}
    _update_closing(cfg, data, since, store, api, log, football=futbol_diario.fixture_ids(snap, since),
                    wanted=wanted)
    _update_football(cfg, data, snap, now, store, api, log)
    out = {"generado": now.isoformat(timespec="seconds"), **data}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, separators=(",", ":"), sort_keys=True), encoding="utf-8")
    log(f"Resultados: {len(data['partidos'])} partidos de los últimos {WINDOW.days} días -> {path}")
    return out
