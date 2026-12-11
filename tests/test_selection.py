"""Nota de las selecciones y plan del día."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from nbavalue.selection import Rules, assess, daily_plan, grade_frame, stake_to_bet, verdict

RULES = Rules(min_ev=0.03, max_odds=6.0, kelly_fraction=1.0, min_stake=0.10, max_picks=10, max_exposure=1.0)
WINNER = json.dumps({"kind": "moneyline", "period": "game"})
TOTAL = json.dumps({"kind": "total", "period": "game"})
SIDE = json.dumps({"kind": "spread", "period": "game"})
PROP = json.dumps({"kind": "player_ou", "player_id": 7})
Q1 = json.dumps({"kind": "moneyline", "period": "q1"})


def pick(**kw):
    base = {"id": "aaa", "partido": "NYK @ CHA", "mercado": "Winner (incl. overtime)", "seleccion": "Charlotte Hornets",
            "cuota": 2.60, "p": 0.42, "p_modelo": 0.50, "p_ref": 0.40, "EV": 0.09, "fuente": "modelo+ref",
            "casa_ref": "betfair-ex", "aviso": "", "liquidacion": WINNER, "stake": 0.5}
    return pd.Series({**base, **kw})


def test_sharp_backed_pick_gets_a_with_reasons():
    score, grade, pros, cons = assess(pick(), RULES)
    assert grade == "A" and score >= 60
    assert any("betfair-ex" in p for p in pros) and any("ya ve valor" in p for p in pros)


@pytest.mark.parametrize("kw, reason", [
    ({"fuente": "modelo", "p_ref": None}, "Solo modelo"),
    ({"EV": 0.01}, "por debajo del mínimo"),
    ({"cuota": 9.0}, "demasiada varianza"),
    ({"p_modelo": 0.70, "p_ref": 0.40}, "discrepan 30 puntos"),
])
def test_eliminatory_conditions_discard_with_reason(kw, reason):
    _, grade, _, cons = assess(pick(**kw), RULES)
    assert grade == "X" and any(reason in c for c in cons)


def test_doubts_and_model_only_value_lower_the_grade():
    a = assess(pick(), RULES)[0]
    hurt = assess(pick(aviso="Duda: OG Anunoby (Day-To-Day)"), RULES)
    no_sharp = assess(pick(p_ref=0.36), RULES)  # 1/2.60 = 38 %: el sharp no ve valor
    assert abs(hurt[0] - (a - 15)) <= 1 and any("Anunoby" in c for c in hurt[3])
    assert no_sharp[0] < a and any("solo da EV" in c for c in no_sharp[3])


@pytest.mark.parametrize("kw", [
    {"p_ref": 0.36},                                          # el valor lo pone solo el modelo
    {"fuente": "modelo+casa", "casa_ref": "bet365.es"},       # sin mercado sharp
])
def test_value_without_sharp_backing_never_reaches_the_plan(kw):
    score, grade, _, cons = assess(pick(EV=0.15, **kw), RULES)
    assert grade == "C" and any("Como mucho nota C" in c for c in cons)


def test_sharp_value_with_push_counts_the_refund():
    # Línea entera: 45 % de ganar sin push y 10 % de push; a 2.30 el sharp ve EV = 0.45·0.9·2.30 + 0.10 − 1 > 0
    _, _, pros, _ = assess(pick(p_ref=0.45, p_push=0.10, cuota=2.30), RULES)
    assert any("ya ve valor" in p for p in pros)


def test_plan_skips_correlated_and_tiny_stakes_and_caps_exposure():
    rows = pd.DataFrame([
        pick(id="t1", stake=3.0),                                              # ganador NYK@CHA
        pick(id="t2", mercado="Winner", EV=0.08, stake=2.0),                   # misma familia: correlada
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
    # Ganador a 3.00 con Betfair 33.8 %: EV +1.4 % sin la oferta (nota C), +6.4 % con ella (1.65 % de ir +20 y perder)
    base = dict(cuota=3.0, p=0.338, p_ref=0.338, p_modelo=None, EV=0.064)
    without = assess(pick(**base), RULES)
    with_offer = assess(pick(p_extra=0.0165, **base), RULES)
    assert without[1] == "C" and with_offer[1] in ("A", "B")
    assert any("Oferta +20" in p for p in with_offer[2])


# ---------------------------------------------------------------- solo el Ganador del partido está validado
@pytest.mark.parametrize("liq", [TOTAL, SIDE, PROP, Q1])
def test_only_the_full_game_winner_can_be_a_or_b(liq):
    _, grade, _, cons = assess(pick(liquidacion=liq), RULES)
    assert grade == "C" and any("Mercado sin validar" in c for c in cons)


@pytest.mark.parametrize("kw, expected", [
    ({}, "ganadora"),
    ({"liquidacion": TOTAL}, "sin_validar"),                    # Betfair ve +4 %, pero en un total
    ({"p_casa": 0.25}, "descartada"),                          # Betfair 40 % y bet365 25 %: precio erróneo
    ({"cuota": 7.0, "p_ref": 0.16, "p": 0.16}, "descartada"),  # cuota fuera de rango
    ({"p_ref": 0.39}, "poca_ventaja"),                         # +1,4 %: menos del mínimo
    ({"p_ref": 0.36, "p_modelo": 0.50}, "solo_modelo"),        # el mercado −6 %, el modelo +30 %
    ({"p_ref": 0.36, "p_modelo": 0.37}, "sin_valor"),
    ({"fuente": "modelo", "p_ref": None, "p_modelo": 0.37}, "sin_valor"),
])
def test_verdict(kw, expected):
    row = pick(**kw)
    grade = assess(row, RULES)[1]
    assert verdict(row, grade, RULES)[0] == expected
    assert (expected == "ganadora") == (grade in ("A", "B"))


def test_grade_frame_adds_verdict_reason_and_market_ev():
    g = grade_frame(pd.DataFrame([pick(), pick(id="b", liquidacion=TOTAL)]), RULES)
    assert list(g["veredicto"]) == ["ganadora", "sin_validar"]
    assert g["ev_mercado"].iloc[0] == pytest.approx(0.40 * 2.60 - 1)
    assert "solo vale en el Ganador" in g["motivo"].iloc[1]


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
