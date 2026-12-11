"""Selección de apuestas: veredicto («ganadora» o no), nota A/B/C con motivos a favor y en contra y plan del día.

La banca real y las fases (validación, pausa) se calculan en el navegador con el registro de apuestas del usuario."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass

import pandas as pd

from .probability import expected_value

GRADES = ("A", "B", "C", "X")  # X = descartada

# La regla validada (ESTUDIO.md): apostar en bet365 cuando Betfair Exchange, por sí solo, ve al menos MIN_EV de
# ventaja en el GANADOR del partido. El backtest solo descargó Betfair para ese mercado; hándicaps, totales, líneas
# alternativas, props y cuartos no se han probado y en Betfair tienen poco dinero, así que no pasan de nota C.
VALIDATED_KINDS = ("moneyline",)
SHARP_REFS = ("betfair-ex",)

# Veredicto que ve el usuario en la página. «ganadora» = cumple la regla validada: deja beneficio a la larga
# según la evidencia disponible, no que vaya a ganar esa noche. «explorar» = apuesta de prueba con el importe
# mínimo para medir un tipo de apuesta que aún no tiene pruebas (ver EXPLORE_*).
VERDICTS = ("ganadora", "explorar", "sin_validar", "poca_ventaja", "descartada", "solo_modelo", "sin_valor")
MODEL_MIN_EDGE = 0.05  # «solo_modelo»: el modelo ve al menos un 5 % (el mercado no)

# «Para explorar»: la misma lógica de las ganadoras (Betfair sin margen frente a bet365, con sus filtros de cuota y
# discrepancia) donde aún no hay pruebas: el Ganador con menos ventaja que el mínimo y el hándicap y el total del
# partido. Se apuesta el mínimo; el CLV de cada tipo (registro de señales y Mis apuestas) decide si pasa a ganadora.
EXPLORE_MIN_EV = 0.01  # Ganador: de +1 % hasta el mínimo de las ganadoras
EXPLORE_KINDS = ("spread", "total")  # hándicap y puntos totales del partido, con EV ≥ min_ev
# Fútbol (futbol_diario): el 1X2 de las cinco grandes ligas con el pago anticipado de bet365, con EV ≥ min_ev. El
# backtest le da CLV positivo, pero toda la ventaja es la oferta y aún no hay apuestas reales: va a «Para explorar».
FOOTBALL = "futbol"
EXPLORE_TYPES = ("ganador", "principal", "alternativa", FOOTBALL)  # por orden de preferencia
MAX_EXPLORE = 4  # apuestas de prueba de la NBA al día como mucho
MAX_EXPLORE_FUTBOL = 4  # y de fútbol, aparte
MAIN_KINDS = ("spread", "total")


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


def _info(row: pd.Series) -> dict:
    raw = row.get("liquidacion")
    return json.loads(raw) if isinstance(raw, str) and raw else {"kind": "manual"}


def is_football(row: pd.Series) -> bool:
    return row.get("deporte") == FOOTBALL or _info(row).get("deporte") == FOOTBALL


def validated_market(row: pd.Series) -> bool:
    """Ganador del partido completo (con prórroga): el único mercado donde se ha medido la ventaja de Betfair."""
    info = _info(row)
    return info.get("kind") in VALIDATED_KINDS and info.get("period", "game") == "game"


def main_lines(df: pd.DataFrame) -> pd.Series:
    """True en el Ganador del partido y, de hándicap y puntos totales, en la línea principal de cada partido: la más
    cercana al 50 % en bet365 sin margen (cada línea es un mercado de OddsPapi con sus dos lados)."""
    if df.empty or "liquidacion" not in df:
        return pd.Series(False, index=df.index, dtype=bool)
    info = df["liquidacion"].map(lambda s: json.loads(s) if isinstance(s, str) and s else {})
    kind = info.map(lambda i: i.get("kind"))
    game = info.map(lambda i: i.get("period", "game") == "game")
    football = info.map(lambda i: i.get("deporte") == FOOTBALL)
    main = (game & (kind.eq("moneyline") | (kind.eq("1x2") & football))).astype(bool)
    if not {"partido", "market_id", "cuota"} <= set(df.columns):
        return main
    p = pd.to_numeric(df["p_casa"], errors="coerce") if "p_casa" in df else pd.Series(float("nan"), index=df.index)
    p = p.fillna(1 / df["cuota"])
    key = df["partido"].astype(str) + "|" + df["market_id"].astype(str)
    for k in MAIN_KINDS:
        sel = game & kind.eq(k)
        if not sel.any():
            continue
        dist = (p[sel] - 0.5).abs().groupby(key[sel]).max()
        best = dist.groupby(dist.index.str.rsplit("|", n=1).str[0].to_numpy()).idxmin()
        main |= sel & key.isin(set(best))
    return main.astype(bool)


def sharp_reference(row: pd.Series) -> bool:
    """La probabilidad de mercado viene de Betfair Exchange (no de Kalshi/Polymarket ni de la propia bet365)."""
    check = row.get("ref_fiable") if isinstance(row.get("ref_fiable"), str) and row.get("ref_fiable") else "sharp"
    ref = str(row.get("casa_ref") or "")
    return (row.get("fuente") in ("modelo+ref", "ref") and check == "sharp"
            and (not ref or ref.split("+", 1)[0] in SHARP_REFS) and pd.notna(row.get("p_ref")))


def market_ev(row: pd.Series) -> float | None:
    """EV con la probabilidad de la referencia sin el modelo (más la oferta +20 si aplica)."""
    pr = row.get("p_ref")
    if row.get("fuente") not in ("modelo+ref", "modelo+casa", "ref") or pr is None or pd.isna(pr):
        return None
    push = float(row.get("p_push") or 0.0)
    extra = float(row.get("p_extra") or 0.0)
    return round(expected_value(float(pr) * (1 - push) + extra, push, float(row["cuota"])), 6)


# ----------------------------------------------------------------- evaluación
def assess(row: pd.Series, rules: Rules) -> tuple[int, str, list[str], list[str]]:
    """Puntuación 0-100, nota y motivos. Una sola condición eliminatoria pone la nota X.

    Los backtests (`backtest`, `backtest-cuotas` y ESTUDIO.md) coinciden: el modelo propio acierta menos que el
    mercado y sus apuestas contra bet365 pierden al cierre; la única regla con CLV positivo es apostar cuando Betfair
    Exchange, por sí solo, ve valor en el ganador de bet365. Por eso la nota A/B es exactamente esa regla
    (`validated_market`, Betfair con EV propio ≥ MIN_EV, sin discrepancias ni cuotas fuera de rango) y la puntuación
    solo ordena: las dudas de lesiones o una cuota alta bajan de A a B, pero no quitan la ventaja medida. El resto
    no pasa de C (no entra en el plan)."""
    pros: list[str] = []
    cons: list[str] = []
    fatal = False
    score = 0.0
    price, ev, p, src = float(row["cuota"]), float(row["EV"]), float(row["p"]), row["fuente"]
    push = float(row.get("p_push") or 0.0)
    extra = float(row.get("p_extra") or 0.0)  # oferta +20 de bet365 en el ganador
    ref = row.get("casa_ref") or "mercado"
    rule_ok = True  # la regla validada se cumple (se pone a False con el primer motivo que la rompe)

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
            rule_ok = False
            cons.append(f"{ref} tiene poca liquidez y su ventaja frente a bet365 no está validada en ningún backtest: "
                        "como mucho nota C")
    elif src == "modelo+casa":
        rule_ok = False
        cons.append("Sin mercado sharp: el valor sale solo de que el modelo discrepa de bet365, y en el backtest "
                    "esas apuestas pierden al cierre. Como mucho nota C")
    else:
        rule_ok = False
        cons.append("Solo modelo, sin ningún precio de mercado: no ve lesiones ni rotaciones")
        fatal = True

    if is_football(row):
        rule_ok = False
        cons.append("Fútbol: la regla con el pago anticipado de bet365 se ha probado en el backtest (8 ligas, "
                    "2024-2026), aún no con apuestas reales; se mide con el mínimo. Como mucho nota C")
    elif not validated_market(row):
        rule_ok = False
        cons.append("Mercado sin validar: la ventaja de Betfair solo se ha medido en el Ganador del partido; en "
                    "hándicaps, totales y líneas alternativas Betfair tiene poco dinero. Como mucho nota C")

    pm, pr, pc = row.get("p_modelo"), row.get("p_ref"), row.get("p_casa")
    if src in ("modelo+ref", "ref") and pd.notna(pr):
        ev_ref = expected_value(float(pr) * (1 - push) + extra, push, price)
        if ev_ref >= rules.min_ev:
            score += 15
            pros.append(f"{ref} por sí solo ya ve valor: EV {ev_ref:+.1%} sin contar el modelo")
        else:
            rule_ok = False
            cons.append(f"{ref} ({float(pr):.1%}) solo da EV {ev_ref:+.1%} frente a bet365, menos del mínimo "
                        f"({rules.min_ev:.0%}); el resto lo pone el modelo, que acierta menos que el mercado. "
                        "Como mucho nota C")
        if pd.notna(pc) and abs(float(pr) - float(pc)) > rules.max_gap:
            cons.append(f"{ref} ({float(pr):.0%}) y bet365 sin margen ({float(pc):.0%}) discrepan más de "
                        f"{rules.max_gap * 100:.0f} puntos: precio erróneo o retirado")
            fatal = True
    if extra > 0:
        pros.append(f"Pago anticipado de bet365: cobras también si se pone dos goles por delante y no gana "
                    f"(+{extra * price:.1%} de EV)" if is_football(row)
                    else f"Oferta +20 de bet365: cobras también si va 20 arriba y pierde (+{extra * price:.1%} de EV)")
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

    info = _info(row)
    if info["kind"].startswith("player"):
        score -= 5
        cons.append("Prop de jugador: depende de sus minutos y rol de esa noche")
    elif info.get("period", "game") != "game":
        score -= 5
        cons.append("Mercado de cuarto o mitad: el modelo es menos preciso")
    if info["kind"] == "manual":
        cons.append("No se liquida sola: tendrás que marcar el resultado a mano")

    score_i = int(round(max(0.0, min(100.0, score))))
    if fatal:
        grade = "X"
    elif rule_ok:
        grade = "A" if score_i >= 60 else "B"
    else:
        grade = "C" if score_i >= 20 else "X"
    return score_i, grade, pros, cons


def signal_type(row: pd.Series, rules: Rules) -> tuple[str, float] | None:
    """(tipo, ventaja según Betfair) si la cuota es una señal: Betfair sin margen ve al menos EXPLORE_MIN_EV en el
    Ganador, el hándicap o los puntos totales del partido (o en el 1X2 del fútbol, con el pago anticipado), y pasa los
    filtros de seguridad de las ganadoras (cuota en rango, Betfair y bet365 sin margen a menos de max_gap, el modelo a
    menos de 1,5 × max_gap). Tipo: «ganador», «principal» (la línea más cercana al 50 %, `linea_principal`),
    «alternativa» o «futbol». Si no, None. Es lo que apunta el registro de señales (`signals`) y de donde salen las
    apuestas de prueba (`explore_type`)."""
    ev_m = market_ev(row)
    if ev_m is None or ev_m < EXPLORE_MIN_EV or not sharp_reference(row):
        return None
    price = float(row["cuota"])
    if not rules.min_odds <= price <= rules.max_odds:
        return None
    pr, pc, pm = float(row["p_ref"]), row.get("p_casa"), row.get("p_modelo")
    if pc is not None and pd.notna(pc) and abs(pr - float(pc)) > rules.max_gap:
        return None
    if pm is not None and pd.notna(pm) and abs(float(pm) - pr) > 1.5 * rules.max_gap:
        return None
    info = _info(row)
    if info.get("period", "game") != "game":
        return None
    if is_football(row):
        return (FOOTBALL, ev_m) if info.get("kind") == "1x2" else None
    if validated_market(row):
        return "ganador", ev_m
    if info.get("kind") in EXPLORE_KINDS:
        return ("principal" if bool(row.get("linea_principal")) else "alternativa"), ev_m
    return None


def explore_type(row: pd.Series, rules: Rules) -> str | None:
    """Tipo de apuesta de prueba (EXPLORE_TYPES) o None: una señal (`signal_type`) que no es ganadora.
    - «ganador»: el Ganador del partido con una ventaja entre EXPLORE_MIN_EV y min_ev;
    - «principal» / «alternativa»: hándicap o total del partido (línea principal o no) con ventaja ≥ min_ev;
    - «futbol»: el 1X2 del fútbol con el pago anticipado, con ventaja ≥ min_ev (de EXPLORE_MIN_EV a min_ev solo se
      apunta en el registro de señales)."""
    sig = signal_type(row, rules)
    if sig is None:
        return None
    kind, ev_m = sig
    if kind == "ganador":
        return kind if ev_m < rules.min_ev else None
    return kind if ev_m >= rules.min_ev else None


_EXPLORE_REASON = {
    "ganador": "Betfair ve {ev} en el Ganador, menos del {min} de las ganadoras: apuesta de prueba con el mínimo",
    "principal": "Betfair ve {ev} en la línea principal, un mercado aún sin validar: apuesta de prueba con el mínimo",
    "alternativa": "Betfair ve {ev} en una línea alternativa, donde mueve poco dinero: apuesta de prueba con el mínimo",
    FOOTBALL: "Betfair ve {ev} contando el pago anticipado de bet365 (dos goles de ventaja): apuesta de prueba con el "
              "mínimo",
}


def verdict(row: pd.Series, grade: str, rules: Rules) -> tuple[str, str]:
    """(veredicto, motivo en una frase) para la página. «ganadora» ⇔ nota A/B ⇔ cumple la regla validada;
    «explorar» ⇔ `explore_type` (necesita `linea_principal`, que pone `grade_frame`)."""
    ev_m = market_ev(row)
    sharp = sharp_reference(row)
    pm = row.get("p_modelo")
    ev_model = None
    if pm is not None and pd.notna(pm):
        push, extra = float(row.get("p_push") or 0.0), float(row.get("p_extra") or 0.0)
        ev_model = expected_value(float(pm) + extra, push, float(row["cuota"]))
    if grade in ("A", "B"):
        return "ganadora", (f"Betfair ve una ventaja de {ev_m:+.1%} en el Ganador: cumple la regla validada"
                            if ev_m is not None else "Cumple la regla validada")
    if (kind := explore_type(row, rules)) is not None:
        return "explorar", _EXPLORE_REASON[kind].format(ev=f"{ev_m:+.1%}", min=f"{rules.min_ev:.0%}")
    if sharp and ev_m is not None and ev_m >= rules.min_ev:
        if not validated_market(row) and not is_football(row):
            return "sin_validar", (f"Betfair ve {ev_m:+.1%}, pero en este mercado la regla no está probada "
                                   "(solo vale en el Ganador)")
        return "descartada", f"Betfair ve {ev_m:+.1%}, pero falla un filtro de seguridad (cuota o discrepancia)"
    if ev_m is not None and ev_m > 0:
        return "poca_ventaja", f"El mercado ve {ev_m:+.1%}, menos del mínimo del {rules.min_ev:.0%}: el ruido se lo come"
    if ev_model is not None and ev_model >= MODEL_MIN_EDGE:
        return "solo_modelo", (f"Solo el modelo ve {ev_model:+.1%}; el mercado "
                               + ("no da precio" if ev_m is None else f"{ev_m:+.1%}")
                               + ". En el backtest, eso pierde")
    return "sin_valor", ("El mercado no ve ventaja" + (f" ({ev_m:+.1%})" if ev_m is not None else "")
                         + ": bet365 paga menos de lo que vale")


def grade_frame(df: pd.DataFrame, rules: Rules) -> pd.DataFrame:
    out = df.copy()
    res = [assess(r, rules) for _, r in out.iterrows()]
    out["score"] = [r[0] for r in res]
    out["nota"] = [r[1] for r in res]
    out["a_favor"] = [" | ".join(r[2]) for r in res]
    out["en_contra"] = [" | ".join(r[3]) for r in res]
    out["linea_principal"] = main_lines(out)
    ver = [verdict(r, g, rules) for (_, r), g in zip(out.iterrows(), out["nota"])]
    out["veredicto"] = [v[0] for v in ver]
    out["motivo"] = [v[1] for v in ver]
    out["ev_mercado"] = [market_ev(r) for _, r in out.iterrows()]
    out["explorar_tipo"] = [explore_type(r, rules) if v == "explorar" else None
                            for (_, r), v in zip(out.iterrows(), out["veredicto"])]
    return out


# ----------------------------------------------------------------- plan del día
def _family(row: pd.Series) -> str:
    """Grupo de correlación dentro de un partido: misma familia = apuestas que ganan o pierden juntas."""
    info = _info(row)
    kind = info["kind"]
    if kind.startswith("player"):
        return f"jugador:{info.get('player_id')}"
    if kind in ("moneyline", "1x2", "spread"):
        return "lado"
    if kind in ("total", "team_total", "oddeven"):
        return "puntos"
    return f"otro:{row['mercado']}"


def stake_to_bet(kelly_stake: float, rules: Rules) -> tuple[float | None, bool]:
    """(importe, redondeado). Kelly fraccionado; si no llega al mínimo de la casa pero el mínimo no pasa del Kelly
    completo, se apuesta el mínimo (sigue siendo una apuesta de crecimiento positivo: Kelly es óptimo hasta 1× y
    pierde dinero esperado en logaritmo solo por encima de 2×). Si ni el Kelly completo llega, no se apuesta."""
    if not kelly_stake or kelly_stake <= 0 or pd.isna(kelly_stake):
        return None, False
    if kelly_stake >= rules.min_stake:
        return round(float(kelly_stake), 2), False
    full = kelly_stake / rules.kelly_fraction if rules.kelly_fraction > 0 else 0.0
    if full >= rules.min_stake:
        return rules.min_stake, True
    return None, False


def plan_candidates(graded: pd.DataFrame, rules: Rules, allowed: tuple[str, ...] = ("A", "B")) -> list:
    """Índices de las ganadoras que entran en el plan, sin mirar el importe: las mejores (nota, puntuación, EV) con
    una sola apuesta por familia en cada partido y como mucho `max_per_game` por partido y `max_picks` en total."""
    order = {g: i for i, g in enumerate(GRADES)}
    cand = graded[graded["nota"].isin(allowed) & (graded["stake"] > 0)].copy()
    cand["_o"] = cand["nota"].map(order)
    cand = cand.sort_values(["_o", "score", "EV"], ascending=[True, False, False])
    taken, families, per_game = [], set(), Counter()
    for idx, r in cand.iterrows():
        fam = (r["partido"], _family(r))
        # Misma familia en un partido = ganan o pierden juntas; tope de apuestas por partido
        if fam in families or per_game[r["partido"]] >= rules.max_per_game:
            continue
        families.add(fam)
        per_game[r["partido"]] += 1
        taken.append(idx)
        if len(taken) == rules.max_picks:
            break
    return taken


def explore_candidates(graded: pd.DataFrame, rules: Rules, taken: list | None = None,
                       limit: int = MAX_EXPLORE, football_limit: int = MAX_EXPLORE_FUTBOL) -> list:
    """Índices de las apuestas de prueba del día: veredicto «explorar», primero el Ganador, después la línea
    principal y al final las alternativas (y dentro, más ventaja primero). Una por familia y partido, sin repetir la
    familia de una ganadora del plan (`taken`), como mucho `max_per_game` entre las dos por partido, `limit` de la
    NBA y `football_limit` de fútbol. Todas con el importe mínimo."""
    if graded.empty or "veredicto" not in graded:
        return []
    families, per_game = set(), Counter()
    for idx in taken or []:
        r = graded.loc[idx]
        families.add((r["partido"], _family(r)))
        per_game[r["partido"]] += 1
    cand = graded[graded["veredicto"].eq("explorar")].copy()
    if cand.empty:
        return []
    order = {t: i for i, t in enumerate(EXPLORE_TYPES)}
    cand["_t"] = cand["explorar_tipo"].map(order).fillna(len(order))
    cand = cand.sort_values(["_t", "ev_mercado"], ascending=[True, False])
    picked, count = [], Counter()
    caps = {"nba": limit, FOOTBALL: football_limit}
    for idx, r in cand.iterrows():
        group = FOOTBALL if r["explorar_tipo"] == FOOTBALL else "nba"
        fam = (r["partido"], _family(r))
        if count[group] >= caps[group] or fam in families or per_game[r["partido"]] >= rules.max_per_game:
            continue
        families.add(fam)
        per_game[r["partido"]] += 1
        picked.append(idx)
        count[group] += 1
        if all(count[g] >= c for g, c in caps.items()):
            break
    return picked


def daily_plan(graded: pd.DataFrame, rules: Rules, bank: dict, allowed: tuple[str, ...]) -> pd.DataFrame:
    """Plan del día para la banca de `bank`: las ganadoras de `plan_candidates` con su importe (`stake_to_bet`) y
    sin superar el dinero disponible. `stake_kelly` guarda el Kelly sin redondear, que la página reescala a la banca
    real del navegador. En la nube `bank` es la banca nominal ({"actual": INITIAL_BANKROLL, "en_juego": 0})."""
    plan = graded.loc[plan_candidates(graded, rules, allowed)].copy()
    plan["stake_kelly"] = plan["stake"]
    bets = [stake_to_bet(k, rules) for k in plan["stake_kelly"]]
    plan["stake"] = [b[0] for b in bets]
    plan["redondeada"] = [b[1] for b in bets]
    plan = plan[plan["stake"].notna()].copy()
    budget = max(0.0, bank["actual"] * rules.max_exposure - bank["en_juego"])
    total = float(plan["stake"].sum())
    if total > budget > 0:  # Kelly de apuestas simultáneas: no se puede apostar más de lo que hay
        plan["stake"] = (plan["stake"] * budget / total).round(2)
        plan = plan[plan["stake"] >= rules.min_stake]
    elif budget <= 0:
        plan = plan.iloc[0:0]
    plan["stake"] = plan["stake"].astype(float).round(2)
    plan["ganancia_esperada"] = (plan["stake"] * plan["EV"]).round(2)
    return plan
