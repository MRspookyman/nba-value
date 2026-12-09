"""Liquidación de apuestas con resultados oficiales y balance."""

from __future__ import annotations

import json

import pandas as pd
import pytest
from test_value import ASOF, _evaluate, _synthetic_logs

from nbavalue.bets import LOST, VOID, WON, BetBook, game_result, grade, summary
from nbavalue.matchup import MatchupStats
from nbavalue.player_model import PlayerModel
from nbavalue.store import Store
from nbavalue.team_model import TeamModel

HOME, AWAY = 1, 2
# Local 110 (28+27+25+25 +5 en la prórroga), visitante 108 (30+25+25+25 +3)
GAME = {"pts": {HOME: 110, AWAY: 108}, "quarters": {HOME: [28, 27, 25, 25], AWAY: [30, 25, 25, 25]},
        "overtime": {HOME: 5, AWAY: 3},
        "players": {7: {"MIN": 36, "PTS": 25, "REB": 10, "AST": 9, "FG3M": 3, "STL": 1, "BLK": 0, "TOV": 2},
                    8: {"MIN": 0, "PTS": 0, "REB": 0, "AST": 0, "FG3M": 0, "STL": 0, "BLK": 0, "TOV": 0}}}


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


@pytest.mark.parametrize("info, expected", [
    ({"kind": "player_ou", "stat": "ptsassreb", "line": 43.5, "outcome": "Over", "player_id": 7}, WON),
    ({"kind": "player_ou", "stat": "points", "line": 25.0, "outcome": "Under", "player_id": 7}, VOID),
    ({"kind": "player_ladder", "stat": "3pointers", "line": 0, "outcome": "4+", "player_id": 7}, LOST),
    ({"kind": "player_yesno", "stat": "doubledouble", "line": 0, "outcome": "Yes", "player_id": 7}, WON),
    ({"kind": "player_ou", "stat": "points", "line": 10.5, "outcome": "Over", "player_id": 8}, VOID),  # no jugó
])
def test_player_markets(info, expected):
    assert grade(info, GAME)[0] == expected


def test_period_bet_without_line_score_is_left_for_manual():
    assert grade(team("total", "Over", 57.5, period="q1", ot=False), {**GAME, "quarters": None}) is None


def test_saved_bet_is_settled_and_counted(tmp_path):
    tlogs, plogs = _synthetic_logs()
    data = (tlogs, plogs, TeamModel(tlogs, ASOF), PlayerModel(plogs, ASOF), MatchupStats(tlogs, ASOF))
    _, df, _ = _evaluate(data)
    pick = df[(df["mercado"] == "Winner (incl. overtime)") & df["seleccion"].str.contains("Boston")].iloc[0]
    assert json.loads(pick["liquidacion"])["team"] == 1

    book = BetBook(Store(tmp_path / "t.sqlite"))
    bet_id = book.add(pick, stake=10, odds=1.50)
    # Partido x1 ya jugado: BOS 112 - LAL 100
    final = pd.DataFrame([
        {"TEAM_ID": 1, "GAME_ID": "x1", "GAME_DATE": pd.Timestamp("2026-12-09"), "PTS": 112},
        {"TEAM_ID": 2, "GAME_ID": "x1", "GAME_DATE": pd.Timestamp("2026-12-09"), "PTS": 100}])
    assert game_result("x1", final, plogs, lambda d: pd.DataFrame())["pts"] == {1: 112, 2: 100}
    book.settle_pending(final, plogs, lambda d: pd.DataFrame(), now=pd.Timestamp("2026-12-10T06:00Z"))
    bets = book.frame()
    row = bets[bets["id"] == bet_id].iloc[0]
    assert row["estado"] == WON and row["beneficio"] == pytest.approx(5.0)
    s = summary(bets)
    assert s["roi"] == pytest.approx(0.5) and s["pendientes"] == 0
