"""Nota de las selecciones, plan del día y fases de la banca."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from nbavalue.selection import Rules, assess, bankroll_state, daily_plan, grade_frame, phase

RULES = Rules(min_ev=0.03, max_odds=6.0, kelly_fraction=1.0, min_stake=0.10, max_picks=10, max_exposure=1.0,
              validation_bets=50)
TOTAL = json.dumps({"kind": "total", "period": "game"})
SIDE = json.dumps({"kind": "spread", "period": "game"})
PROP = json.dumps({"kind": "player_ou", "player_id": 7})


def pick(**kw):
    base = {"id": "aaa", "partido": "NYK @ CHA", "mercado": "Over Under", "seleccion": "Over 212.5", "cuota": 2.60,
            "p": 0.42, "p_modelo": 0.50, "p_ref": 0.40, "EV": 0.09, "fuente": "modelo+ref", "casa_ref": "kalshi",
            "aviso": "", "liquidacion": TOTAL, "stake": 0.5}
    return pd.Series({**base, **kw})


def test_sharp_backed_pick_gets_a_with_reasons():
    score, grade, pros, cons = assess(pick(), RULES)
    assert grade == "A" and score >= 60
    assert any("kalshi" in p for p in pros) and any("ya ve valor" in p for p in pros)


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
    assert no_sharp[0] < a and any("no ve valor" in c for c in no_sharp[3])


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


def _ledger(profits, clv=0.0):
    return pd.DataFrame([{"id": i, "inicio_utc": f"2026-12-{1 + i % 28:02d}T00:00:00+00:00", "estado": "ganada",
                          "stake": 1.0, "beneficio": p, "cuota": 2.0, "cuota_cierre": 2.0 / (1 + clv), "ev": 0.05}
                         for i, p in enumerate(profits)])


def test_bankroll_and_phases():
    bets = _ledger([1.0, 1.0, -1.0, -1.0, -1.0])
    bank = bankroll_state(bets, 10.0)
    assert bank["actual"] == pytest.approx(9.0) and bank["maximo"] == pytest.approx(12.0)
    assert phase(bets, bank, RULES)["notas"] == ("A", "B")  # validación

    grown = _ledger([0.1] * 60, clv=0.02)
    assert phase(grown, bankroll_state(grown, 10.0), RULES)["notas"] == ("A", "B")
    bad = _ledger([0.1] * 60, clv=-0.03)
    ph = phase(bad, bankroll_state(bad, 10.0), RULES)
    assert ph["notas"] == ("A",) and any("por debajo del cierre" in r for r in ph["revisiones"])

    crash = _ledger([5.0] + [-1.0] * 8)  # máximo 15 €, ahora 7 €
    assert any("por debajo de su máximo" in r for r in phase(crash, bankroll_state(crash, 10.0), RULES)["revisiones"])


def test_unconfirmed_thin_reference_is_capped_at_b():
    _, grade, _, cons = assess(pick(ref_fiable="sin contrastar"), RULES)
    assert grade == "B" and any("poca liquidez" in c for c in cons)


def test_confirmed_thin_reference_scores_below_sharp():
    sharp, _, _, _ = assess(pick(casa_ref="betfair-ex", ref_fiable="sharp"), RULES)
    thin, grade, pros, _ = assess(pick(ref_fiable="confirmada"), RULES)
    assert thin == sharp - 10 and grade == "A" and any("contrastado" in p for p in pros)


def test_page_rows_keep_useful_rows_only():
    from nbavalue.html_report import page_rows
    df = pd.DataFrame({"nota": ["A", "X", "X", "X"], "stake_plan": [1.0, None, None, None],
                       "EV": [0.1, 0.05, -0.02, 0.2], "fuente": ["modelo+ref", "modelo+casa", "modelo+ref", "modelo"]})
    assert sorted(page_rows(df).index) == [0, 1]
