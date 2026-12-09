"""Backtest del modelo de equipos frente a los resultados reales y a las líneas de cierre (ESPN).

Para cada día de la temporada se ajusta el modelo solo con los partidos anteriores (sin mirar el futuro), se
predicen los partidos de ese día y se compara con:
  - el resultado real (sesgo y error del total y del margen);
  - la línea de las casas (¿el modelo aporta algo que el mercado no tenga ya?).

La medida clave es el «peso óptimo del modelo»: la pendiente de (real − línea) frente a (modelo − línea).
0 = el modelo no añade nada a la línea; 1 = la línea no añade nada al modelo. Es comparable a MODEL_WEIGHT.

Limitación: no hay partes de lesiones históricos, así que el modelo va sin ajuste por bajas (la línea sí las
tiene en cuenta). En producción el modelo sí descuenta lesiones, de modo que esto es una cota pesimista.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .probability import norm_cdf
from .team_model import TeamModel

BET_PRICE = 1.91  # -110, el precio típico de spreads y totales
MIN_TRAIN_GAMES = 100


def walk_forward(logs: pd.DataFrame, games: list[dict]) -> pd.DataFrame:
    """Una fila por partido con predicción del modelo (entrenado solo con el pasado), línea y resultado."""
    info = {g["event_id"]: g for g in games}
    per_game = logs.sort_values("GAME_DATE").drop_duplicates("GAME_ID")[["GAME_ID", "GAME_DATE"]]
    rows = []
    for day, todays in per_game.groupby("GAME_DATE"):
        past = logs[logs["GAME_DATE"] < day]
        if past["GAME_ID"].nunique() < MIN_TRAIN_GAMES:
            continue
        model = TeamModel(logs, day)
        for gid in todays["GAME_ID"]:
            g = info[gid]
            h, a = g["teams"]["home"], g["teams"]["away"]
            try:
                p = model.predict(h["id"], a["id"], day)
            except KeyError:
                continue
            rows.append({
                "fecha": day, "partido": f"{a['abbr']} @ {h['abbr']}",
                "total_modelo": p.home_pts + p.away_pts, "margen_modelo": p.home_pts - p.away_pts,
                "sd_total": p.total_sd, "sd_margen": p.margin_sd,
                "total_linea": g["total"], "margen_linea": -g["spread_home"] if g["spread_home"] is not None else None,
                "ml_home": g["ml_home"], "ml_away": g["ml_away"],
                "total_real": h["pts"] + a["pts"], "margen_real": h["pts"] - a["pts"],
            })
    return pd.DataFrame(rows)


@dataclass
class Weight:
    slope: float
    se: float
    n: int

    @property
    def ci(self) -> tuple[float, float]:
        return self.slope - 1.96 * self.se, self.slope + 1.96 * self.se


def optimal_weight(model: pd.Series, line: pd.Series, real: pd.Series) -> Weight:
    """Pendiente (sin intercepto) de real − línea sobre modelo − línea, con su error estándar."""
    x, y = (model - line).to_numpy(float), (real - line).to_numpy(float)
    b = float(x @ y / (x @ x))
    resid = y - b * x
    se = math.sqrt(float(resid @ resid) / (len(x) - 1) / float(x @ x))
    return Weight(b, se, len(x))


def _bets(df: pd.DataFrame, kind: str, weight: float, min_ev: float) -> dict:
    """Apuestas a −110 que el sistema habría hecho con la probabilidad mezclada modelo/mercado (50 %)."""
    if kind == "total":
        p_over = 1 - (df["total_linea"] - df["total_modelo"]).div(df["sd_total"]).map(norm_cdf)
        win_side = np.sign(df["total_real"] - df["total_linea"])
    else:  # local cubre el hándicap
        p_over = 1 - (df["margen_linea"] - df["margen_modelo"]).div(df["sd_margen"]).map(norm_cdf)
        win_side = np.sign(df["margen_real"] - df["margen_linea"])
    p = weight * p_over + (1 - weight) * 0.5
    side = np.where(p * BET_PRICE - 1 >= min_ev, 1, np.where((1 - p) * BET_PRICE - 1 >= min_ev, -1, 0))
    placed = side != 0
    outcome = side[placed] * win_side[placed]
    decided = outcome != 0
    wins = int((outcome > 0).sum())
    profit = wins * (BET_PRICE - 1) - int((outcome < 0).sum())
    return {"apuestas": int(placed.sum()), "acierto": wins / max(1, int(decided.sum())),
            "roi": profit / max(1, int(placed.sum()))}


def _logloss(p: pd.Series, y: pd.Series) -> float:
    p = p.clip(1e-6, 1 - 1e-6)
    return float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean())


def report(df: pd.DataFrame, season: str, model_weight: float, min_ev: float) -> str:
    """Resumen en Markdown."""
    out = [f"# Backtest del modelo de equipos · temporada {season}", "",
           f"{len(df)} partidos predichos sin mirar el futuro (a partir de los {MIN_TRAIN_GAMES} primeros). "
           "Líneas: ESPN (consenso de cierre). El modelo va **sin ajuste por lesiones**.", ""]
    for kind, label in (("total", "Total de puntos"), ("margen", "Margen (local − visitante)")):
        d = df.dropna(subset=[f"{kind}_linea"])
        m, line, real = d[f"{kind}_modelo"], d[f"{kind}_linea"], d[f"{kind}_real"]
        w = optimal_weight(m, line, real)
        lo, hi = w.ci
        out += [f"## {label} ({len(d)} partidos con línea)", "",
                "| | Modelo | Línea |", "|---|---|---|",
                f"| Sesgo medio (predicho − real) | {(m - real).mean():+.2f} | {(line - real).mean():+.2f} |",
                f"| Error absoluto medio | {(m - real).abs().mean():.2f} | {(line - real).abs().mean():.2f} |",
                f"| Modelo − línea (media) | {(m - line).mean():+.2f} | |", "",
                f"**Peso óptimo del modelo:** {w.slope:.2f} (IC 95 %: {lo:.2f} a {hi:.2f}). "
                f"Valor actual de MODEL_WEIGHT: {model_weight:.2f}.", ""]
        sim = [(wt, _bets(d, "total" if kind == "total" else "margen", wt, min_ev))
               for wt in sorted({model_weight, max(0.0, round(w.slope, 2))})]
        out += ["| Peso del modelo | Apuestas (EV ≥ {:.0%}) | Acierto | ROI a 1,91 |".format(min_ev),
                "|---|---|---|---|"]
        out += [f"| {wt:.2f} | {s['apuestas']} | {s['acierto']:.1%} | {s['roi']:+.1%} |" for wt, s in sim]
        out.append("")
        months = d.assign(mes=d["fecha"].dt.strftime("%Y-%m")).groupby("mes")
        out += ["| Mes | Partidos | Sesgo modelo | Sesgo línea | Error modelo | Error línea |", "|---|---|---|---|---|---|"]
        for mes, g in months:
            gm, gl, gr = g[f"{kind}_modelo"], g[f"{kind}_linea"], g[f"{kind}_real"]
            out.append(f"| {mes} | {len(g)} | {(gm - gr).mean():+.1f} | {(gl - gr).mean():+.1f} | "
                       f"{(gm - gr).abs().mean():.1f} | {(gl - gr).abs().mean():.1f} |")
        out.append("")
    d = df.dropna(subset=["ml_home", "ml_away"])
    d = d[d["margen_real"] != 0]
    if len(d):
        inv_h, inv_a = 1 / d["ml_home"], 1 / d["ml_away"]
        p_mkt = inv_h / (inv_h + inv_a)
        p_mod = (d["margen_modelo"] / d["sd_margen"]).map(norm_cdf)
        y = (d["margen_real"] > 0).astype(float)
        blend = model_weight * p_mod + (1 - model_weight) * p_mkt
        out += [f"## Ganador ({len(d)} partidos con moneyline)", "",
                "Log-loss (menos es mejor):", "",
                f"- Modelo: {_logloss(p_mod, y):.4f}",
                f"- Mercado sin margen: {_logloss(p_mkt, y):.4f}",
                f"- Mezcla con MODEL_WEIGHT={model_weight:.2f}: {_logloss(blend, y):.4f}", ""]
    out += ["## Cómo leerlo", "",
            "- **Sesgo**: si el del modelo es claramente positivo en totales, el modelo empuja hacia los Over.",
            "- **Peso óptimo**: si su intervalo incluye 0, no hay prueba de que el modelo aporte algo a la línea; "
            "el valor que se detecte vendrá del ruido. Si es menor que MODEL_WEIGHT, el modelo pesa demasiado.",
            "- **ROI** simulado a −110 apostando cuando la mezcla da EV ≥ MIN_EV. Con pocos cientos de apuestas "
            "el margen de error es de varios puntos de ROI."]
    return "\n".join(out)
