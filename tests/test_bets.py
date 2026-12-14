"""Liquidación de una apuesta con el resultado final (la usa el backtest con cuotas reales)."""

from __future__ import annotations

import pytest

from nbavalue.bets import LOST, VOID, WON, grade

HOME, AWAY = 1, 2
# Local 110 (28+27+25+25 +5 en la prórroga), visitante 108 (30+25+25+25 +3)
GAME = {"pts": {HOME: 110, AWAY: 108}, "quarters": {HOME: [28, 27, 25, 25], AWAY: [30, 25, 25, 25]},
        "overtime": {HOME: 5, AWAY: 3}}


def team(kind, outcome="1", line=0.0, period="game", ot=True, team_id=HOME):
    return {"kind": kind, "outcome": outcome, "line": line, "period": period, "ot": ot, "home": HOME, "away": AWAY,
            "team": team_id}


@pytest.mark.parametrize("info, expected", [
    (team("moneyline"), WON),                                   # gana el local en la prórroga
    (team("moneyline", ot=False), VOID),                        # 2 vías a tiempo reglamentario: empate 105-105
    (team("1x2", "X", ot=False), WON),
    (team("spread", line=-2.0), VOID),                          # gana por 2 exactos con -2: push
    (team("spread", "2", line=1.5, team_id=AWAY), LOST),        # visitante +1.5 pierde por 2
    (team("total", "Over", 218.0), VOID),
    (team("total", "Under", 217.5, period="game", ot=False), WON),  # 210 a tiempo reglamentario
    (team("total", "Over", 57.5, period="q1", ot=False), WON),  # 58 en el primer cuarto
    (team("team_total", "Under", 108.5, team_id=AWAY), WON),
    (team("total", "Over", 107.5, period="h2", ot=True), WON),  # 25+25+5 y 25+25+3 = 108 con la prórroga
    (team("oddeven", "Even"), WON),                             # 218
])
def test_team_markets(info, expected):
    assert grade(info, GAME)[0] == expected


# El local pierde 100-105 tras ir arriba; con la oferta +20, solo la jugada a jugada da la ventaja máxima de verdad
LOSS = {"pts": {HOME: 100, AWAY: 105}, "quarters": {HOME: [35, 30, 20, 15], AWAY: [20, 25, 30, 30]},
        "overtime": {HOME: 0, AWAY: 0}}


@pytest.mark.parametrize("leads, expected", [
    ({"max_lead": {HOME: 22, AWAY: 3}}, WON),
    ({"max_lead": {HOME: 19, AWAY: 3}}, LOST),
    ({"max_lead_aprox": {HOME: 20, AWAY: 0}}, WON),     # sin jugada a jugada: ya al final de un cuarto iba +20
    ({"max_lead_aprox": {HOME: 15, AWAY: 0}}, None),    # +15 al final del cuarto: pudo llegar a +20 dentro, a mano
    ({}, None),
])
def test_plus_20_offer_with_and_without_play_by_play(leads, expected):
    res = grade({**team("moneyline"), "early20": True}, {**LOSS, **leads})
    assert (res and res[0]) == expected


def _fut(goals, leads=None):
    info = {"kind": "1x2", "deporte": "futbol", "outcome": "1", "home": 1, "away": 2, "team": 1, "early2": True}
    game = {"pts": {"1": goals[0], "2": goals[1]}, **({"max_lead": leads} if leads else {})}
    return grade(info, game)


def test_football_early_payout_without_the_goal_sequence():
    assert _fut((1, 2))[0] == LOST                   # con un gol no pudo ir dos por delante
    assert _fut((2, 3)) is None                      # con dos, quizá: a mano
    assert _fut((2, 3), {"1": 2, "2": 1})[0] == WON
    assert _fut((2, 3), {"1": 1, "2": 1})[0] == LOST


def test_period_bet_without_line_score_is_left_for_manual():
    assert grade(team("total", "Over", 57.5, period="q1", ot=False), {**GAME, "quarters": None}) is None
