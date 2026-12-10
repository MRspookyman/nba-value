"""Nota de las selecciones y plan del día."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from nbavalue.selection import Rules, assess, daily_plan, grade_frame

RULES = Rules(min_ev=0.03, max_odds=6.0, kelly_fraction=1.0, min_stake=0.10, max_picks=10, max_exposure=1.0)
TOTAL = json.dumps({"kind": "total", "period": "game"})
SIDE = json.dumps({"kind": "spread", "period": "game"})
PROP = json.dumps({"kind": "player_ou", "player_id": 7})


def pick(**kw):
    base = {"id": "aaa", "partido": "NYK @ CHA", "mercado": "Over Under", "seleccion": "Over 212.5", "cuota": 2.60,
            "p": 0.42, "p_modelo": 0.50, "p_ref": 0.40, "EV": 0.09, "fuente": "modelo+ref", "casa_ref": "betfair-ex",
            "aviso": "", "liquidacion": TOTAL, "stake": 0.5}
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
        pick(id="t1", stake=3.0),                                              # total NYK@CHA
        pick(id="t2", seleccion="Over 214.5", EV=0.08, stake=2.0),             # misma familia: correlada
        pick(id="s1", liquidacion=SIDE, seleccion="CHA +5.5", stake=4.0),      # lado del mismo partido: vale
        pick(id="p1", partido="OKC @ PHX", liquidacion=PROP, stake=0.05),      # por debajo del mínimo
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
    base = dict(cuota=3.0, p=0.338, p_ref=0.338, p_modelo=None, EV=0.064, liquidacion=SIDE)
    without = assess(pick(**base), RULES)
    with_offer = assess(pick(p_extra=0.0165, **base), RULES)
    assert without[1] == "C" and with_offer[1] in ("A", "B")
    assert any("Oferta +20" in p for p in with_offer[2])


def test_page_rows_keep_useful_rows_only():
    from nbavalue.html_report import page_rows
    df = pd.DataFrame({"nota": ["A", "X", "X", "X"], "stake_plan": [1.0, None, None, None],
                       "EV": [0.1, 0.05, -0.02, 0.2], "fuente": ["modelo+ref", "modelo+casa", "modelo+ref", "modelo"]})
    assert sorted(page_rows(df).index) == [0, 1]
