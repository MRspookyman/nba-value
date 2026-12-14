"""Nota de las selecciones y plan del día."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from nbavalue.selection import (FAIR_EV, Placed, Rules, assess, bf_margin, daily_plan, explore_candidates,
                                explore_type, grade_frame, level, local_day, plan_candidates, signal_type, stake_to_bet,
                                thin_betfair, verdict)

RULES = Rules(min_ev=0.03, max_odds=6.0, kelly_fraction=1.0, min_stake=0.10, max_picks=10, max_exposure=1.0)
WINNER = json.dumps({"kind": "moneyline", "period": "game"})
TOTAL = json.dumps({"kind": "total", "period": "game"})
SIDE = json.dumps({"kind": "spread", "period": "game"})
TEAM_TOTAL = json.dumps({"kind": "team_total", "period": "game"})
Q1 = json.dumps({"kind": "moneyline", "period": "q1"})


def pick(**kw):
    """Una cuota del Ganador valorada con Betfair. Como en la app, la probabilidad y el EV salen de la referencia (más
    la oferta +20 si se da `p_extra`), salvo que se den."""
    base = {"id": "aaa", "partido": "NYK @ CHA", "mercado": "Winner (incl. overtime)", "seleccion": "Charlotte Hornets",
            "cuota": 2.60, "p_ref": 0.40, "casa_ref": "betfair-ex", "aviso": "", "liquidacion": WINNER,
            "stake": 0.5}
    row = {**base, **kw}
    pr = row["p_ref"]
    row.setdefault("p", 0.40 if pr is None else pr)
    row.setdefault("EV", 0.04 if pr is None else (pr + row.get("p_extra", 0.0)) * row["cuota"] - 1)
    return pd.Series(row)


def test_sharp_backed_pick_gets_a_with_reasons():
    score, grade, pros, cons = assess(pick(), RULES)
    assert grade == "A" and score >= 60
    assert any("betfair-ex" in p for p in pros) and any("ve valor en la cuota" in p for p in pros)


@pytest.mark.parametrize("kw, reason", [
    ({"p_ref": None}, "Sin precio de mercado de referencia"),
    ({"p_ref": 0.39}, "por debajo del mínimo"),
    ({"cuota": 9.0}, "demasiada varianza"),
    ({"cuota": 1.2, "p_ref": 0.9}, "muy poco margen de error"),
])
def test_eliminatory_conditions_discard_with_reason(kw, reason):
    _, grade, _, cons = assess(pick(**kw), RULES)
    assert grade == "X" and any(reason in c for c in cons)


def test_doubts_and_no_market_value_lower_the_score():
    a = assess(pick(), RULES)[0]
    hurt = assess(pick(aviso="Duda: OG Anunoby (Day-To-Day)"), RULES)
    no_sharp = assess(pick(p_ref=0.36), RULES)  # 1/2.60 = 38 %: el sharp no ve valor
    assert abs(hurt[0] - (a - 15)) <= 1 and any("Anunoby" in c for c in hurt[3])
    assert no_sharp[0] < a and any("solo da EV" in c for c in no_sharp[3])


def test_sharp_value_with_push_counts_the_refund():
    # Línea entera: 45 % de ganar sin push y 10 % de push; a 2.30 el sharp ve EV = 0.45·0.9·2.30 + 0.10 − 1 > 0
    _, _, pros, _ = assess(pick(p_ref=0.45, p_push=0.10, cuota=2.30), RULES)
    assert any("ve valor en la cuota" in p for p in pros)


def test_plan_skips_correlated_and_tiny_stakes_and_caps_exposure():
    rows = pd.DataFrame([
        pick(id="t1", stake=3.0),                                              # ganador NYK@CHA
        pick(id="t2", mercado="Winner", EV=0.035, stake=2.0),                  # misma familia: correlada
        pick(id="s1", partido="BOS @ MIA", stake=4.0),
        pick(id="p1", partido="DEN @ GS", stake=0.05),                         # ni el Kelly completo llega al mínimo
        pick(id="o1", partido="OKC @ PHX", stake=6.0),
    ])
    graded = grade_frame(rows, RULES)
    bank = {"actual": 10.0, "en_juego": 0.0}
    plan = daily_plan(graded, RULES, bank, ("A",))
    assert set(plan["id"]) == {"t1", "s1", "o1"}
    assert plan["stake"].sum() == pytest.approx(10.0, abs=0.02)  # 13 € propuestos, escalados a la banca
    assert plan.set_index("id")["stake"]["o1"] == pytest.approx(6.0 * 10 / 13, abs=0.01)
    assert daily_plan(graded, RULES, {"actual": 10.0, "en_juego": 10.0}, ("A",)).empty


@pytest.mark.parametrize("check", ["confirmada", "sin contrastar"])
def test_thin_reference_never_reaches_the_plan(check):
    _, grade, _, cons = assess(pick(casa_ref="kalshi", ref_fiable=check), RULES)
    assert grade == "C" and any("no está validada" in c for c in cons)


def test_reference_far_from_bet365_is_discarded():
    # Betfair 40 % frente a bet365 sin margen 25 %: precio erróneo, no una ventaja
    _, grade, _, cons = assess(pick(p_casa=0.25), RULES)
    assert grade == "X" and any("precio erróneo" in c for c in cons)


def test_early_payout_value_counts_towards_the_reference_minimum():
    # Ganador a 3.00 con Betfair 33.8 %: EV +1.4 % sin la oferta (por debajo del mínimo), +6.4 % con ella (1.65 % de
    # ir +20 y perder)
    without = assess(pick(cuota=3.0, p_ref=0.338), RULES)
    with_offer = assess(pick(cuota=3.0, p_ref=0.338, p_extra=0.0165), RULES)
    assert without[1] == "X" and with_offer[1] in ("A", "B")
    assert any("Oferta +20" in p for p in with_offer[2])


# ---------------------------------------------------------------- solo el Ganador del partido está validado
@pytest.mark.parametrize("liq", [TOTAL, SIDE, TEAM_TOTAL, Q1])
def test_only_the_full_game_winner_can_be_a_or_b(liq):
    _, grade, _, cons = assess(pick(liquidacion=liq), RULES)
    assert grade == "C" and any("Mercado sin validar" in c for c in cons)


@pytest.mark.parametrize("kw, expected", [
    ({}, "ganadora"),
    ({"liquidacion": TOTAL, "linea_principal": True}, "explorar"),  # Betfair ve +4 % en el total: de prueba
    ({"liquidacion": TOTAL}, "sin_validar"),                    # ... en una línea alternativa: solo se apunta
    ({"liquidacion": TEAM_TOTAL}, "sin_validar"),               # ... en los puntos de un equipo: ni de prueba
    ({"liquidacion": Q1}, "sin_validar"),                       # ... en un cuarto
    ({"p_casa": 0.25}, "descartada"),                          # Betfair 40 % y bet365 25 %: precio erróneo
    ({"cuota": 7.0, "p_ref": 0.16, "p": 0.16}, "descartada"),  # cuota fuera de rango
    ({"p_ref": 0.39}, "explorar"),                             # Ganador +1,4 %: menos del mínimo, de prueba
    ({"p_ref": 0.387}, "poca_ventaja"),                        # +0,6 %: ni para probar
    ({"p_ref": 0.36}, "sin_valor"),                            # −6,4 %
    ({"p_ref": None}, "sin_valor"),                             # sin precio de referencia
])
def test_verdict(kw, expected):
    row = pick(**kw)
    grade = assess(row, RULES)[1]
    assert verdict(row, grade, RULES)[0] == expected
    assert (expected == "ganadora") == (grade in ("A", "B"))


def test_grade_frame_adds_verdict_reason_and_market_ev():
    g = grade_frame(pd.DataFrame([pick(), pick(id="b", liquidacion=TEAM_TOTAL), pick(id="c", liquidacion=TOTAL)]),
                    RULES)
    assert list(g["veredicto"]) == ["ganadora", "sin_validar", "sin_validar"]
    assert g["ev_mercado"].iloc[0] == pytest.approx(0.40 * 2.60 - 1)
    assert "solo vale en el Ganador" in g["motivo"].iloc[1]
    assert "línea alternativa" in g["motivo"].iloc[2] and "pierden frente al cierre" in g["motivo"].iloc[2]
    assert list(g["explorar_tipo"].fillna("-")) == ["-", "-", "-"]


# ---------------------------------------------------------------- nivel: recomendada, prueba, aceptable, no apostar
@pytest.mark.parametrize("kw, expected", [
    ({}, "recomendada"),                                        # ganadora
    ({"p_ref": 0.39}, "prueba"),                                # Ganador +1,4 %: de prueba
    ({"p_ref": 0.385}, "aceptable"),                            # +0,1 %: precio justo, sin ventaja
    ({"p_ref": 0.38}, "aceptable"),                             # −1,2 %: aún dentro de FAIR_EV
    ({"p_ref": 0.37}, "no_apostar"),                            # −3,8 %: bet365 cobra demasiado
    ({"p_ref": 0.385, "casa_ref": "kalshi"}, "no_apostar"),     # sin Betfair no se sabe
    ({"p_ref": 0.385, "liquidacion": TEAM_TOTAL}, "no_apostar"),  # puntos de un equipo: Betfair casi sin dinero
    ({"p_ref": 0.385, "liquidacion": Q1}, "no_apostar"),        # cuarto: igual
    ({"p_ref": 0.385, "p_casa": 0.20}, "no_apostar"),           # a 18 puntos de bet365: error o noticia
    ({"cuota": 7.0, "p_ref": 0.143, "p": 0.143}, "no_apostar"), # fuera de rango, aunque el precio sea justo
])
def test_level(kw, expected):
    row = pick(**kw)
    grade = assess(row, RULES)[1]
    assert level(row, verdict(row, grade, RULES)[0], RULES)[0] == expected


def test_little_money_in_betfair_keeps_a_pick_out_of_the_recommended_and_acceptable():
    # Betfair 2,50 / 1,66: margen 0,2 % (mucho dinero). 2,30 / 1,60: margen 6 % (poco): su precio no es fiable
    liquid = pick(cuota_ref=2.50, cuota_ref_otra=1.66)
    thin = pick(cuota_ref=2.30, cuota_ref_otra=1.60)
    assert bf_margin(liquid) == pytest.approx(1 / 2.5 + 1 / 1.66 - 1) and thin_betfair(liquid) is None
    assert thin_betfair(thin) == pytest.approx(1 / 2.3 + 1 / 1.6 - 1) and bf_margin(pick()) is None
    for row, grade, name, lv in ((liquid, "A", "ganadora", "recomendada"), (thin, "C", "descartada", "no_apostar")):
        g = assess(row, RULES)
        v = verdict(row, g[1], RULES)
        assert (g[1], v[0], level(row, v[0], RULES)[0]) == (grade, name, lv)
    assert any("Betfair cobra un 6.0% de margen" in c for c in assess(thin, RULES)[3])
    assert "poco dinero detrás (margen 6.0%)" in verdict(thin, "C", RULES)[1]
    fair = pick(cuota_ref=2.30, cuota_ref_otra=1.60, p_ref=0.385)                   # precio justo, pero sin dinero
    assert level(fair, verdict(fair, assess(fair, RULES)[1], RULES)[0], RULES)[0] == "no_apostar"


def test_little_money_in_betfair_also_keeps_an_nba_total_out_of_the_test_bets():
    # La línea principal de un total con ventaja según Betfair es una prueba... salvo que Betfair tenga poco dinero
    # (2,20 / 1,63: margen 6,8 %). Entonces, «No apostar», como en el Ganador; el registro de señales la apunta igual.
    kw = {"liquidacion": TOTAL, "seleccion": "Under 204.5", "cuota": 2.3, "p_ref": 0.46, "p_casa": 0.45}
    liquid = pick(id="l", partido="ORL @ PHI", market_id=10, cuota_ref=2.16, cuota_ref_otra=1.86, **kw)  # margen 0,1 %
    thin = pick(id="t", partido="ATL @ POR", market_id=10, cuota_ref=2.20, cuota_ref_otra=1.63, **kw)
    g = grade_frame(pd.DataFrame([liquid, thin]), RULES)
    assert list(g["linea_principal"]) == [True, True]
    assert list(g["veredicto"]) == ["explorar", "descartada"] and list(g["nivel"]) == ["prueba", "no_apostar"]
    assert "poco dinero detrás (margen 6.8%)" in g["motivo"].iloc[1]
    assert "Betfair tiene poco dinero en este mercado (margen 6.8%)" in g["nivel_motivo"].iloc[1]
    assert explore_type(g.iloc[1], RULES) is None
    assert signal_type(g.iloc[1], RULES) == ("principal", pytest.approx(0.058))  # el registro de señales la apunta


def test_only_the_main_line_of_a_total_can_be_acceptable():
    total = {"liquidacion": TOTAL, "p_ref": 0.48, "cuota": 2.08}  # −0,2 %: justa
    assert level(pick(**total, linea_principal=True), "sin_valor", RULES)[0] == "aceptable"
    assert level(pick(**total, linea_principal=False), "sin_valor", RULES)[0] == "no_apostar"
    g = grade_frame(pd.DataFrame([pick(), pick(id="b", p_ref=0.37)]), RULES)
    assert list(g["nivel"]) == ["recomendada", "no_apostar"]
    assert "pierde 3.8% por euro" in g["nivel_motivo"].iloc[1] and FAIR_EV == -0.02


def test_exploration_tells_the_main_line_from_the_alternatives():
    # Dos líneas de total del mismo partido: la principal es la más cercana al 50 % en bet365 sin margen
    main = pick(id="m", liquidacion=TOTAL, market_id=10, p_casa=0.49, seleccion="Over 220.5", cuota=2.1, p_ref=0.50)
    alt = pick(id="x", liquidacion=TOTAL, market_id=12, p_casa=0.30, seleccion="Over 230.5", cuota=3.5, p_ref=0.31)
    g = grade_frame(pd.DataFrame([main, alt]), RULES)
    assert list(g["linea_principal"]) == [True, False]
    # La alternativa ya no es apuesta de prueba (pierde al cierre en el registro), pero el registro la sigue apuntando
    assert list(g["explorar_tipo"].fillna("-")) == ["principal", "-"]
    assert signal_type(g.iloc[1], RULES)[0] == "alternativa" and g["veredicto"].iloc[1] == "sin_validar"


@pytest.mark.parametrize("kw", [
    {"p_casa": 0.25},                          # Betfair y bet365 sin margen a 15 puntos
    {"cuota": 7.0, "p_ref": 0.16, "p": 0.16},  # cuota fuera de rango
    {"casa_ref": "kalshi"},                    # sin precio de Betfair
])
def test_exploration_keeps_the_safety_filters(kw):
    assert explore_type(pick(liquidacion=TOTAL, **kw), RULES) is None


def test_exploration_picks_skip_the_winners_family_and_respect_the_limits():
    rows = [
        pick(id="w", market_id=1),                                                             # ganadora: CHA
        pick(id="s", market_id=2, liquidacion=SIDE, seleccion="Charlotte Hornets +3.5"),       # mismo lado: no
        pick(id="t", market_id=3, liquidacion=TOTAL, seleccion="Over 220.5", p_casa=0.49),     # otra familia: sí
        pick(id="g2", market_id=1, partido="DEN @ GS", p_ref=0.39),                            # Ganador +1,4 %
        pick(id="t2", market_id=4, partido="DEN @ GS", liquidacion=TOTAL, seleccion="Under 230.5", p_casa=0.30),
        pick(id="t3", market_id=5, partido="DEN @ GS", liquidacion=TOTAL, seleccion="Over 232.5", p_ref=0.45,
             p_casa=0.49),                                                                     # la línea principal
    ]
    g = grade_frame(pd.DataFrame(rows, index=[r["id"] for r in rows]), RULES)
    assert g.loc["w", "veredicto"] == "ganadora"
    # Primero el Ganador, después más ventaja; una por familia y como mucho dos por partido
    assert explore_candidates(g, RULES, taken=["w"]) == ["g2", "t3", "t"]
    assert explore_candidates(g, RULES, taken=["w"], limit=2) == ["g2", "t3"]
    assert explore_candidates(g.iloc[0:0], RULES) == []


def test_the_caps_count_the_bets_of_earlier_runs():
    """Con una consulta por partido hay varias ejecuciones al día: los topes cuentan las apuestas ya apuntadas."""
    start = "2026-12-15T01:00:00Z"
    ids = {"outcome_id": "o", "inicio_utc": start}
    rows = [pick(id="w", fixture_id="f1", market_id=1, **ids),                                    # ganadora: CHA
            pick(id="t", fixture_id="f1", market_id=3, liquidacion=TOTAL, seleccion="Over 220.5", p_casa=0.49, **ids),
            pick(id="g2", fixture_id="f2", market_id=1, partido="DEN @ GS", p_ref=0.39, **ids)]
    g = grade_frame(pd.DataFrame(rows, index=[r["id"] for r in rows]), RULES)
    day = local_day(pd.Timestamp(start))
    assert explore_candidates(g, RULES) == ["g2", "t"]
    four = [Placed(f"x{i}|1|o", f"G{i}", "lado", "nba", day, "explorar") for i in range(4)]
    assert explore_candidates(g, RULES, prior=four) == []                       # ya van 4 de prueba ese día
    assert explore_candidates(g, RULES, prior=[Placed(p.clave, p.partido, p.familia, p.grupo, "2026-12-13",
                                                      p.categoria) for p in four]) == ["g2", "t"]  # otro día
    assert explore_candidates(g, RULES, prior=[Placed("x|9|o", "DEN @ GS", "lado", "nba", day,
                                                      "explorar")]) == ["t"]    # ya hay un lado de DEN @ GS
    assert explore_candidates(g, RULES, prior=[Placed("f1|3|o", "NYK @ CHA", "puntos", "nba", day,
                                                      "explorar")]) == ["g2", "t"]  # la misma, vista otra vez
    # Recomendadas: otra apuesta del mismo lado ya apuntada bloquea; la misma, no
    assert plan_candidates(g, RULES, prior=[Placed("f1|2|o", "NYK @ CHA", "lado", "nba", day, "explorar")]) == []
    assert plan_candidates(g, RULES, prior=[Placed("f1|1|o", "NYK @ CHA", "lado", "nba", day, "explorar")]) == ["w"]


@pytest.mark.parametrize("kelly_stake, expected", [
    (0.25, (0.25, False)),
    (0.07, (0.10, True)),     # medio Kelly 0,07 €: el completo (0,14 €) cubre el mínimo de 0,10 €
    (0.04, (None, False)),    # ni el Kelly completo (0,08 €) llega
    (0.0, (None, False)),
    (float("nan"), (None, False)),
])
def test_stake_rounds_up_to_the_minimum_only_within_full_kelly(kelly_stake, expected):
    rules = Rules(min_ev=0.03, max_odds=5.0, kelly_fraction=0.5, min_stake=0.10, max_picks=5, max_exposure=1.0)
    assert stake_to_bet(kelly_stake, rules) == expected


def test_plan_keeps_small_winners_at_the_minimum_stake():
    rules = Rules(min_ev=0.03, max_odds=5.0, kelly_fraction=0.5, min_stake=0.10, max_picks=5, max_exposure=1.0)
    graded = grade_frame(pd.DataFrame([pick(stake=0.07)]), rules)
    plan = daily_plan(graded, rules, {"actual": 10.0, "en_juego": 0.0}, ("A", "B"))
    row = plan.iloc[0]
    assert row["stake"] == 0.10 and bool(row["redondeada"]) and row["stake_kelly"] == 0.07


def test_football_test_bets_are_only_home_or_away_with_the_early_payout():
    # bet365 2,0 / 3,9 / 4,0 frente a Betfair 1,98 / 3,6 / 4,6: el empate tiene más ventaja (+8,3 %) que el 1 con el
    # pago anticipado (+4,4 %), pero sin la oferta la regla no gana: la prueba es el 1, no el empate
    from nbavalue.futbol_diario import offer_extra
    from nbavalue.probability import devig
    book, exch = [2.0, 3.9, 4.0], [1.98, 3.6, 4.6]
    p_ref, p_book = devig(exch), devig(book)
    rows = []
    for i, side in enumerate("1X2"):
        extra = offer_extra(p_ref[i]) if side != "X" else 0.0
        info = {"kind": "1x2", "deporte": "futbol", "period": "game", "outcome": side}
        rows.append(pick(id=side, partido="Arsenal – Chelsea", seleccion=side, cuota=book[i], p_ref=p_ref[i],
                         p_casa=p_book[i], p_extra=extra, liga="Premier League", deporte="futbol",
                         suma_ref=sum(1 / x for x in exch), liquidacion=json.dumps(info)))
    g = grade_frame(pd.DataFrame(rows).set_index("id", drop=False), RULES)
    assert g.loc["X", "ev_mercado"] == pytest.approx(0.083, abs=1e-3) and g.loc["1", "ev_mercado"] > 0.03
    assert signal_type(g.loc["X"], RULES) is None and g.loc["X", "veredicto"] == "sin_validar"
    assert "sin el pago anticipado" in g.loc["X", "motivo"]
    assert (g.loc["1", "veredicto"], g.loc["1", "explorar_tipo"]) == ("explorar", "futbol")
    assert explore_candidates(g, RULES) == ["1"]
