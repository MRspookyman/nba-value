"""Selección de apuestas: nota A/B/C con motivos a favor y en contra y plan del día.

La banca real y las fases (validación, pausa) se calculan en el navegador con el registro de apuestas del usuario."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass

import pandas as pd

from .probability import expected_value

GRADES = ("A", "B", "C", "X")  # X = descartada


@dataclass(frozen=True)
class Rules:
    min_ev: float
    max_odds: float
    kelly_fraction: float
    min_stake: float
    max_picks: int
    max_exposure: float  # fracción de la banca que puede estar en juego a la vez
    min_odds: float = 1.30
    max_gap: float = 0.12  # discrepancia máxima tolerable entre modelo y mercado (puntos de probabilidad)
    max_per_game: int = 2


# ----------------------------------------------------------------- evaluación
def assess(row: pd.Series, rules: Rules) -> tuple[int, str, list[str], list[str]]:
    """Puntuación 0-100, nota y motivos. Una sola condición eliminatoria pone la nota X.

    Los backtests (`backtest`, `backtest-cuotas` y ESTUDIO.md) coinciden: el modelo propio acierta menos que el
    mercado y sus apuestas contra bet365 pierden al cierre; la única regla con CLV positivo es apostar cuando Betfair
    Exchange, por sí solo, ve valor en bet365. Kalshi y Polymarket (poca liquidez) no se han podido validar. Por eso
    A/B exige Betfair con EV propio ≥ MIN_EV; el resto no pasa de C (no entra en el plan)."""
    pros: list[str] = []
    cons: list[str] = []
    fatal = capped = False
    score = 0.0
    price, ev, p, src = float(row["cuota"]), float(row["EV"]), float(row["p"]), row["fuente"]
    push = float(row.get("p_push") or 0.0)
    extra = float(row.get("p_extra") or 0.0)  # oferta +20 de bet365 en el ganador
    ref = row.get("casa_ref") or "mercado"

    if ev < rules.min_ev:
        cons.append(f"EV {ev:+.1%} por debajo del mínimo ({rules.min_ev:.0%})")
        fatal = True
    else:
        score += min(25.0, ev * 250)
        pros.append(f"EV {ev:+.1%}: gana {ev * 100:.0f} céntimos por euro a largo plazo")

    # Fiabilidad de la referencia: "sharp" (Betfair), "confirmada" (Kalshi/Polymarket coincide con bet365 sin
    # margen) o "sin contrastar". Solo Betfair tiene backtest con CLV positivo.
    check = row.get("ref_fiable") if isinstance(row.get("ref_fiable"), str) and row.get("ref_fiable") else "sharp"
    if src in ("modelo+ref", "ref"):
        if check == "sharp":
            score += 30 if src == "modelo+ref" else 20
            pros.append(f"Hay mercado sharp ({ref}) que respalda la probabilidad" if src == "modelo+ref"
                        else f"{ref} sin margen paga menos que bet365 (el modelo no cubre este mercado)")
        else:
            score += 8
            capped = True
            cons.append(f"{ref} tiene poca liquidez y su ventaja frente a bet365 no está validada en ningún backtest: "
                        "como mucho nota C")
    elif src == "modelo+casa":
        capped = True
        cons.append("Sin mercado sharp: el valor sale solo de que el modelo discrepa de bet365, y en el backtest "
                    "esas apuestas pierden al cierre. Como mucho nota C")
    else:
        cons.append("Solo modelo, sin ningún precio de mercado: no ve lesiones ni rotaciones")
        fatal = True

    pm, pr, pc = row.get("p_modelo"), row.get("p_ref"), row.get("p_casa")
    if src in ("modelo+ref", "ref") and pd.notna(pr):
        ev_ref = expected_value(float(pr) * (1 - push) + extra, push, price)
        if ev_ref >= rules.min_ev:
            score += 15
            pros.append(f"{ref} por sí solo ya ve valor: EV {ev_ref:+.1%} sin contar el modelo")
        else:
            capped = True
            cons.append(f"{ref} ({float(pr):.1%}) solo da EV {ev_ref:+.1%} frente a bet365, menos del mínimo "
                        f"({rules.min_ev:.0%}); el resto lo pone el modelo, que acierta menos que el mercado. "
                        "Como mucho nota C")
        if pd.notna(pc) and abs(float(pr) - float(pc)) > rules.max_gap:
            cons.append(f"{ref} ({float(pr):.0%}) y bet365 sin margen ({float(pc):.0%}) discrepan más de "
                        f"{rules.max_gap * 100:.0f} puntos: precio erróneo o retirado")
            fatal = True
    if extra > 0:
        pros.append(f"Oferta +20 de bet365: cobras también si va 20 arriba y pierde (+{extra * price:.1%} de EV)")
    if pd.notna(pm) and pd.notna(pr):
        gap = abs(float(pm) - float(pr))
        if gap > rules.max_gap:
            score -= 20
            cons.append(f"Modelo ({pm:.0%}) y mercado ({pr:.0%}) discrepan {gap * 100:.0f} puntos: "
                        "probablemente falta información")
            fatal = fatal or gap > 1.5 * rules.max_gap

    if price > rules.max_odds:
        cons.append(f"Cuota {price:.2f} por encima de {rules.max_odds:.1f}: demasiada varianza")
        fatal = True
    elif price < rules.min_odds:
        cons.append(f"Cuota {price:.2f}: muy poco margen de error")
        fatal = True
    elif 1.5 <= price <= 3.5:
        score += 10
        pros.append(f"Cuota {price:.2f} en zona de baja varianza")
    elif price > 3.5:
        score -= 10
        cons.append(f"Cuota {price:.2f}: los precios de los no favoritos sobrestiman su probabilidad "
                    "(sesgo favorito-longshot, también en Kalshi y Polymarket)")

    if p >= 0.45:
        score += 5
        pros.append(f"Se acierta {p:.0%} de las veces")
    elif p < 0.20:
        score -= 5
        cons.append(f"Se acierta solo {p:.0%} de las veces: rachas largas sin ganar")

    if isinstance(row.get("aviso"), str) and row["aviso"]:
        score -= 15
        cons.append(row["aviso"])

    info = json.loads(row.get("liquidacion") or '{"kind": "manual"}')
    if info["kind"].startswith("player"):
        score -= 5
        cons.append("Prop de jugador: depende de sus minutos y rol de esa noche")
    elif info.get("period", "game") != "game":
        score -= 5
        cons.append("Mercado de cuarto o mitad: el modelo es menos preciso")
    if info["kind"] == "manual":
        cons.append("No se liquida sola: tendrás que marcar el resultado a mano")

    score_i = int(round(max(0.0, min(100.0, score))))
    grade = "X" if fatal else "A" if score_i >= 60 else "B" if score_i >= 40 else "C" if score_i >= 20 else "X"
    if capped and grade in ("A", "B"):
        grade = "C"
    return score_i, grade, pros, cons


def grade_frame(df: pd.DataFrame, rules: Rules) -> pd.DataFrame:
    out = df.copy()
    res = [assess(r, rules) for _, r in out.iterrows()]
    out["score"] = [r[0] for r in res]
    out["nota"] = [r[1] for r in res]
    out["a_favor"] = [" | ".join(r[2]) for r in res]
    out["en_contra"] = [" | ".join(r[3]) for r in res]
    return out


# ----------------------------------------------------------------- plan del día
def _family(row: pd.Series) -> str:
    """Grupo de correlación dentro de un partido: misma familia = apuestas que ganan o pierden juntas."""
    info = json.loads(row.get("liquidacion") or '{"kind": "manual"}')
    kind = info["kind"]
    if kind.startswith("player"):
        return f"jugador:{info.get('player_id')}"
    if kind in ("moneyline", "1x2", "spread"):
        return "lado"
    if kind in ("total", "team_total", "oddeven"):
        return "puntos"
    return f"otro:{row['mercado']}"


def daily_plan(graded: pd.DataFrame, rules: Rules, bank: dict, allowed: tuple[str, ...]) -> pd.DataFrame:
    """Mejores apuestas sin correlación, con stake Kelly sobre la banca y sin superar el dinero disponible.

    En la nube `bank` es la banca nominal ({"actual": INITIAL_BANKROLL, "en_juego": 0}): la banca real y las apuestas
    abiertas solo existen en el registro guardado en el navegador del usuario."""
    order = {g: i for i, g in enumerate(GRADES)}
    cand = graded[graded["nota"].isin(allowed) & (graded["stake"] > 0)].copy()
    cand["_o"] = cand["nota"].map(order)
    cand = cand.sort_values(["_o", "score", "EV"], ascending=[True, False, False])
    taken, families, per_game = [], set(), Counter()
    for idx, r in cand.iterrows():
        fam = (r["partido"], _family(r))
        # Misma familia en un partido = ganan o pierden juntas; tope de apuestas por partido; mínimo de la casa
        if fam in families or per_game[r["partido"]] >= rules.max_per_game or r["stake"] < rules.min_stake:
            continue
        families.add(fam)
        per_game[r["partido"]] += 1
        taken.append(idx)
        if len(taken) == rules.max_picks:
            break
    plan = graded.loc[taken].copy()
    budget = max(0.0, bank["actual"] * rules.max_exposure - bank["en_juego"])
    total = float(plan["stake"].sum())
    if total > budget > 0:  # Kelly de apuestas simultáneas: no se puede apostar más de lo que hay
        plan["stake"] = (plan["stake"] * budget / total).round(2)
        plan = plan[plan["stake"] >= rules.min_stake]
    elif budget <= 0:
        plan = plan.iloc[0:0]
    plan["stake"] = plan["stake"].round(2)
    plan["ganancia_esperada"] = (plan["stake"] * plan["EV"]).round(2)
    return plan
