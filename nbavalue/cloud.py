"""docs/resultados.json: resultados y cuotas de cierre de los últimos días para que la página liquide en el navegador.

{"generado": ISO UTC,
 "partidos": {game_id ESPN: {"inicio_utc", "pts", "quarters", "overtime", "max_lead"}},  # por team_id ESPN
 "cierre": {"fixture_id|market_id|outcome_id": cuota de bet365 justo antes del inicio}}

Cada ejecución fusiona con el archivo anterior, añade lo nuevo y descarta lo de hace más de WINDOW. Si ESPN u OddsPapi
fallan se conserva lo que había (la página sigue liquidando con eso) y se avisa.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import requests

from . import nba_data
from .config import Config
from .markets import classify
from .oddspapi import OddsPapi, OddsPapiError
from .store import Store

WINDOW = pd.Timedelta(days=21)
KINDS = ("moneyline", "spread", "total")
GAME_FIELDS = ("pts", "quarters", "overtime", "max_lead")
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


def _update_closing(cfg: Config, data: dict, since: pd.Timestamp, store: Store, api: OddsPapi, log) -> None:
    try:
        catalog = api.markets()
        fixtures = api.finished_fixtures(cfg.tournament_id, since)
        books = [s for w in dict.fromkeys((cfg.bet_bookmaker, cfg.bet_bookmaker_fallback))
                 if (s := api.resolve_bookmaker(w))]
    except (OddsPapiError, requests.RequestException) as exc:
        log(f"[aviso] OddsPapi: sin cuotas de cierre nuevas ({exc}); se conservan las anteriores")
        return
    live = {str(f["fixtureId"]) for f in fixtures}
    data["cierre"] = {k: v for k, v in data["cierre"].items() if k.split("|", 1)[0] in live}
    done = {k.split("|", 1)[0] for k in data["cierre"]}
    todo = [f for f in fixtures if str(f["fixtureId"]) not in done
            and store.cache_get(f"cierre:vacio:{f['fixtureId']}", EMPTY_RETRY_S) is None]
    todo = sorted(todo, key=lambda f: f["startTime"], reverse=True)[:MAX_FIXTURES_PER_RUN]  # lo reciente primero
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
    log(f"Cuotas de cierre: {len(todo)} partidos nuevos, {len(data['cierre'])} cuotas en la ventana")


def update(cfg: Config, path: Path, now: pd.Timestamp | None = None, log=print) -> dict:
    """Actualiza y escribe `path`; devuelve el contenido escrito."""
    now = now if now is not None else pd.Timestamp.now(tz="UTC")
    since = (now - WINDOW).normalize()
    data = load(path)
    _update_games(cfg, data, since, log)
    data["partidos"] = prune_games(data["partidos"], since)
    store = Store(cfg.data_dir / "nbavalue.sqlite")
    _update_closing(cfg, data, since, store, OddsPapi(cfg.oddspapi_key, store, cfg.monthly_budget), log)
    out = {"generado": now.isoformat(timespec="seconds"), **data}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, separators=(",", ":"), sort_keys=True), encoding="utf-8")
    log(f"Resultados: {len(data['partidos'])} partidos de los últimos {WINDOW.days} días -> {path}")
    return out
