"""Backtest con cuotas reales: ¿qué fuente de probabilidad acierta más y qué regla de apuesta gana al cierre?

Para cada partido terminado se descarga gratis (/v4/historical-odds) el historial de bet365 (ganador, hándicaps
y totales del partido con prórroga) y el de Betfair Exchange (ganador). Se compara, `hours` antes del inicio
(cuando sale el informe diario):

- la precisión (log loss) de bet365 sin margen, Betfair, el modelo y sus mezclas;
- el EV al cierre de cada regla de apuesta: EV = p_cierre · cuota − 1, con p_cierre la probabilidad sin margen del
  cierre. Es el CLV, mucho menos ruidoso que el beneficio real (Pinnacle; Sackfield 2026).

Limitación: el modelo se ajusta sin las lesiones del día (no hay histórico de partes), así que el modelo real
está algo mejor informado que el de este backtest.
"""

from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from .bets import VOID, WON, grade
from .markets import classify
from .nba_data import match_team
from .oddspapi import OddsPapi
from .probability import devig, expected_value
from .team_model import TeamModel, prepare_games
from .value import GameContext, _settle_info, team_market_probs

BOOK = "bet365.es"
EXCHANGE = "betfair-ex"
KINDS = ("moneyline", "spread", "total")


def _ts(s: str) -> float:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def _game_markets(markets: dict[str, dict]) -> set[str]:
    return {mid for mid, m in markets.items()
            if (s := classify(m)) and s.period == "game" and s.overtime and s.kind in KINDS}


def _winner_outcome(markets: dict[str, dict]) -> str:
    """outcomeId del participant1 en el mercado de ganador con prórroga (el que cotiza Betfair)."""
    mid = next(mid for mid, m in markets.items()
               if (s := classify(m)) and s.kind == "moneyline" and s.period == "game" and s.overtime)
    return str(markets[mid]["outcomes"][0]["outcomeId"])


def fetch(api: OddsPapi, markets: dict[str, dict], tournament_id: int, since: pd.Timestamp, out: Path,
          log=print) -> int:
    """Descarga los partidos terminados que falten en `out` (1 petición + historial gratis, ~11 s por partido)."""
    out.mkdir(parents=True, exist_ok=True)
    keep, win_oid = _game_markets(markets), _winner_outcome(markets)
    fixtures = sorted(api.finished_fixtures(tournament_id, since), key=lambda f: f["startTime"])
    todo = [f for f in fixtures if not (out / f"{f['fixtureId']}.json").exists()]
    for i, f in enumerate(todo, 1):
        book = api.price_history(f["fixtureId"], BOOK)
        exch = api.price_history(f["fixtureId"], EXCHANGE, win_oid)
        slim = {BOOK: {mid: {oid: [(_ts(e["createdAt"]), e["price"], e["active"]) for e in o["players"].get("0", [])]
                             for oid, o in m["outcomes"].items()}
                       for mid, m in book.items() if mid in keep},
                EXCHANGE: [(_ts(e["createdAt"]), e["price"], e["active"])
                           for e in (((exch.get(next(iter(exch), "")) or {}).get("outcomes") or {}).get(win_oid) or {})
                           .get("players", {}).get("0", [])]}
        (out / f"{f['fixtureId']}.json").write_text(json.dumps({"fixture": f, "books": slim}))
        log(f"  [{i}/{len(todo)}] {f['participant1Name']} - {f['participant2Name']} {f['startTime'][:10]}")
    return len(todo)


def _price_at(hist: list, t: float) -> float | None:
    """Última cuota publicada antes de t; None si en ese momento estaba suspendida."""
    last = None
    for ts, price, active in hist:
        if ts <= t and (last is None or ts > last[0]):
            last = (ts, price if active else None)
    return last[1] if last else None


def build_rows(hist_dir: Path, team_logs: pd.DataFrame, teams: pd.DataFrame, markets: dict[str, dict],
               hours: float) -> pd.DataFrame:
    """Una fila por selección de bet365 con ambos lados cotizados en la decisión y al cierre."""
    games = prepare_games(team_logs)
    models: dict[pd.Timestamp, TeamModel] = {}
    names = {mid: {str(o["outcomeId"]): o["outcomeName"] for o in m["outcomes"]} for mid, m in markets.items()}
    rows = []
    for path in sorted(hist_dir.glob("*.json")):
        d = json.loads(path.read_text())
        f, books = d["fixture"], d["books"]
        start = pd.Timestamp(f["startTime"])
        team = {s: match_team(f[f"participant{s}Name"], teams) for s in (1, 2)}
        cand = games[games["home_id"].isin(team.values()) & games["away_id"].isin(team.values())
                     & ((games["date"] - start.tz_localize(None)).abs() < pd.Timedelta(days=1.5))]
        if None in team.values() or cand.empty:
            continue
        g = cand.iloc[0]
        if g["date"] not in models:
            try:
                models[g["date"]] = TeamModel(team_logs, g["date"])
            except ValueError:  # principio de temporada: muy pocos partidos
                continue
        pred = models[g["date"]].predict(g["home_id"], g["away_id"], g["date"])
        home_slot = 1 if g["home_id"] == team[1] else 2
        ctx = GameContext(fixture_id=f["fixtureId"], start=start, team=team, name={}, home_slot=home_slot, pred=pred,
                          label="", base_pred=pred, game_id=g["game_id"], date_et=g["date"], injuries={},
                          injury_adj={})
        result = {"pts": {int(g["home_id"]): int(g["home_pts"]), int(g["away_id"]): int(g["away_pts"])},
                  "quarters": None, "overtime": None, "players": {}}
        t_dec, t_close = start.timestamp() - hours * 3600, start.timestamp() - 60
        exch = books.get(EXCHANGE) or []
        bf_dec, bf_close = _price_at(exch, t_dec), _price_at(exch, t_close)
        for mid, outs in (books.get(BOOK) or {}).items():
            spec = classify(markets[mid])
            oids = sorted(outs)
            if len(oids) != 2:
                continue
            dec = [_price_at(outs[o], t_dec) for o in oids]
            close = [_price_at(outs[o], t_close) for o in oids]
            if None in dec or None in close:
                continue
            fair_dec, fair_close = devig(dec), devig(close)
            for k, oid in enumerate(oids):
                outcome = names[mid].get(oid, oid)
                model = team_market_probs(spec, outcome, ctx, 1)
                state = grade(_settle_info(ctx, markets[mid], spec, outcome, None, 1), result)
                if model is None or state is None or state[0] == VOID or model[1] >= 1:
                    continue
                row = {"fixture": f["fixtureId"], "kind": spec.kind, "line": spec.line, "outcome": outcome,
                       "price": dec[k], "p_book": fair_dec[k], "p_close": fair_close[k],
                       "p_model": model[0] / (1 - model[1]), "won": state[0] == WON}
                if spec.kind == "moneyline":  # Betfair: 1/cuota a favor del participant1 (sin libro de órdenes)
                    sign = 1 if outcome == "1" else -1
                    for col, price in (("p_ex", bf_dec), ("p_ex_close", bf_close)):
                        row[col] = None if not price or price <= 1.02 else (sign < 0) + sign / price
                rows.append(row)
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------- métricas
def log_loss(p, y) -> float:
    p = np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4)
    y = np.asarray(y, float)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def main_lines(rows: pd.DataFrame) -> pd.DataFrame:
    """Para hándicaps y totales, la línea de cada partido más cercana al 50 % (la principal); ganador entero."""
    rows = rows.assign(_d=(rows["p_book"] - 0.5).abs())
    first = rows.sort_values("_d").groupby(["fixture", "kind"]).head(1)[["fixture", "kind", "line"]]
    return rows.merge(first, on=["fixture", "kind", "line"]).drop(columns="_d")


def accuracy(rows: pd.DataFrame, weights=(0.0, 0.1, 0.2, 0.35, 0.5, 1.0)) -> pd.DataFrame:
    """Log loss por mercado de cada fuente y de la mezcla w·modelo + (1−w)·bet365 (menor es mejor)."""
    out = []
    for kind, g in main_lines(rows).groupby("kind"):
        rec = {"mercado": kind, "n": len(g), "bet365": log_loss(g["p_book"], g["won"]),
               "bet365 cierre": log_loss(g["p_close"], g["won"])}
        if "p_ex" in g and g["p_ex"].notna().all():
            rec["betfair"] = log_loss(g["p_ex"], g["won"])
        for w in weights:
            rec[f"w={w:g}"] = log_loss(w * g["p_model"] + (1 - w) * g["p_book"], g["won"])
        out.append(rec)
    return pd.DataFrame(out).set_index("mercado")


def strategies(rows: pd.DataFrame, weights=(0.0, 0.1, 0.2, 0.35, 1.0), min_evs=(0.0, 0.03)) -> pd.DataFrame:
    """EV al cierre (CLV) de apostar en bet365 cuando la mezcla da EV ≥ umbral. Base = apostar todo."""
    out = []
    for kind, g in rows.groupby("kind"):
        refs = [("bet365", g)]
        if kind == "moneyline" and "p_ex" in g:
            refs.append(("betfair", g[g["p_ex"].notna() & g["p_ex_close"].notna()
                                      & ((g["p_ex"] - g["p_book"]).abs() < 0.12)]))
        out.append({"mercado": kind, "referencia": "—", "w": math.nan, "EV mín": math.nan, "n": len(g),
                    "EV al cierre": float((g["p_close"] * g["price"] - 1).mean()), "ROI": _roi(g)})
        for ref, h in refs:
            p_ref, p_close = (h["p_ex"], h["p_ex_close"]) if ref == "betfair" else (h["p_book"], h["p_close"])
            for w in weights:
                ev = expected_value(w * h["p_model"] + (1 - w) * p_ref, 0.0, h["price"])
                for thr in min_evs:
                    pick = ev > thr if thr == 0 else ev >= thr
                    b = h[pick]
                    if len(b):
                        out.append({"mercado": kind, "referencia": ref, "w": w, "EV mín": thr, "n": len(b),
                                    "EV al cierre": float((p_close[pick] * b["price"] - 1).mean()), "ROI": _roi(b)})
    return pd.DataFrame(out)


def _roi(b: pd.DataFrame) -> float:
    return float(np.where(b["won"], b["price"] - 1, -1).mean())
