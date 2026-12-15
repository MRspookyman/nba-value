"""Selección de apuestas: veredicto («ganadora» o no), nota A/B/C con motivos a favor y en contra y plan del día.

El plan se calcula sobre la banca nominal; la página da el stake en % de la banca y en euros con 100 €."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass

import pandas as pd

from .probability import expected_value
from .value import LOCAL_TZ

GRADES = ("A", "B", "C", "X")  # X = descartada

# La regla validada (ESTUDIO.md): apostar en bet365 cuando Betfair Exchange, por sí solo, ve al menos MIN_EV de
# ventaja en el GANADOR del partido. El backtest solo descargó Betfair para ese mercado; hándicaps, totales, líneas
# alternativas, props y cuartos no se han probado y en Betfair tienen poco dinero, así que no pasan de nota C.
VALIDATED_KINDS = ("moneyline",)
SHARP_REFS = ("betfair-ex",)

# Veredicto que ve el usuario en la página. «ganadora» = cumple la regla validada: deja beneficio a la larga
# según la evidencia disponible, no que vaya a ganar esa noche. «explorar» = apuesta de prueba con el importe
# mínimo para medir un tipo de apuesta que aún no tiene pruebas (ver EXPLORE_*).
VERDICTS = ("ganadora", "explorar", "sin_validar", "poca_ventaja", "descartada", "sin_valor")

# De prueba («explorar»): la misma lógica de las ganadoras (Betfair sin margen frente a bet365, con sus filtros de cuota y
# discrepancia) donde aún no hay pruebas: el Ganador con menos ventaja que el mínimo y la línea principal de hándicap y
# de puntos. Se apuesta el mínimo; el CLV de cada tipo (registro de señales) decide si pasa a ganadora. Las líneas
# alternativas ya no se apuestan (14/12/2026): en el registro de señales pierden frente al cierre (CLV −2,5 % en 43
# señales) y el registro las sigue midiendo igual sin apostarlas.
EXPLORE_MIN_EV = 0.01  # Ganador: de +1 % hasta el mínimo de las ganadoras
EXPLORE_KINDS = ("spread", "total")  # hándicap y puntos totales del partido, con EV ≥ min_ev
# Fútbol (futbol_diario): el 1X2 de las ligas del informe con el pago anticipado de bet365, con EV ≥ EXPLORE_MIN_EV.
# Es ganadora con EV ≥ min_ev donde cumple `football_rule` (liga «fuerte» y cuota ≥ FOOTBALL_MIN_ODDS); si no, de
# prueba. Desde el 16/12/2026 también la de EXPLORE_MIN_EV a min_ev: en el backtest de fútbol (Betfair 2024-26) ese
# tramo gana al cierre (FOOTBALL_BAND_CLV, unas 10 apuestas por semana) y en el registro de señales también (+4,1 % en
# sus 8 señales el 15/12).
FOOTBALL = "futbol"
FOOTBALL_BAND_CLV = 0.015  # CLV del tramo de 1 a 3 % con Betfair y la oferta: +1,5 % [+1,0; +2,0] (ESTUDIO.md)
EXPLORE_TYPES = ("ganador", "principal", FOOTBALL)  # por orden de preferencia
MAX_EXPLORE = 4  # apuestas de prueba de la NBA al día (de inicio, hora de España) como mucho, contando las ejecuciones
MAX_EXPLORE_FUTBOL = 6  # y de fútbol, aparte (4 hasta el 16/12/2026: se juntan en el fin de semana)
MAIN_KINDS = ("spread", "total")

# Fútbol por liga (estudio de fútbol, ESTUDIO.md): CLV al cierre de la regla con el pago anticipado (ventaja ≥ 3 %)
# con Betfair (2024/25 a 2026/27) y con Pinnacle (2019/20 a 2025/26). «fuerte»: con las dos referencias el intervalo
# del 95 % queda por encima de 0 y ninguna temporada sale negativa; ahí la regla es ganadora. En la Serie A también
# gana al cierre, pero menos, con Betfair el intervalo toca el 0 y con Pinnacle la última temporada sale negativa: se
# queda en prueba. El factor campo, la forma, la tabla y el momento de la temporada ya están en el cierre (residuo ≈ 0)
# y no cambian el CLV de la regla: son contexto, no filtro. La Championship (14/12/2026): +4,4 % [+2,6; +6,2] con
# Betfair y +4,5 % [+3,8; +5,1] con Pinnacle, positiva en todas las temporadas y con tanto dinero en Betfair como las
# grandes. La Segunda División también tiene la oferta, pero con Betfair no gana al cierre (+0,8 % [−0,8; +2,5]) y el
# 43 % de sus partidos tienen poco dinero en la bolsa: no entra.
FOOTBALL_LEAGUES = {
    "Premier League": {"betfair": 0.051, "pinnacle": 0.039, "fuerte": True},
    "LaLiga": {"betfair": 0.029, "pinnacle": 0.026, "fuerte": True},
    "Bundesliga": {"betfair": 0.039, "pinnacle": 0.048, "fuerte": True},
    "Ligue 1": {"betfair": 0.043, "pinnacle": 0.039, "fuerte": True},
    "Championship": {"betfair": 0.044, "pinnacle": 0.045, "fuerte": True},
    "Serie A": {"betfair": 0.016, "pinnacle": 0.025, "fuerte": False},
}
FOOTBALL_MIN_ODDS = 2.50  # por debajo, con Betfair el CLV es ≈ 0 (20 casos en el backtest): no pasa de prueba
# Dinero en Betfair: el margen del mercado en la bolsa (suma de 1/cuota − 1) mide lo separados que están los precios de
# compra y venta; cuanto menos dinero, más margen. En el estudio de fútbol (4.370 partidos), con un margen de 4 % o más
# Betfair acierta mucho menos que Pinnacle (log loss +0,078, IC +0,036 a +0,120) y la regla apenas gana al cierre
# (+1,4 %, IC −1,0 % a +3,8 %, 57 apuestas); con menos, acierta como Pinnacle y la regla gana +3,4 % a +4,3 %. Con ese
# margen la apuesta no pasa de prueba (fútbol) ni es «aceptable». En la NBA se aplica igual a los mercados de dos
# resultados, por analogía (el historial gratuito de Betfair solo trae el Ganador y sin libro de órdenes).
BF_MAX_MARGIN = 0.04

# Nivel que ve el usuario, la misma escala en los dos deportes (los criterios de cada uno, en `level`):
# recomendada = cumple la regla validada (ganadora); prueba = apuesta de medida con el mínimo (explorar);
# aceptable = precio justo según Betfair, sin ventaja demostrada: si se apuesta por gusto, es lo menos malo;
# no_apostar = el resto (bet365 cobra de más, falta el precio de Betfair o falla un filtro de seguridad).
LEVELS = ("recomendada", "prueba", "aceptable", "no_apostar")
FAIR_EV = -0.02  # «aceptable»: según Betfair, a la larga se pierden como mucho 2 céntimos por euro


@dataclass(frozen=True)
class Rules:
    min_ev: float
    max_odds: float
    kelly_fraction: float
    min_stake: float
    max_picks: int
    max_exposure: float  # fracción de la banca que puede estar en juego a la vez
    min_odds: float = 1.30
    max_gap: float = 0.12  # discrepancia máxima tolerable entre Betfair y bet365 sin margen (puntos de probabilidad)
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


def in_league(name) -> str:
    """«en la Premier League», «en la Serie A»; «en LaLiga» (el nombre ya lleva el artículo)."""
    name = str(name or "").strip()
    if not name:
        return "en la liga"
    return f"en {name}" if name.startswith("La") else f"en la {name}"


def bf_margin(row: pd.Series) -> float | None:
    """Margen del mercado en Betfair (suma de 1/cuota − 1): el 1X2 del fútbol (`suma_ref`) o un mercado de dos
    resultados (`cuota_ref` y `cuota_ref_otra`); None si no se sabe."""
    s = row.get("suma_ref")
    if s is not None and pd.notna(s) and float(s) > 0:
        return float(s) - 1
    a, b = row.get("cuota_ref"), row.get("cuota_ref_otra")
    if a is not None and b is not None and pd.notna(a) and pd.notna(b) and float(a) > 1 and float(b) > 1:
        return 1 / float(a) + 1 / float(b) - 1
    return None


def thin_betfair(row: pd.Series) -> float | None:
    """El margen de Betfair si es de BF_MAX_MARGIN o más (poco dinero en la bolsa: su precio es menos fiable)."""
    m = bf_margin(row)
    return m if m is not None and m >= BF_MAX_MARGIN - 1e-9 else None


def _thin_text(m: float) -> str:
    return (f"Betfair cobra un {m:.1%} de margen en este mercado: hay poco dinero y su precio es menos fiable (en el "
            f"estudio de fútbol, con un {BF_MAX_MARGIN:.0%} o más acierta mucho menos que Pinnacle y la regla apenas "
            "gana al cierre)")


def football_rule(row: pd.Series) -> tuple[bool, str]:
    """(cumple, por qué): el 1X2 del fútbol es ganadora con el pago anticipado, en una liga «fuerte» de
    FOOTBALL_LEAGUES, con cuota de FOOTBALL_MIN_ODDS o más y con dinero en Betfair (margen menor que BF_MAX_MARGIN; el
    resto de filtros, como en la NBA, en `assess`)."""
    name = str(row.get("liga") or "")
    lg = FOOTBALL_LEAGUES.get(name)
    where = f"Fútbol, {name}" if name else "Fútbol"
    if _info(row).get("kind") != "1x2":
        return False, f"{where}: solo se ha probado el resultado final (1X2)"
    if float(row.get("p_extra") or 0.0) <= 0:
        return False, (f"{where}: sin el pago anticipado de bet365 la regla no gana (en el backtest, la cuota sale "
                       "un 4 % peor que el cierre)")
    if lg is None:
        return False, f"{where}: liga sin backtest"
    clv = f"CLV {lg['betfair']:+.1%} con Betfair (2024-26) y {lg['pinnacle']:+.1%} con Pinnacle (2019-26)"
    if not lg["fuerte"]:
        return False, (f"{where}: en el backtest la regla con el pago anticipado gana al cierre menos que en las "
                       f"otras ligas ({clv}) y no todas las temporadas; se mide con el mínimo")
    if float(row["cuota"]) < FOOTBALL_MIN_ODDS:
        return False, (f"{where}: con cuota por debajo de {FOOTBALL_MIN_ODDS:.2f} el backtest casi no tiene casos y "
                       "con Betfair el CLV sale ≈ 0; se mide con el mínimo")
    if (m := thin_betfair(row)) is not None:
        return False, f"{where}: {_thin_text(m)}; se mide con el mínimo"
    return True, f"{where}: en el backtest la regla con el pago anticipado gana al cierre en esta liga ({clv})"


def sharp_reference(row: pd.Series) -> bool:
    """La probabilidad de mercado viene de Betfair Exchange (no de Kalshi/Polymarket ni de la propia bet365)."""
    check = row.get("ref_fiable") if isinstance(row.get("ref_fiable"), str) and row.get("ref_fiable") else "sharp"
    ref = str(row.get("casa_ref") or "")
    return check == "sharp" and (not ref or ref.split("+", 1)[0] in SHARP_REFS) and pd.notna(row.get("p_ref"))


def market_ev(row: pd.Series) -> float | None:
    """EV con la probabilidad de la referencia (más la oferta +20 si aplica)."""
    pr = row.get("p_ref")
    if pr is None or pd.isna(pr):
        return None
    push = float(row.get("p_push") or 0.0)
    extra = float(row.get("p_extra") or 0.0)
    return round(expected_value(float(pr) * (1 - push) + extra, push, float(row["cuota"])), 6)


# ----------------------------------------------------------------- evaluación
def assess(row: pd.Series, rules: Rules) -> tuple[int, str, list[str], list[str]]:
    """Puntuación 0-100, nota y motivos. Una sola condición eliminatoria pone la nota X.

    La única regla con CLV positivo en los backtests (`backtest-cuotas` y ESTUDIO.md) es apostar cuando Betfair
    Exchange ve valor en el ganador de bet365. Por eso la nota A/B es exactamente esa regla (`validated_market`,
    Betfair con EV ≥ MIN_EV, sin discrepancias ni cuotas fuera de rango) y la puntuación solo ordena: las dudas de
    lesiones o una cuota alta bajan de A a B, pero no quitan la ventaja medida. El resto no pasa de C (no entra en el
    plan)."""
    pros: list[str] = []
    cons: list[str] = []
    fatal = False
    score = 0.0
    price, ev, p = float(row["cuota"]), float(row["EV"]), float(row["p"])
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
    if pd.notna(row.get("p_ref")):
        if check == "sharp":
            score += 30
            pros.append(f"Hay mercado sharp ({ref}) que respalda la probabilidad")
        else:
            score += 8
            rule_ok = False
            cons.append(f"{ref} tiene poca liquidez y su ventaja frente a bet365 no está validada en ningún backtest: "
                        "como mucho nota C")
    else:
        rule_ok = False
        cons.append("Sin precio de mercado de referencia")
        fatal = True

    if is_football(row):
        ok, why = football_rule(row)
        if ok:
            pros.append(why)
        else:
            rule_ok = False
            cons.append(why + ". Como mucho nota C")
    elif not validated_market(row):
        rule_ok = False
        cons.append("Mercado sin validar: la ventaja de Betfair solo se ha medido en el Ganador del partido; en "
                    "hándicaps, totales y líneas alternativas Betfair tiene poco dinero. Como mucho nota C")
    elif sharp_reference(row) and (m := thin_betfair(row)) is not None:
        rule_ok = False
        cons.append(_thin_text(m) + ". Como mucho nota C")

    pr, pc = row.get("p_ref"), row.get("p_casa")
    if pd.notna(pr):
        ev_ref = expected_value(float(pr) * (1 - push) + extra, push, price)
        if ev_ref >= rules.min_ev:
            score += 15
            pros.append(f"{ref} ve valor en la cuota de bet365: EV {ev_ref:+.1%}")
        else:
            rule_ok = False
            cons.append(f"{ref} ({float(pr):.1%}) solo da EV {ev_ref:+.1%} frente a bet365, menos del mínimo "
                        f"({rules.min_ev:.0%}). Como mucho nota C")
        if pd.notna(pc) and abs(float(pr) - float(pc)) > rules.max_gap:
            cons.append(f"{ref} ({float(pr):.0%}) y bet365 sin margen ({float(pc):.0%}) discrepan más de "
                        f"{rules.max_gap * 100:.0f} puntos: precio erróneo o retirado")
            fatal = True
    if extra > 0:
        pros.append(f"Pago anticipado de bet365: cobras también si se pone dos goles por delante y no gana "
                    f"(+{extra * price:.1%} de EV)" if is_football(row)
                    else f"Oferta +20 de bet365: cobras también si va 20 arriba y pierde (+{extra * price:.1%} de EV)")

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
    if info.get("period", "game") != "game":
        score -= 5
        cons.append("Mercado de cuarto o mitad: Betfair apenas mueve dinero en él")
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
    Ganador, el hándicap o los puntos totales del partido (o en el 1 o el 2 del fútbol con el pago anticipado de
    bet365: el empate y las cuotas sin la oferta no, porque en el backtest sin ella la regla pierde), y pasa los
    filtros de seguridad de las ganadoras (cuota en rango y Betfair y bet365 sin margen a menos de max_gap). Tipo:
    «ganador», «principal» (la línea más cercana al 50 %, `linea_principal`), «alternativa» o «futbol». Si no, None.
    Es lo que apunta el registro de señales (`signals`) y de donde salen las apuestas de prueba (`explore_type`)."""
    ev_m = market_ev(row)
    if ev_m is None or ev_m < EXPLORE_MIN_EV or not sharp_reference(row):
        return None
    price = float(row["cuota"])
    if not rules.min_odds <= price <= rules.max_odds:
        return None
    pr, pc = float(row["p_ref"]), row.get("p_casa")
    if pc is not None and pd.notna(pc) and abs(pr - float(pc)) > rules.max_gap:
        return None
    info = _info(row)
    if info.get("period", "game") != "game":
        return None
    if is_football(row):
        offer = float(row.get("p_extra") or 0.0) > 0
        return (FOOTBALL, ev_m) if info.get("kind") == "1x2" and offer else None
    if validated_market(row):
        return "ganador", ev_m
    if info.get("kind") in EXPLORE_KINDS:
        return ("principal" if bool(row.get("linea_principal")) else "alternativa"), ev_m
    return None


def explore_type(row: pd.Series, rules: Rules) -> str | None:
    """Tipo de apuesta de prueba (EXPLORE_TYPES) o None: una señal (`signal_type`) que no es ganadora.
    - «ganador»: el Ganador del partido con una ventaja entre EXPLORE_MIN_EV y min_ev;
    - «principal» / «alternativa»: hándicap o total del partido (línea principal o no) con ventaja ≥ min_ev;
    - «futbol»: el 1X2 del fútbol con el pago anticipado, con ventaja ≥ EXPLORE_MIN_EV, que no es ganadora (de
      EXPLORE_MIN_EV a min_ev, o con más ventaja si falla `football_rule`).
    En la NBA, con poco dinero en Betfair (`thin_betfair`) no hay prueba: su precio no basta para medir nada y queda en
    «No apostar»; el registro de señales la apunta igual, con su margen. En el fútbol, ese caso es justo una prueba."""
    sig = signal_type(row, rules)
    if sig is None:
        return None
    kind, ev_m = sig
    if kind == "alternativa" or (kind != FOOTBALL and thin_betfair(row) is not None):
        return None
    if kind == "ganador":
        return kind if ev_m < rules.min_ev else None
    if kind == FOOTBALL:
        return kind
    return kind if ev_m >= rules.min_ev else None


_EXPLORE_REASON = {
    "ganador": "Betfair ve {ev} en el Ganador, menos del {min} de las ganadoras: apuesta de prueba con el mínimo",
    "principal": "Betfair ve {ev} en la línea principal, un mercado aún sin validar: apuesta de prueba con el mínimo",
    FOOTBALL: "Betfair ve {ev} contando el pago anticipado de bet365 (dos goles de ventaja): apuesta de prueba con el "
              "mínimo",
}


def verdict(row: pd.Series, grade: str, rules: Rules) -> tuple[str, str]:
    """(veredicto, motivo en una frase) para la página. «ganadora» ⇔ nota A/B ⇔ cumple la regla validada;
    «explorar» ⇔ `explore_type` (necesita `linea_principal`, que pone `grade_frame`)."""
    ev_m = market_ev(row)
    sharp = sharp_reference(row)
    if grade in ("A", "B"):
        if is_football(row) and ev_m is not None:
            return "ganadora", (f"Betfair ve una ventaja de {ev_m:+.1%} contando el pago anticipado, "
                                f"{in_league(row.get('liga'))}: cumple la regla del backtest")
        return "ganadora", (f"Betfair ve una ventaja de {ev_m:+.1%} en el Ganador: cumple la regla validada"
                            if ev_m is not None else "Cumple la regla validada")
    if (kind := explore_type(row, rules)) is not None:
        reason = _EXPLORE_REASON[kind].format(ev=f"{ev_m:+.1%}", min=f"{rules.min_ev:.0%}")
        if kind == FOOTBALL:
            why = (f"no llega al {rules.min_ev:.0%} de las recomendadas (en el backtest, las de "
                   f"{EXPLORE_MIN_EV:.0%} a {rules.min_ev:.0%} ganan al cierre un {FOOTBALL_BAND_CLV:+.1%})"
                   if ev_m < rules.min_ev else football_rule(row)[1].split(': ', 1)[-1])
            reason += f". Por qué no es ganadora: {why}"
        return "explorar", reason
    if sharp and ev_m is not None and ev_m >= rules.min_ev:
        if (m := thin_betfair(row)) is not None:
            return "descartada", f"Betfair ve {ev_m:+.1%}, pero con poco dinero detrás (margen {m:.1%}): no es fiable"
        if is_football(row) and float(row.get("p_extra") or 0.0) <= 0:  # el empate o sin la oferta
            return "sin_validar", f"Betfair ve {ev_m:+.1%}, pero {football_rule(row)[1].split(': ', 1)[-1]}"
        if (signal_type(row, rules) or ("",))[0] == "alternativa":
            return "sin_validar", (f"Betfair ve {ev_m:+.1%} en una línea alternativa, donde mueve poco dinero: en el "
                                   "registro de señales estas líneas pierden frente al cierre. Solo se apunta")
        if not validated_market(row) and not is_football(row):
            return "sin_validar", (f"Betfair ve {ev_m:+.1%}, pero en este mercado la regla no está probada "
                                   "(solo vale en el Ganador)")
        return "descartada", f"Betfair ve {ev_m:+.1%}, pero falla un filtro de seguridad (cuota o discrepancia)"
    if ev_m is not None and ev_m > 0:
        return "poca_ventaja", f"El mercado ve {ev_m:+.1%}, menos del mínimo del {rules.min_ev:.0%}: el ruido se lo come"
    return "sin_valor", ("El mercado no ve ventaja" + (f" ({ev_m:+.1%})" if ev_m is not None else "")
                         + ": bet365 paga menos de lo que vale")


def level(row: pd.Series, verdict_name: str, rules: Rules) -> tuple[str, str]:
    """(nivel de LEVELS, por qué en una frase). Recomendada = ganadora y prueba = explorar. Del resto, «aceptable» si
    Betfair da precio en un mercado donde mueve dinero (el Ganador, el 1X2 del fútbol o la línea principal de hándicap
    y puntos, con un margen en la bolsa menor que BF_MAX_MARGIN), la apuesta pasa los filtros de seguridad y, según
    Betfair, pierde como mucho FAIR_EV por euro; si no, «no_apostar». Las lesiones, el factor campo, el descanso y la forma no cambian el nivel: el precio de Betfair ya
    los recoge (en los estudios de la NBA y del fútbol el cierre los incluye) y la página los enseña como contexto."""
    if verdict_name == "ganadora":
        return "recomendada", "Cumple la regla validada: a la larga deja beneficio"
    if verdict_name == "explorar":
        return "prueba", "Apuesta de medida con el mínimo: aún no se sabe si este tipo gana a la larga"
    ev_m = market_ev(row)
    if ev_m is None or not sharp_reference(row):
        return "no_apostar", "Sin precio de Betfair no se puede saber si la cuota es buena"
    info = _info(row)
    main = (info.get("kind") in MAIN_KINDS and info.get("period", "game") == "game"
            and bool(row.get("linea_principal")))
    if not (validated_market(row) or (is_football(row) and info.get("kind") == "1x2") or main):
        return "no_apostar", "Mercado donde Betfair mueve poco dinero: su precio no dice si la cuota es justa"
    if (m := thin_betfair(row)) is not None:
        return "no_apostar", (f"Betfair tiene poco dinero en este mercado (margen {m:.1%}): su precio no dice si la "
                              "cuota es justa")
    price = float(row["cuota"])
    if not rules.min_odds <= price <= rules.max_odds:
        return "no_apostar", f"Cuota {price:.2f} fuera del rango {rules.min_odds:.2f}–{rules.max_odds:.0f}"
    pc = row.get("p_casa")
    if pc is not None and pd.notna(pc) and abs(float(row["p_ref"]) - float(pc)) > rules.max_gap:
        return "no_apostar", "Betfair y bet365 sin margen discrepan demasiado: precio erróneo o noticia"
    if ev_m < FAIR_EV:
        return "no_apostar", f"Según Betfair pierde {-ev_m:.1%} por euro a la larga: bet365 cobra demasiado margen"
    return "aceptable", (f"Precio justo según Betfair ({ev_m:+.1%}): sin ventaja demostrada; si apuestas por gusto, "
                         "es de lo menos malo")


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
    lv = [level(r, v, rules) for (_, r), v in zip(out.iterrows(), out["veredicto"])]
    out["nivel"] = [x[0] for x in lv]
    out["nivel_motivo"] = [x[1] for x in lv]
    return out


# ----------------------------------------------------------------- plan del día
def family_of(kind: str | None, mercado: str = "") -> str:
    """Grupo de correlación dentro de un partido: misma familia = apuestas que ganan o pierden juntas."""
    if kind in ("moneyline", "1x2", "spread"):
        return "lado"
    if kind in ("total", "team_total", "oddeven"):
        return "puntos"
    return f"otro:{mercado}"


def _family(row: pd.Series) -> str:
    return family_of(_info(row)["kind"], row["mercado"])


def local_day(ts) -> str:
    """Día (AAAA-MM-DD) de una hora UTC en la hora de España: el «día» de los topes de apuestas."""
    return pd.Timestamp(ts).tz_convert(LOCAL_TZ).strftime("%Y-%m-%d")


@dataclass(frozen=True)
class Placed:
    """Apuesta de la app apuntada en una ejecución anterior (`signals.placed`). Con las consultas por partido hay
    varias ejecuciones al día: sin contarlas, los topes por partido, por familia y por día solo valdrían dentro de
    cada una."""
    clave: str       # fixture_id|market_id|outcome_id
    partido: str
    familia: str
    grupo: str       # «nba» o FOOTBALL
    dia: str         # `local_day` del inicio
    categoria: str   # «recomendada» o «explorar»


class _Caps:
    """Lo ya elegido (antes y en esta ejecución), por clave: una apuesta que se vuelve a ver no cuenta dos veces."""

    def __init__(self, prior=()):
        self.fam, self.game, self.day = defaultdict(set), defaultdict(set), defaultdict(set)
        for p in prior:
            self.add(p.clave, p.partido, p.familia, p.grupo, p.dia, p.categoria)

    def add(self, key, game, fam, group, day, cat) -> None:
        self.fam[(game, fam)].add(key)
        self.game[game].add(key)
        self.day[(group, day, cat)].add(key)

    def blocked(self, key, game, fam, max_per_game: int) -> bool:
        """Otra apuesta de la misma familia en el partido, o ya hay `max_per_game` en él."""
        return bool(self.fam[(game, fam)] - {key}) or len(self.game[game] - {key}) >= max_per_game

    def count(self, groups, day, cat, key) -> int:
        return sum(len(self.day[(g, day, cat)] - {key}) for g in groups)


def _row_key(idx, r: pd.Series) -> str:
    ids = [r.get(c) for c in ("fixture_id", "market_id", "outcome_id")]
    return "|".join(str(x) for x in ids) if all(x is not None and pd.notna(x) for x in ids) else f"fila:{idx}"


def _row_day(r: pd.Series) -> str:
    start = r.get("inicio_utc")
    return local_day(pd.to_datetime(start, utc=True)) if start is not None and pd.notna(start) else ""


def _group(r: pd.Series) -> str:
    return FOOTBALL if is_football(r) else "nba"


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


def plan_candidates(graded: pd.DataFrame, rules: Rules, allowed: tuple[str, ...] = ("A", "B"),
                    prior=()) -> list:
    """Índices de las ganadoras que entran en el plan, sin mirar el importe: las mejores (nota, puntuación, EV) con
    una sola apuesta por familia en cada partido, como mucho `max_per_game` por partido y `max_picks` recomendadas al
    día, contando las de ejecuciones anteriores (`prior`, `Placed`)."""
    order = {g: i for i, g in enumerate(GRADES)}
    cand = graded[graded["nota"].isin(allowed) & (graded["stake"] > 0)].copy()
    cand["_o"] = cand["nota"].map(order)
    cand = cand.sort_values(["_o", "score", "EV"], ascending=[True, False, False])
    caps, taken = _Caps(prior), []
    for idx, r in cand.iterrows():
        key, game, fam, group, day = _row_key(idx, r), r["partido"], _family(r), _group(r), _row_day(r)
        # Misma familia en un partido = ganan o pierden juntas; tope de apuestas por partido y por día
        if caps.blocked(key, game, fam, rules.max_per_game) \
                or caps.count(("nba", FOOTBALL), day, "recomendada", key) >= rules.max_picks:
            continue
        caps.add(key, game, fam, group, day, "recomendada")
        taken.append(idx)
    return taken


def explore_candidates(graded: pd.DataFrame, rules: Rules, taken: list | None = None,
                       limit: int = MAX_EXPLORE, football_limit: int = MAX_EXPLORE_FUTBOL, prior=()) -> list:
    """Índices de las apuestas de prueba: veredicto «explorar», primero el Ganador, después la línea principal y al
    final el fútbol (y dentro, más ventaja primero). Una por familia y partido, sin repetir la familia de una ganadora
    del plan (`taken`), como mucho `max_per_game` entre las dos por partido y, cada día, `limit` de la NBA y
    `football_limit` de fútbol, contando las de ejecuciones anteriores (`prior`, `Placed`). Todas con el importe
    mínimo."""
    if graded.empty or "veredicto" not in graded:
        return []
    caps = _Caps(prior)
    for idx in taken or []:
        r = graded.loc[idx]
        caps.add(_row_key(idx, r), r["partido"], _family(r), _group(r), _row_day(r), "recomendada")
    cand = graded[graded["veredicto"].eq("explorar")].copy()
    if cand.empty:
        return []
    order = {t: i for i, t in enumerate(EXPLORE_TYPES)}
    cand["_t"] = cand["explorar_tipo"].map(order).fillna(len(order))
    cand = cand.sort_values(["_t", "ev_mercado"], ascending=[True, False])
    picked = []
    limits = {"nba": limit, FOOTBALL: football_limit}
    for idx, r in cand.iterrows():
        key, game, fam, group, day = _row_key(idx, r), r["partido"], _family(r), _group(r), _row_day(r)
        if caps.count((group,), day, "explorar", key) >= limits[group] or caps.blocked(key, game, fam,
                                                                                       rules.max_per_game):
            continue
        caps.add(key, game, fam, group, day, "explorar")
        picked.append(idx)
    return picked


def daily_plan(graded: pd.DataFrame, rules: Rules, bank: dict, allowed: tuple[str, ...]) -> pd.DataFrame:
    """Plan del día para la banca de `bank`: las ganadoras de `plan_candidates` con su importe (`stake_to_bet`) y
    sin superar el dinero disponible. `stake_kelly` guarda el Kelly sin redondear (la página lo da en % de la banca).
    En la nube `bank` es la banca nominal ({"actual": INITIAL_BANKROLL, "en_juego": 0})."""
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
