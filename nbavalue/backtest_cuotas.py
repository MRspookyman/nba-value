"""Backtest con cuotas reales: ¿qué fuente de probabilidad acierta más y qué regla de apuesta gana al cierre?

Para cada partido terminado se descarga gratis (/v4/historical-odds) el historial de bet365 (ganador, hándicaps
y totales del partido con prórroga) y el de Betfair Exchange (ganador). Se compara, `hours` antes del inicio
(cuando sale el informe diario):

- la precisión (log loss) de bet365 sin margen, de Betfair y de Pinnacle;
- el EV al cierre de cada regla de apuesta: EV = p_cierre · cuota − 1, con p_cierre la probabilidad sin margen del
  cierre. Es el CLV, mucho menos ruidoso que el beneficio real (Pinnacle; Sackfield 2026).

Hasta el 13/12/2026 medía también un modelo propio de equipos y su mezcla con bet365: acertaba menos que bet365 en
todos los mercados y cualquier peso le quitaba ventaja a la regla, así que se quitó (ESTUDIO.md).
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
from .value import GameContext, _settle_info

BOOK = "bet365.es"
EXCHANGE = "betfair-ex"
KINDS = ("moneyline", "spread", "total")
# Otras casas para comparar (historial gratuito, hasta 2 por llamada junto a bet365): Pinnacle, la de referencia
REF_BOOKS = ("pinnacle",)
# Horas antes del inicio a las que se mide la regla de Betfair en el ganador (ESTUDIO.md, «según la hora de decisión»)
HOURS = (12, 7, 4, 2, 1, 0.5)
# Resultados que se miden de cada mercado (los dos lados de la línea)
OUTCOMES = {"moneyline": ("1", "2"), "spread": ("1", "2"), "total": ("Over", "Under")}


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


def _slim(hist: dict, keep: set[str]) -> dict:
    """{marketId: {outcomeId: [(segundos, cuota, activa), ...]}} de los mercados de `keep`."""
    return {mid: {oid: [(_ts(e["createdAt"]), e["price"], e["active"]) for e in o["players"].get("0", [])]
                  for oid, o in m["outcomes"].items()}
            for mid, m in hist.items() if mid in keep}


def fetch(api: OddsPapi, markets: dict[str, dict], fixtures: list[dict], out: Path, log=print) -> int:
    """Descarga gratis el historial de los partidos terminados que falten en `out`: bet365 y las otras casas
    (REF_BOOKS) en una llamada y el ganador de Betfair en otra (~11 s por partido). A los ya descargados sin alguna
    de las otras casas solo les añade esas."""
    out.mkdir(parents=True, exist_ok=True)
    keep, win_oid = _game_markets(markets), _winner_outcome(markets)
    done = 0
    for f in sorted(fixtures, key=lambda f: f["startTime"]):
        path = out / f"{f['fixtureId']}.json"
        old = json.loads(path.read_text()) if path.exists() else None
        missing = tuple(b for b in REF_BOOKS if old is None or b not in old["books"])
        if old is not None and not missing:
            continue
        if old is None:
            hist = api.price_histories(f["fixtureId"], (BOOK, *REF_BOOKS))
            exch = api.price_history(f["fixtureId"], EXCHANGE, win_oid)
            books = {BOOK: _slim(hist.get(BOOK) or {}, keep),
                     EXCHANGE: [(_ts(e["createdAt"]), e["price"], e["active"])
                                for e in (((exch.get(next(iter(exch), "")) or {}).get("outcomes") or {})
                                          .get(win_oid) or {}).get("players", {}).get("0", [])]}
        else:
            hist, books, f = api.price_histories(f["fixtureId"], missing), old["books"], old["fixture"]
        for b in REF_BOOKS:
            if b in hist:
                books[b] = _slim(hist[b], keep)
        path.write_text(json.dumps({"fixture": f, "books": books}))
        done += 1
        log(f"  [{done}] {f['participant1Name']} - {f['participant2Name']} {f['startTime'][:10]}"
            + ("" if old is None else f" (añadido: {', '.join(missing)})"))
    return done


def _price_at(hist: list, t: float) -> float | None:
    """Última cuota publicada antes de t; None si en ese momento estaba suspendida."""
    last = None
    for ts, price, active in hist:
        if ts <= t and (last is None or ts > last[0]):
            last = (ts, price if active else None)
    return last[1] if last else None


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
                          game_id=g["game_id"], date_et=g["date"])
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
                row = {"fixture": f["fixtureId"], "kind": spec.kind, "line": spec.line, "outcome": outcome,
                       "price": dec[k], "p_book": fair_dec[k], "p_close": fair_close[k], "won": state[0] == WON,
                       "price_pin": pin_dec[k] if fair_pin else None, "p_pin": fair_pin[k] if fair_pin else None,
                       "p_pin_close": fair_pin_close[k] if fair_pin_close else None}
                if spec.kind == "moneyline":  # Betfair: 1/cuota a favor del participant1 (sin libro de órdenes)
                    sign = 1 if outcome == "1" else -1
                    for col, price in (("p_ex", bf_dec), ("p_ex_close", bf_close)):
                        row[col] = None if not price or price <= 1.02 else (sign < 0) + sign / price
                rows.append(row)
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------- métricas
def _row_loss(p, y) -> np.ndarray:
    p = np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4)
    y = np.asarray(y, float)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def log_loss(p, y) -> float:
    return float(np.mean(_row_loss(p, y)))


def _paired(h: pd.DataFrame, a: str, b: str) -> str:
    """Log loss de la fuente a menos el de b en las mismas selecciones, con IC 95 % por partido: los dos lados de
    un partido son la misma información y cuentan una vez."""
    d = pd.Series(_row_loss(h[a], h["won"]) - _row_loss(h[b], h["won"]), index=h.index).groupby(h["fixture"]).mean()
    if len(d) < 2:
        return "–"
    m, half = d.mean(), 1.96 * d.std(ddof=1) / math.sqrt(len(d))
    fmt = lambda v: f"{v:+.4f}".replace(".", ",").replace("-", "−")
    return f"{fmt(m)} ({fmt(m - half)} a {fmt(m + half)})"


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


def strategies(rows: pd.DataFrame, min_evs=(0.0, 0.03)) -> pd.DataFrame:
    """EV al cierre (CLV) de apostar en bet365 cuando la referencia (bet365 sin margen o, en el ganador, Betfair) da
    EV ≥ umbral. Base = apostar todo."""
    out = []
    for kind, g in rows.groupby("kind"):
        refs = [("bet365", g)]
        if kind == "moneyline" and "p_ex" in g:
            refs.append(("betfair", g[g["p_ex"].notna() & g["p_ex_close"].notna()
                                      & ((g["p_ex"] - g["p_book"]).abs() < 0.12)]))
        out.append({"mercado": kind, "referencia": "—", "EV mín": math.nan, "n": len(g),
                    "EV al cierre": float((g["p_close"] * g["price"] - 1).mean()), "ROI": _roi(g)})
        for ref, h in refs:
            p_ref, p_close = (h["p_ex"], h["p_ex_close"]) if ref == "betfair" else (h["p_book"], h["p_close"])
            ev = expected_value(p_ref, 0.0, h["price"])
            for thr in min_evs:
                pick = ev > thr if thr == 0 else ev >= thr
                b = h[pick]
                if len(b):
                    out.append({"mercado": kind, "referencia": ref, "EV mín": thr, "n": len(b),
                                "EV al cierre": float((p_close[pick] * b["price"] - 1).mean()), "ROI": _roi(b)})
    return pd.DataFrame(out)


def _roi(b: pd.DataFrame) -> float:
    return float(np.where(b["won"], b["price"] - 1, -1).mean())


# ----------------------------------------------------------------------- otras casas
def _ci(x, groups=None) -> str:
    """Media e IC 95 % (normal) en %, con coma decimal. Con `groups` (el partido de cada apuesta), el error es el
    agrupado por partido: varias líneas del mismo partido no cuentan como apuestas independientes."""
    x = pd.Series(np.asarray(x, dtype=float))
    keep = x.notna().to_numpy()
    x = x[keep]
    if x.empty:
        return "–"
    m, n = x.mean(), len(x)
    if groups is None:
        se = x.std(ddof=1) / math.sqrt(n) if n > 1 else float("nan")
    else:
        g = np.asarray(groups)[keep]
        k = len(set(g))
        r = (x - m).groupby(g).sum()
        se = math.sqrt(k / (k - 1) * (r ** 2).sum()) / n if k > 1 else float("nan")
    half = 1.96 * se
    fmt = lambda v: f"{v * 100:+.1f} %".replace(".", ",").replace("-", "−")
    return fmt(m) + ("" if math.isnan(half) else f" ({fmt(m - half)} a {fmt(m + half)})")


def _rule_row(name: str, b: pd.DataFrame, closes: tuple[str, ...]) -> str:
    if b.empty:
        return f"| {name} | 0 | 0 |" + " |" * (3 + len(closes))
    g = b["fixture"].to_numpy()
    clv = " | ".join(_ci(b[c] * b["price"] - 1, g) for c in closes)
    odds = f"{b['price'].mean():.2f}".replace(".", ",")
    return (f"| {name} | {len(b)} | {b['fixture'].nunique()} | {odds} | {b['won'].mean() * 100:.0f} % | {clv} "
            f"| {_ci(np.where(b['won'], b['price'] - 1, -1), g)} |")


def _agree_label(ev: pd.Series, thr: float) -> pd.Series:
    pct = f"{thr * 100:.0f} %"
    return pd.Series(np.select([ev.isna(), ev >= thr, ev >= 0],
                               ["sin precio de Pinnacle", f"Pinnacle también ve {pct} o más", f"Pinnacle ve 0–{pct}"],
                               "Pinnacle no ve ventaja"), index=ev.index)


def others_report(rows: pd.DataFrame, hours: float, min_ev: float = 0.03) -> str:
    """Markdown: ¿acierta más Pinnacle que bet365 y Betfair?, y la regla de Betfair (ganador) partida por lo que dice
    Pinnacle en el mismo momento; también la regla con Pinnacle de referencia en todos los mercados."""
    games = rows["fixture"].nunique()
    with_pin = rows.loc[rows["p_pin"].notna(), "fixture"].nunique() if "p_pin" in rows else 0
    L = ["## NBA: qué dicen las otras casas (historial gratuito de OddsPapi)", "",
         (f"{games} partidos terminados; {with_pin} con cuotas de Pinnacle. Decisión {hours:g} h antes del inicio; "
          "cierre = última cuota antes del inicio. Probabilidades sin margen (método proporcional)."), ""]
    if not with_pin:
        return "\n".join(L + ["Sin cuotas de Pinnacle en el historial descargado."]) + "\n"
    L += ["### ¿Qué casa acierta más? (línea principal, log loss: menos es mejor)", "",
          ("Mismas selecciones para todas las fuentes de cada fila. Diferencia con bet365 e IC 95 % por partido: "
           "negativa = acierta más que bet365; si el intervalo cruza el cero, no se distingue del azar."), "",
          ("| Mercado | Momento | Selecciones | bet365 | Pinnacle | Betfair | Pinnacle − bet365 "
           "| Betfair − bet365 |"), "|---|---|---|---|---|---|---|---|"]
    main = main_lines(rows)
    for kind, g in main.groupby("kind"):
        for label, cols in (("decisión", ("p_book", "p_pin", "p_ex")), ("cierre", ("p_close", "p_pin_close",
                                                                                      "p_ex_close"))):
            use = [c for c in cols if c in g and (kind == "moneyline" or not c.startswith("p_ex"))]
            h = g.dropna(subset=use)
            if len(h) < 20:
                continue
            cells = [f"{log_loss(h[c], h['won']):.4f}".replace(".", ",") if c in use else "–" for c in cols]
            cells += [_paired(h, c, cols[0]) if c in use else "–" for c in cols[1:]]
            L.append(f"| {kind} | {label} | {len(h)} | " + " | ".join(cells) + " |")
    ml = rows[(rows["kind"] == "moneyline")]
    if "p_ex" in ml:
        h = ml[ml["p_ex"].notna() & ml["p_ex_close"].notna() & ((ml["p_ex"] - ml["p_book"]).abs() < 0.12)]
        b = h[h["p_ex"] * h["price"] - 1 >= min_ev]
        closes = ("p_ex_close", "p_pin_close", "p_close")
        head = ("| Apuestas | Partidos | Cuota media | Acierto | CLV cierre Betfair | CLV cierre Pinnacle "
                "| CLV cierre bet365 | Rentabilidad |")
        L += ["", f"### Regla de Betfair en el ganador (bet365 paga {min_ev * 100:.0f} % o más): ¿qué dice Pinnacle?",
              "", ("IC 95 % por partido entre paréntesis. «Pinnacle también ve…»: la ventaja de la misma cuota de "
                   "bet365 con Pinnacle sin margen en el mismo momento."), "",
              "| Grupo " + head, "|---|---|---|---|---|---|---|---|---|", _rule_row("Todas", b, closes)]
        for k, part in b.groupby(_agree_label(b["p_pin"] * b["price"] - 1, min_ev)):
            L.append(_rule_row(str(k), part, closes))
    pin = rows[rows["p_pin"].notna() & rows["p_pin_close"].notna() & ((rows["p_pin"] - rows["p_book"]).abs() < 0.12)]
    closes = ("p_pin_close", "p_close")
    L += ["", f"### Pinnacle de referencia (bet365 paga {min_ev * 100:.0f} % o más que Pinnacle sin margen)", "",
          ("Todas las líneas, no solo la principal: un partido puede dar varias apuestas, y el IC 95 % es por "
           "partido."), "",
          ("| Mercado | Apuestas | Partidos | Cuota media | Acierto | CLV cierre Pinnacle | CLV cierre bet365 "
           "| Rentabilidad |"),
          "|---|---|---|---|---|---|---|---|", _rule_row("Todo bet365, sin elegir", pin, closes)]
    for kind, g in pin.groupby("kind"):
        L.append(_rule_row(kind, g[g["p_pin"] * g["price"] - 1 >= min_ev], closes))
    return "\n".join(L) + "\n"


def hours_report(by_hour: dict[float, pd.DataFrame], min_ev: float = 0.03) -> str:
    """Markdown: la regla de Betfair en el ganador según las horas antes del inicio a las que se decide (`by_hour`:
    las filas de `build_rows` de cada hora). Dos umbrales: la regla original (Betfair sin margen × cuota de bet365 > 1)
    y la del plan (≥ `min_ev`), sin la oferta +20. CLV frente al cierre de Betfair, Pinnacle y bet365."""
    closes = ("p_ex_close", "p_pin_close", "p_close")
    games = max((r["fixture"].nunique() for r in by_hour.values() if not r.empty), default=0)
    L = ["", "### Regla de Betfair en el ganador según la hora de decisión", "",
         (f"{games} partidos. Se apuesta en bet365 si Betfair sin margen × su cuota − 1 pasa del umbral, con Betfair y "
          "bet365 sin margen a menos de 12 puntos; sin la oferta +20. IC 95 % por partido entre paréntesis."), "",
         ("| Horas antes | Ventaja | Apuestas | Partidos | Cuota media | Acierto | CLV cierre Betfair "
          "| CLV cierre Pinnacle | CLV cierre bet365 | Rentabilidad |"), "|---|---|---|---|---|---|---|---|---|---|"]
    for hours, rows in by_hour.items():
        ml = rows[rows["kind"] == "moneyline"] if "kind" in rows else rows
        if "p_ex" in ml:
            ml = ml[ml["p_ex"].notna() & ml["p_ex_close"].notna() & ((ml["p_ex"] - ml["p_book"]).abs() < 0.12)]
            ev = ml["p_ex"] * ml["price"] - 1
        else:
            ev = pd.Series(dtype=float)
        h = f"{hours:g}".replace(".", ",")
        for label, pick in (("> 0 %", ev > 0), (f"≥ {min_ev * 100:.0f} %", ev >= min_ev)):
            L.append(_rule_row(f"{h} | {label}", ml[pick] if len(ev) else ml.iloc[0:0], closes))
    return "\n".join(L) + "\n"

