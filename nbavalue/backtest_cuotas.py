"""Backtest con cuotas reales: ¿qué fuente de probabilidad acierta más y qué regla de apuesta gana al cierre?

Para cada partido terminado se descarga gratis (/v4/historical-odds) el historial de bet365 (ganador, hándicaps
y totales del partido con prórroga) y el de Betfair Exchange (los dos lados del ganador). Se compara, `hours` antes
del inicio (cuando sale el informe diario):

- la precisión (log loss) de bet365 sin margen, de Betfair sin margen y de Pinnacle sin margen;
- el EV al cierre de cada regla de apuesta: EV = p_cierre · cuota − 1, con p_cierre la probabilidad sin margen del
  cierre. Es el CLV, mucho menos ruidoso que el beneficio real (Pinnacle; Sackfield 2026).

Betfair se trata como en la app: sin margen con sus dos lados, en el punto medio entre comprar y vender cada uno
(`devig_mid`, desde el 15/12/2026; antes, reparto proporcional, que se sigue midiendo al lado: `devig_report`), sin
regla si falta un lado o si su margen es de BF_MAX_MARGIN o más. bet365 y Pinnacle, con el proporcional. Los
intervalos son bootstrap por partido y, donde el informe dice qué se distingue del azar, con la corrección de Holm
sobre todas las celdas de la tabla. La regla se eligió el 10/12/2026 mirando estos
datos: solo los partidos posteriores (RULE_CHOSEN) la confirman.

Hasta el 13/12/2026 medía también un modelo propio de equipos y su mezcla con bet365: acertaba menos que bet365 en
todos los mercados y cualquier peso le quitaba ventaja a la regla, así que se quitó (ESTUDIO.md).
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from .bets import VOID, WON, grade
from .markets import classify
from .nba_data import match_team
from .oddspapi import OddsPapi
from .probability import devig, devig_mid, expected_value
from .selection import BF_MAX_MARGIN
from .value import FILLER_PRICE, GameContext, _settle_info, early_payout_prob

BOOK = "bet365.es"
# Historial de Betfair: {"1": [...], "2": [...]}, los dos lados del ganador por participant. Los ficheros de antes del
# 14/12/2026 solo traían el del participant1, como lista: `fetch` les añade el otro lado y `build_rows`, mientras
# falte, no da probabilidad de Betfair a ese partido.
EXCHANGE = "betfair-ex"
KINDS = ("moneyline", "spread", "total")
# Otras casas para comparar (historial gratuito, hasta 2 por llamada junto a bet365): Pinnacle, la de referencia
REF_BOOKS = ("pinnacle",)
# Horas antes del inicio a las que se mide la regla de Betfair en el ganador (ESTUDIO.md, «según la hora de decisión»)
HOURS = (12, 7, 4, 3, 2, 1, 0.5)
# Resultados que se miden de cada mercado (los dos lados de la línea)
OUTCOMES = {"moneyline": ("1", "2"), "spread": ("1", "2"), "total": ("Over", "Under")}
MAX_GAP = 0.12  # Betfair (o Pinnacle) y bet365 sin margen a menos de 12 puntos, como la app (selection.Rules.max_gap)
# Elección de la regla (umbral y hora) mirando estos mismos datos: commit 6bf0d78, 10/12/2026 10:02 hora de Madrid.
# Los partidos anteriores son la muestra con la que se eligió; solo los posteriores la confirman.
RULE_CHOSEN = pd.Timestamp("2026-12-10T09:02:00Z")
BOOT = 10_000      # remuestreos de partidos del bootstrap
MIN_GAMES_CI = 10  # con menos partidos, sin intervalo
ALPHA = 0.05
# Punto medio frente a proporcional (`devig_report`): a las horas a las que la app pide las cuotas desde el 14/12/2026
# (horario.CONSULTA_ANTES_H, de 2 h a media hora antes) y con su rango de cuotas (Rules.min_odds y MAX_ODDS)
DEVIG_HOURS = (2, 1, 0.5)
APP_ODDS = (1.3, 5.0)


def _ts(s: str) -> float:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def _game_markets(markets: dict[str, dict]) -> set[str]:
    return {mid for mid, m in markets.items()
            if (s := classify(m)) and s.period == "game" and s.overtime and s.kind in KINDS}


def _winner_outcomes(markets: dict[str, dict]) -> tuple[str, str]:
    """outcomeId del participant1 y del participant2 en el mercado de ganador con prórroga (el que cotiza Betfair)."""
    mid = next(mid for mid, m in markets.items()
               if (s := classify(m)) and s.kind == "moneyline" and s.period == "game" and s.overtime)
    o1, o2 = (str(o["outcomeId"]) for o in markets[mid]["outcomes"][:2])
    return o1, o2


def _slim(hist: dict, keep: set[str]) -> dict:
    """{marketId: {outcomeId: [(segundos, cuota, activa), ...]}} de los mercados de `keep`."""
    return {mid: {oid: [(_ts(e["createdAt"]), e["price"], e["active"]) for e in o["players"].get("0", [])]
                  for oid, o in m["outcomes"].items()}
            for mid, m in hist.items() if mid in keep}


def _exchange_side(exch: dict, oid: str) -> list:
    """[(segundos, cuota, activa), ...] de un resultado del historial de Betfair; vacío si no lo cotizó."""
    for m in exch.values():
        if o := (m.get("outcomes") or {}).get(oid):
            return [(_ts(e["createdAt"]), e["price"], e["active"]) for e in o.get("players", {}).get("0", [])]
    return []


def fetch(api: OddsPapi, markets: dict[str, dict], fixtures: list[dict], out: Path, log=print) -> int:
    """Descarga gratis el historial de los partidos terminados que falten en `out`: bet365 y las otras casas
    (REF_BOOKS) en una llamada y cada lado del ganador de Betfair en otra (3 llamadas, ~16 s por partido). A los ya
    descargados solo les añade lo que les falte: otras casas o el lado 2 de Betfair (los de antes del 14/12/2026)."""
    out.mkdir(parents=True, exist_ok=True)
    keep, win_oids = _game_markets(markets), _winner_outcomes(markets)
    done = 0
    for f in sorted(fixtures, key=lambda f: f["startTime"]):
        path = out / f"{f['fixtureId']}.json"
        old = json.loads(path.read_text()) if path.exists() else None
        books = old["books"] if old else {}
        ex = books.get(EXCHANGE) or {}
        ex = {"1": ex} if isinstance(ex, list) else ex
        missing = tuple(b for b in REF_BOOKS if b not in books)
        sides = [s for s in ("1", "2") if s not in ex]
        if old is not None and not missing and not sides:
            continue
        if old is None:
            hist = api.price_histories(f["fixtureId"], (BOOK, *REF_BOOKS))
            books[BOOK] = _slim(hist.get(BOOK) or {}, keep)
        else:
            f = old["fixture"]
            hist = api.price_histories(f["fixtureId"], missing) if missing else {}
        for b in REF_BOOKS:
            if b in hist:
                books[b] = _slim(hist[b], keep)
        for s in sides:
            oid = win_oids[int(s) - 1]
            ex[s] = _exchange_side(api.price_history(f["fixtureId"], EXCHANGE, oid), oid)
        books[EXCHANGE] = ex
        path.write_text(json.dumps({"fixture": f, "books": books}))
        done += 1
        added = [*missing, *(f"Betfair {s}" for s in sides)]
        log(f"  [{done}] {f['participant1Name']} - {f['participant2Name']} {f['startTime'][:10]}"
            + ("" if old is None else f" (añadido: {', '.join(added)})"))
    return done


def _price_at(hist: list, t: float) -> float | None:
    """Última cuota publicada antes de t; None si en ese momento estaba suspendida."""
    last = None
    for ts, price, active in hist:
        if ts <= t and (last is None or ts > last[0]):
            last = (ts, price if active else None)
    return last[1] if last else None


def _exchange_fair(ex: dict, t: float, method=devig_mid) -> tuple[list[float], float] | None:
    """Betfair sin margen en t ([p1, p2]; con `method`, por defecto el punto medio de cada lado, como la app) y su
    margen (suma de 1/cuota − 1); None si falta un lado o es de relleno."""
    prices = [_price_at(ex.get(s) or [], t) for s in ("1", "2")]
    if any(p is None or p <= FILLER_PRICE for p in prices):
        return None
    return method(prices), sum(1 / p for p in prices) - 1


def played_games(team_logs: pd.DataFrame) -> pd.DataFrame:
    """Una fila por partido jugado con la fecha y los puntos de local y visitante (el local lleva « vs. » en el
    MATCHUP de su game log)."""
    home = team_logs["MATCHUP"].str.contains(" vs. ", regex=False)
    cols = ["GAME_ID", "GAME_DATE", "TEAM_ID", "PTS"]
    g = team_logs[home][cols].merge(team_logs[~home][cols], on="GAME_ID", suffixes=("_h", "_a"))
    return pd.DataFrame({"game_id": g["GAME_ID"], "date": g["GAME_DATE_h"], "home_id": g["TEAM_ID_h"],
                         "away_id": g["TEAM_ID_a"], "home_pts": g["PTS_h"], "away_pts": g["PTS_a"]})


def build_rows(hist_dir: Path, team_logs: pd.DataFrame, teams: pd.DataFrame, markets: dict[str, dict],
               hours: float) -> pd.DataFrame:
    """Una fila por selección de bet365 con ambos lados cotizados en la decisión y al cierre, y su resultado."""
    games = played_games(team_logs)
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
        home_slot = 1 if g["home_id"] == team[1] else 2
        ctx = GameContext(fixture_id=f["fixtureId"], start=start, team=team, name={}, home_slot=home_slot, label="",
                          game_id=g["game_id"])
        result = {"pts": {int(g["home_id"]): int(g["home_pts"]), int(g["away_id"]): int(g["away_pts"])},
                  "quarters": None, "overtime": None, "players": {}}
        t_dec, t_close = start.timestamp() - hours * 3600, start.timestamp() - 60
        ex = books.get(EXCHANGE) or {}
        ex = {"1": ex} if isinstance(ex, list) else ex  # fichero antiguo sin el lado 2: sin Betfair
        bf_dec, bf_close = _exchange_fair(ex, t_dec), _exchange_fair(ex, t_close)
        bf_prop, bf_prop_close = _exchange_fair(ex, t_dec, devig), _exchange_fair(ex, t_close, devig)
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
            pin = (books.get("pinnacle") or {}).get(mid) or {}
            pin_dec = [_price_at(pin[o], t_dec) for o in oids] if sorted(pin) == oids else [None]
            pin_close = [_price_at(pin[o], t_close) for o in oids] if sorted(pin) == oids else [None]
            fair_pin = devig(pin_dec) if None not in pin_dec else None
            fair_pin_close = devig(pin_close) if None not in pin_close else None
            for k, oid in enumerate(oids):
                outcome = names[mid].get(oid, oid)
                if outcome not in OUTCOMES.get(spec.kind, ()):
                    continue
                state = grade(_settle_info(ctx, markets[mid], spec, outcome, 1), result)
                if state is None or state[0] == VOID:
                    continue
                row = {"fixture": f["fixtureId"], "start": start, "kind": spec.kind, "line": spec.line,
                       "outcome": outcome, "price": dec[k], "p_book": fair_dec[k], "p_close": fair_close[k],
                       "won": state[0] == WON,
                       "price_pin": pin_dec[k] if fair_pin else None, "p_pin": fair_pin[k] if fair_pin else None,
                       "p_pin_close": fair_pin_close[k] if fair_pin_close else None}
                if spec.kind == "moneyline":  # Betfair sin margen del lado del participant (outcome "1" o "2")
                    side = int(outcome) - 1
                    row["p_ex"] = bf_dec[0][side] if bf_dec else math.nan
                    row["p_ex_close"] = bf_close[0][side] if bf_close else math.nan
                    row["bf_margin"] = bf_dec[1] if bf_dec else math.nan
                    # el método de antes (proporcional), para comparar (`devig_report`)
                    row["p_ex_prop"] = bf_prop[0][side] if bf_prop else math.nan
                    row["p_ex_close_prop"] = bf_prop_close[0][side] if bf_prop_close else math.nan
                rows.append(row)
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------- métricas
def _row_loss(p, y) -> np.ndarray:
    p = np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4)
    y = np.asarray(y, float)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def log_loss(p, y) -> float:
    return float(np.mean(_row_loss(p, y)))


@dataclass(frozen=True)
class Estimate:
    """Media de unas apuestas y su IC 95 % bootstrap por partido; sin intervalo (lo/hi/p None) con menos de
    MIN_GAMES_CI partidos. `p`: p-valor bilateral bootstrap de que la media sea 0."""
    mean: float
    lo: float | None = None
    hi: float | None = None
    p: float | None = None


def estimate(x, groups) -> Estimate | None:
    """Media de `x` con IC 95 % bootstrap por partido (`groups`): se remuestrean partidos enteros, porque varias
    líneas o los dos lados de un partido ganan o pierden juntos. Percentiles de BOOT remuestreos con semilla fija
    (el informe no cambia de una ejecución a otra con los mismos datos). Como cada remuestreo es una media de las
    mismas apuestas, el intervalo no sale nunca de lo posible (p. ej., de −100 %)."""
    x = np.asarray(x, dtype=float)
    keep = ~np.isnan(x)
    x, g = x[keep], np.asarray(groups)[keep]
    if not len(x):
        return None
    m = float(x.mean())
    _, inv = np.unique(g, return_inverse=True)
    k = int(inv.max()) + 1
    if k < MIN_GAMES_CI:
        return Estimate(m)
    sums, counts = np.bincount(inv, weights=x, minlength=k), np.bincount(inv, minlength=k)
    idx = np.random.default_rng(0).integers(0, k, size=(BOOT, k))
    boot = sums[idx].sum(axis=1) / counts[idx].sum(axis=1)
    lo, hi = np.quantile(boot, [ALPHA / 2, 1 - ALPHA / 2])
    p = min(1.0, 2 * (min((boot <= 0).sum(), (boot >= 0).sum()) + 1) / (BOOT + 1))
    return Estimate(m, float(lo), float(hi), p)


def holm(pvalues: list[float], alpha: float = ALPHA) -> list[bool]:
    """Qué hipótesis se rechazan con la corrección de Holm (controla la probabilidad de algún falso positivo)."""
    order = sorted(range(len(pvalues)), key=pvalues.__getitem__)
    out = [False] * len(pvalues)
    for rank, i in enumerate(order):
        if pvalues[i] > alpha / (len(pvalues) - rank):
            break
        out[i] = True
    return out


@dataclass(frozen=True)
class _Cell:
    est: Estimate | None
    pct: bool = True  # % con un decimal; si no, 4 decimales (diferencias de log loss)

    def text(self, significant: bool) -> str:
        if self.est is None:
            return "–"
        fmt = ((lambda v: f"{v * 100:+.1f} %") if self.pct else (lambda v: f"{v:+.4f}"))
        f = lambda v: fmt(v).replace(".", ",").replace("-", "−")
        e = self.est
        ci = " (–)" if e.lo is None else f" ({f(e.lo)} a {f(e.hi)})"
        return f(e.mean) + ci + (" *" if significant else "")


def _table(rows: list[list]) -> list[str]:
    """Filas de una tabla Markdown. Las celdas con intervalo llevan * si siguen siendo distintas de cero con la
    corrección de Holm sobre todas las celdas con intervalo de la tabla."""
    cells = [c for r in rows for c in r if isinstance(c, _Cell) and c.est is not None and c.est.p is not None]
    sig = dict(zip(map(id, cells), holm([c.est.p for c in cells])))
    return ["| " + " | ".join(c.text(sig.get(id(c), False)) if isinstance(c, _Cell) else str(c) for c in r) + " |"
            for r in rows]


def _paired(h: pd.DataFrame, a: str, b: str) -> _Cell:
    """Log loss de la fuente a menos el de b en las mismas selecciones, con IC 95 % por partido: los dos lados de
    un partido son la misma información y cuentan una vez."""
    d = pd.Series(_row_loss(h[a], h["won"]) - _row_loss(h[b], h["won"]), index=h.index).groupby(h["fixture"]).mean()
    return _Cell(estimate(d.to_numpy(), d.index.to_numpy()), pct=False)


def main_lines(rows: pd.DataFrame) -> pd.DataFrame:
    """Para hándicaps y totales, la línea de cada partido más cercana al 50 % (la principal); ganador entero."""
    rows = rows.assign(_d=(rows["p_book"] - 0.5).abs())
    first = rows.sort_values("_d").groupby(["fixture", "kind"]).head(1)[["fixture", "kind", "line"]]
    return rows.merge(first, on=["fixture", "kind", "line"]).drop(columns="_d")


def accuracy(rows: pd.DataFrame) -> pd.DataFrame:
    """Log loss por mercado de bet365 sin margen en la decisión y al cierre, y de Betfair en el ganador (menor es
    mejor)."""
    out = []
    for kind, g in main_lines(rows).groupby("kind"):
        rec = {"mercado": kind, "n": len(g), "bet365": log_loss(g["p_book"], g["won"]),
               "bet365 cierre": log_loss(g["p_close"], g["won"])}
        if "p_ex" in g and g["p_ex"].notna().all():
            rec["betfair"] = log_loss(g["p_ex"], g["won"])
        out.append(rec)
    return pd.DataFrame(out).set_index("mercado")


def betfair_pool(rows: pd.DataFrame) -> pd.DataFrame:
    """Selecciones del ganador donde se puede aplicar la regla de la app: Betfair con los dos lados en la decisión y
    al cierre, margen menor que BF_MAX_MARGIN y a menos de MAX_GAP de bet365 sin margen."""
    ml = rows[rows["kind"] == "moneyline"] if "kind" in rows else rows
    if "p_ex" not in ml:
        return ml.iloc[0:0]
    return ml[ml["p_ex"].notna() & ml["p_ex_close"].notna() & (ml["bf_margin"] < BF_MAX_MARGIN)
              & ((ml["p_ex"] - ml["p_book"]).abs() < MAX_GAP)]


def strategies(rows: pd.DataFrame, min_evs=(0.0, 0.03)) -> pd.DataFrame:
    """EV al cierre (CLV) de apostar en bet365 cuando Betfair sin margen (solo en el ganador) da EV ≥ umbral. Base =
    apostar todo. bet365 sin margen no sirve de referencia de sí misma: con su propia cuota el EV siempre es
    negativo."""
    out = []
    for kind, g in rows.groupby("kind"):
        out.append({"mercado": kind, "referencia": "—", "EV mín": math.nan, "n": len(g),
                    "EV al cierre": float((g["p_close"] * g["price"] - 1).mean()), "ROI": _roi(g)})
        if kind != "moneyline":
            continue
        h = betfair_pool(g)
        ev = expected_value(h["p_ex"], 0.0, h["price"])
        for thr in min_evs:
            pick = ev > thr if thr == 0 else ev >= thr
            b = h[pick]
            if len(b):
                out.append({"mercado": kind, "referencia": "betfair", "EV mín": thr, "n": len(b),
                            "EV al cierre": float((h["p_ex_close"][pick] * b["price"] - 1).mean()), "ROI": _roi(b)})
    return pd.DataFrame(out)


def _roi(b: pd.DataFrame) -> float:
    return float(np.where(b["won"], b["price"] - 1, -1).mean())


# ----------------------------------------------------------------------- otras casas
def _rule_row(name: list, b: pd.DataFrame, closes: tuple[str, ...]) -> list:
    if b.empty:
        return [*name, 0, 0, "", "", *(_Cell(None) for _ in closes), _Cell(None)]
    g = b["fixture"].to_numpy()
    odds = f"{b['price'].mean():.2f}".replace(".", ",")
    return [*name, len(b), b["fixture"].nunique(), odds, f"{b['won'].mean() * 100:.0f} %",
            *(_Cell(estimate(b[c] * b["price"] - 1, g)) for c in closes),
            _Cell(estimate(np.where(b["won"], b["price"] - 1, -1), g))]


def _agree_label(ev: pd.Series, thr: float) -> pd.Series:
    pct = f"{thr * 100:.0f} %"
    return pd.Series(np.select([ev.isna(), ev >= thr, ev >= 0],
                               ["sin precio de Pinnacle", f"Pinnacle también ve {pct} o más", f"Pinnacle ve 0–{pct}"],
                               "Pinnacle no ve ventaja"), index=ev.index)


_CI_NOTE = (f"IC 95 % bootstrap por partido entre paréntesis; «(–)»: menos de {MIN_GAMES_CI} partidos, sin intervalo. "
            "«*»: distinto de cero también con la corrección de Holm sobre todas las celdas con intervalo de la tabla; "
            "sin «*», no se distingue del azar aunque el intervalo no cruce el cero.")


def others_report(rows: pd.DataFrame, hours: float, min_ev: float = 0.03) -> str:
    """Markdown: ¿acierta más Pinnacle que bet365 y Betfair?, y la regla de Betfair (ganador) partida por lo que dice
    Pinnacle en el mismo momento; también la regla con Pinnacle de referencia en todos los mercados."""
    games = rows["fixture"].nunique()
    with_pin = rows.loc[rows["p_pin"].notna(), "fixture"].nunique() if "p_pin" in rows else 0
    L = ["## NBA: qué dicen las otras casas (historial gratuito de OddsPapi)", "",
         (f"{games} partidos terminados; {with_pin} con cuotas de Pinnacle. Decisión {hours:g} h antes del inicio; "
          "cierre = última cuota antes del inicio. Probabilidades sin margen: bet365 y Pinnacle, método "
          "proporcional; Betfair, el punto medio entre comprar y vender cada lado (con sus dos lados). Todo es "
          "exploratorio: se mira la misma muestra con la que se eligió la regla."), "",
         _CI_NOTE, ""]
    if not with_pin:
        return "\n".join(L + ["Sin cuotas de Pinnacle en el historial descargado."]) + "\n"
    L += ["### ¿Qué casa acierta más? (línea principal, log loss: menos es mejor)", "",
          ("Mismas selecciones para todas las fuentes de cada fila. Diferencia con bet365: negativa = acierta más que "
           "bet365."), "",
          ("| Mercado | Momento | Selecciones | bet365 | Pinnacle | Betfair | Pinnacle − bet365 "
           "| Betfair − bet365 |"), "|---|---|---|---|---|---|---|---|"]
    table = []
    for kind, g in main_lines(rows).groupby("kind"):
        for label, cols in (("decisión", ("p_book", "p_pin", "p_ex")), ("cierre", ("p_close", "p_pin_close",
                                                                                      "p_ex_close"))):
            use = [c for c in cols if c in g and (kind == "moneyline" or not c.startswith("p_ex"))]
            h = g.dropna(subset=use)
            if len(h) < 20:
                continue
            cells = [f"{log_loss(h[c], h['won']):.4f}".replace(".", ",") if c in use else "–" for c in cols]
            cells += [_paired(h, c, cols[0]) if c in use else "–" for c in cols[1:]]
            table.append([kind, label, len(h), *cells])
    L += _table(table)
    b = betfair_pool(rows)
    if not b.empty:
        b = b[b["p_ex"] * b["price"] - 1 >= min_ev]
        closes = ("p_ex_close", "p_pin_close", "p_close")
        head = ("| Apuestas | Partidos | Cuota media | Acierto | CLV cierre Betfair | CLV cierre Pinnacle "
                "| CLV cierre bet365 | Rentabilidad |")
        L += ["", f"### Regla de Betfair en el ganador (bet365 paga {min_ev * 100:.0f} % o más): ¿qué dice Pinnacle?",
              "", ("«Pinnacle también ve…»: la ventaja de la misma cuota de bet365 con Pinnacle sin margen en el mismo "
                   f"momento. Betfair con un margen menor del {BF_MAX_MARGIN * 100:.0f} %, como en la app."), "",
              "| Grupo " + head, "|---|---|---|---|---|---|---|---|---|"]
        table = [_rule_row(["Todas"], b, closes)]
        for k, part in b.groupby(_agree_label(b["p_pin"] * b["price"] - 1, min_ev)):
            table.append(_rule_row([str(k)], part, closes))
        L += _table(table)
    pin = rows[rows["p_pin"].notna() & rows["p_pin_close"].notna() & ((rows["p_pin"] - rows["p_book"]).abs() < MAX_GAP)]
    closes = ("p_pin_close", "p_close")
    L += ["", f"### Pinnacle de referencia (bet365 paga {min_ev * 100:.0f} % o más que Pinnacle sin margen)", "",
          "Todas las líneas, no solo la principal: un partido puede dar varias apuestas, y el IC es por partido.", "",
          ("| Mercado | Apuestas | Partidos | Cuota media | Acierto | CLV cierre Pinnacle | CLV cierre bet365 "
           "| Rentabilidad |"),
          "|---|---|---|---|---|---|---|---|"]
    table = [_rule_row(["Todo bet365, sin elegir"], pin, closes)]
    for kind, g in pin.groupby("kind"):
        table.append(_rule_row([kind], g[g["p_pin"] * g["price"] - 1 >= min_ev], closes))
    L += _table(table)
    return "\n".join(L) + "\n"


def _offer_row(name: list, b: pd.DataFrame, closes: tuple[str, ...]) -> list:
    """Como `_rule_row`, con la oferta +20 en el CLV (columna `extra`, la de `value.early_payout_prob`) y sin
    rentabilidad: el historial de cuotas no dice si el equipo llegó a ir 20 puntos arriba."""
    if b.empty:
        return [*name, 0, 0, "", "", *(_Cell(None) for _ in closes)]
    g = b["fixture"].to_numpy()
    clv = [_Cell(estimate((b[c] + b["extra"]) * b["price"] - 1, g)) for c in closes]
    return [*name, len(b), b["fixture"].nunique(), f"{b['price'].mean():.2f}".replace(".", ","),
            f"{b['won'].mean() * 100:.0f} %", *clv]


def devig_report(by_hour: dict[float, pd.DataFrame], min_ev: float = 0.03) -> str:
    """Markdown: Betfair sin margen con el punto medio de cada lado (`devig_mid`, la app desde el 15/12/2026) frente al
    reparto proporcional (`devig`, antes), en el ganador y a las horas de DEVIG_HOURS: la precisión (log loss, mismas
    selecciones) y la regla de la app (ventaja ≥ `min_ev` con la oferta +20, cuota de APP_ODDS) con cada método, con
    el CLV frente al cierre de Betfair (con el mismo método), de Pinnacle y de bet365 (estos dos no dependen de él)."""
    L = ["", "### Betfair sin margen: punto medio o reparto proporcional", "",
         ("En una bolsa de dos resultados, vender un lado es comprar el otro: el precio justo de cada lado es el punto "
          "medio entre comprar y vender, (1/b1 + 1 − 1/b2) / 2. El reparto proporcional del margen, el de las casas "
          "de apuestas, que la app usó hasta el 15/12/2026, deja al no favorito algo por encima. Mismas selecciones "
          "que la tabla de la hora de decisión (Betfair con sus dos lados y margen menor del "
          f"{BF_MAX_MARGIN * 100:.0f} %)."), "", _CI_NOTE, "",
         "#### Precisión en el ganador (log loss: menos es mejor)", "",
         "| Momento | Selecciones | Punto medio | Proporcional | Punto medio − proporcional |", "|---|---|---|---|---|"]
    prec, rule = [], []
    hours = [h for h in DEVIG_HOURS if h in by_hour]
    for h in hours:
        ml = betfair_pool(by_hour[h])
        if "p_ex_prop" not in ml:
            continue
        ml = ml[ml["p_ex_prop"].notna() & ml["p_ex_close_prop"].notna()]
        label = f"{h:g}".replace(".", ",") + " h antes"
        moments = [(label, "p_ex", "p_ex_prop")] + ([("cierre", "p_ex_close", "p_ex_close_prop")] if h == hours[-1]
                                                     else [])
        for name, a, b in moments:
            if len(ml) >= 20:
                prec.append([name, len(ml), f"{log_loss(ml[a], ml['won']):.4f}".replace(".", ","),
                             f"{log_loss(ml[b], ml['won']):.4f}".replace(".", ","), _paired(ml, a, b)])
        ml = ml[ml["price"].between(*APP_ODDS)]
        ml = ml.assign(extra=ml["price"].map(early_payout_prob))
        for method, p, close in (("punto medio", "p_ex", "p_ex_close"), ("proporcional", "p_ex_prop",
                                                                          "p_ex_close_prop")):
            pick = (ml[p] + ml["extra"]) * ml["price"] - 1 >= min_ev
            rule.append(_offer_row([label, method], ml[pick], (close, "p_pin_close", "p_close")))
    L += _table(prec)
    L += ["", (f"#### La regla de la app con cada método: ventaja ≥ {min_ev * 100:.0f} % con la oferta +20, cuota de "
               f"{APP_ODDS[0]:.2f} a {APP_ODDS[1]:g}").replace(".", ","), "",
          ("El CLV lleva la oferta, como el registro de señales: con su probabilidad de `value.early_payout_prob`, a "
           "cuota 4 suma unos 6,5 puntos a las dos columnas. «Acierto»: gana el equipo, sin contar la oferta."), "",
          ("| Horas antes | Método | Apuestas | Partidos | Cuota media | Acierto | CLV cierre Betfair (mismo método) "
           "| CLV cierre Pinnacle | CLV cierre bet365 |"), "|---|---|---|---|---|---|---|---|---|"]
    L += _table(rule)
    return "\n".join(L) + "\n"


def band_report(by_hour: dict[float, pd.DataFrame], min_ev: float = 0.03, low: float = 0.01) -> str:
    """Markdown: el Ganador con la oferta +20 por tramos de ventaja (Betfair con el punto medio, cuota de APP_ODDS) a
    las horas de DEVIG_HOURS: de 0 a `low`, de `low` a `min_ev` (las apuestas de prueba del Ganador) y desde `min_ev`
    (las recomendadas), con el CLV frente al cierre de Betfair, Pinnacle y bet365, que lleva la oferta."""
    lo, hi = f"{low * 100:.0f}", f"{min_ev * 100:.0f}"
    L = ["", "### Ganador con la oferta +20 por tramos de ventaja", "",
         ("Betfair sin margen con el punto medio, cuota de 1,30 a 5 y las mismas selecciones que la tabla de la hora "
          f"de decisión. De {lo} a {hi} % son las apuestas de prueba del Ganador; desde {hi} %, las recomendadas. El "
          "CLV lleva la oferta, como en la tabla anterior."), "", _CI_NOTE, "",
         ("| Horas antes | Ventaja | Apuestas | Partidos | Cuota media | Acierto | CLV cierre Betfair "
          "| CLV cierre Pinnacle | CLV cierre bet365 |"), "|---|---|---|---|---|---|---|---|---|"]
    rows = []
    for h in [h for h in DEVIG_HOURS if h in by_hour]:
        ml = betfair_pool(by_hour[h])
        if ml.empty or "p_ex" not in ml:
            continue
        ml = ml[ml["price"].between(*APP_ODDS)]
        ml = ml.assign(extra=ml["price"].map(early_payout_prob))
        ev = (ml["p_ex"] + ml["extra"]) * ml["price"] - 1
        label = f"{h:g}".replace(".", ",") + " h antes"
        for name, a, b in ((f"0 a {lo} %", 0.0, low), (f"{lo} a {hi} %", low, min_ev), (f"≥ {hi} %", min_ev, math.inf)):
            rows.append(_offer_row([label, name], ml[(ev >= a) & (ev < b)], ("p_ex_close", "p_pin_close", "p_close")))
    L += _table(rows)
    return "\n".join(L) + "\n"


def hours_report(by_hour: dict[float, pd.DataFrame], min_ev: float = 0.03, since: pd.Timestamp = RULE_CHOSEN) -> str:
    """Markdown: la regla de Betfair en el ganador según las horas antes del inicio a las que se decide (`by_hour`:
    las filas de `build_rows` de cada hora). Dos umbrales: la regla original (Betfair sin margen × cuota de bet365 > 1)
    y la del plan (≥ `min_ev`), sin la oferta +20. CLV frente al cierre de Betfair, Pinnacle y bet365. Dos tablas: toda
    la muestra (exploratoria: la regla se eligió mirándola) y solo los partidos desde `since` (confirmación). Al final,
    los ids de los partidos usados, para poder rehacer las cifras."""
    closes = ("p_ex_close", "p_pin_close", "p_close")
    L = ["", "### Regla de Betfair en el ganador según la hora de decisión", "",
         ("Se apuesta en bet365 si Betfair sin margen × su cuota − 1 pasa del umbral, con Betfair y bet365 sin margen a "
          f"menos de 12 puntos y Betfair con un margen menor del {BF_MAX_MARGIN * 100:.0f} %; sin la oferta +20. "
          "«Medidos»: partidos de esa hora con los dos lados de Betfair en la decisión y al cierre."), "", _CI_NOTE]
    late = lambda r: r[pd.to_datetime(r["start"], utc=True) >= since] if "start" in r else r.iloc[0:0]
    for title, note, part in (
            ("Toda la muestra (exploratoria)",
             (f"La regla (umbral y hora) se eligió el {since:%d/%m/%Y} entre las celdas de esta tabla mirando estos "
              "mismos partidos: sus intervalos describen la muestra, no prueban la regla."), lambda r: r),
            (f"Confirmación: partidos desde el {since:%d/%m/%Y %H:%M} UTC",
             "Solo estos partidos, posteriores a la elección de la regla, sirven para confirmarla.", late)):
        L += ["", f"#### {title}", "", note, "",
              ("| Horas antes | Ventaja | Medidos | Apuestas | Partidos | Cuota media | Acierto | CLV cierre Betfair "
               "| CLV cierre Pinnacle | CLV cierre bet365 | Rentabilidad |"),
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        table = []
        for hours, rows in by_hour.items():
            ml = betfair_pool(part(rows))
            ev = ml["p_ex"] * ml["price"] - 1 if "p_ex" in ml else pd.Series(dtype=float)
            h = f"{hours:g}".replace(".", ",")
            for label, pick in (("> 0 %", ev > 0), (f"≥ {min_ev * 100:.0f} %", ev >= min_ev)):
                table.append(_rule_row([h, label, ml["fixture"].nunique() if len(ml) else 0],
                                       ml[pick] if len(ev) else ml.iloc[0:0], closes))
        L += _table(table)
    used = sorted({str(f) for r in by_hour.values() if "fixture" in r for f in r["fixture"]})
    L += ["", f"<details><summary>Partidos usados ({len(used)}, ids de OddsPapi)</summary>", "", ", ".join(used), "",
          "</details>"]
    return "\n".join(L) + "\n"
