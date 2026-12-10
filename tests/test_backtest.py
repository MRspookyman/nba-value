"""Backtest con datos sintéticos y un resumen de ESPN con el esquema de la API."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from nbavalue import backtest, espn


def _summary(home_pts=110, away_pts=104, details="BOS -5.5", spread=-5.5):
    def team(tid, abbr):
        return {"team": {"id": str(tid), "abbreviation": abbr}, "statistics": [
            {"name": "fieldGoalsMade-fieldGoalsAttempted", "displayValue": "40-88"},
            {"name": "freeThrowsMade-freeThrowsAttempted", "displayValue": "18-22"},
            {"name": "offensiveRebounds", "displayValue": "10"},
            {"name": "turnovers", "displayValue": "12"}, {"name": "totalTurnovers", "displayValue": "13"}]}
    return {
        "header": {"competitions": [{"date": "2025-12-10T00:30Z", "competitors": [
            {"homeAway": "home", "score": str(home_pts), "team": {"id": "2", "abbreviation": "BOS"}},
            {"homeAway": "away", "score": str(away_pts), "team": {"id": "13", "abbreviation": "LAL"}}]}]},
        "boxscore": {"teams": [team(13, "LAL"), team(2, "BOS")]},
        "pickcenter": [{"provider": {"name": "ESPN BET"}, "details": details, "overUnder": 226.5, "spread": spread,
                        "homeTeamOdds": {"favorite": True, "moneyLine": -230},
                        "awayTeamOdds": {"favorite": False, "moneyLine": 190}}],
    }


def test_parse_summary_reads_box_and_lines():
    g = espn.parse_summary("401", _summary())
    assert g["teams"]["home"]["pts"] == 110 and g["box"]["2"] == {"FGA": 88, "FTA": 22, "OREB": 10, "TOV": 13}
    assert g["spread_home"] == -5.5 and g["total"] == 226.5
    assert g["ml_home"] == pytest.approx(1 + 100 / 230) and g["ml_away"] == pytest.approx(2.9)
    away_fav = espn.parse_summary("402", _summary(details="LAL -3", spread=3))
    assert away_fav["spread_home"] == 3


def test_team_logs_use_eastern_date_and_matchup_format():
    logs = espn.team_logs_from_games([espn.parse_summary("401", _summary())])
    home = logs[logs["TEAM_ID"] == 2].iloc[0]
    assert home["MATCHUP"] == "BOS vs. LAL" and home["GAME_DATE"] == pd.Timestamp("2025-12-09")
    import json
    cached = json.loads(json.dumps(espn.parse_summary("401", _summary())))  # como vuelve de la caché
    assert len(espn.team_logs_from_games([cached])) == 2


def _season(bias_line=0.0, seed=3):
    """Temporada sintética: 6 equipos de fuerza conocida; la línea es la verdad + ruido."""
    rng = np.random.default_rng(seed)
    strength = {1: 6, 2: 3, 3: 0, 4: -2, 5: -3, 6: -4}
    games, gid = [], 0
    for day in range(120):
        teams = list(rng.permutation(list(strength)))
        for h, a in zip(teams[::2], teams[1::2]):
            gid += 1
            m = strength[h] - strength[a] + 2.5
            tot = 226 + rng.normal(0, 3)
            hp = round((tot + m) / 2 + rng.normal(0, 11))
            ap = round((tot - m) / 2 + rng.normal(0, 11))
            date = pd.Timestamp("2025-10-22T23:30Z") + pd.Timedelta(days=day)
            box = {"FGA": 88.0, "FTA": 22.0, "OREB": 10.0, "TOV": 13.0}
            games.append({"event_id": str(gid), "date_utc": date.isoformat(),
                          "teams": {"home": {"id": h, "abbr": f"T{h}", "pts": hp},
                                    "away": {"id": a, "abbr": f"T{a}", "pts": ap}},
                          "box": {str(h): box, str(a): box}, "spread_home": -(m + rng.normal(0, 1)),
                          "total": tot + bias_line + rng.normal(0, 1), "ml_home": 1.6, "ml_away": 2.4})
    return games


def test_walk_forward_never_sees_the_future_and_reports():
    games = _season()
    logs = espn.team_logs_from_games(games)
    df = backtest.walk_forward(logs, games)
    assert len(df) > 200 and df["fecha"].min() > logs["GAME_DATE"].min()
    md = backtest.report(df, "2025-26", 0.35, 0.03)
    assert "Peso óptimo del modelo" in md and "Ganador" in md


def test_optimal_weight_recovers_known_slope():
    rng = np.random.default_rng(0)
    line = pd.Series(rng.normal(225, 8, 4000))
    model = line + rng.normal(0, 4, 4000)
    real = line + 0.4 * (model - line) + rng.normal(0, 15, 4000)
    w = backtest.optimal_weight(model, line, real)
    lo, hi = w.ci
    assert lo < 0.4 < hi and w.se < 0.1


def test_players_and_export_roundtrip(tmp_path):
    raw = _summary()
    raw["boxscore"]["players"] = [{"team": {"id": "2"}, "statistics": [{
        "keys": ["minutes", "points", "fieldGoalsMade-fieldGoalsAttempted", "offensiveRebounds", "plusMinus"],
        "athletes": [{"athlete": {"id": "11", "displayName": "Jayson Tatum"}, "starter": True,
                      "stats": ["36", "30", "11-22", "2", "+8"]},
                     {"athlete": {"id": "12", "displayName": "Bench Guy"}, "didNotPlay": True, "stats": []}]}]}]
    g = espn.parse_summary("401", raw)
    tatum, dnp = g["players"]
    assert tatum["MIN"] == 36 and tatum["FGA"] == 22 and tatum["PM"] == 8 and dnp["MIN"] == 0
    espn.export([g], tmp_path, "2025-26")
    games, players = espn.load_export(tmp_path, "2025-26")
    assert games[0]["box"] == g["box"] and games[0]["total"] == 226.5 and len(players) == 2


def test_result_has_overtime_and_max_lead_from_play_by_play():
    raw = _summary(home_pts=120, away_pts=118)
    comp = raw["header"]["competitions"][0]
    comp["status"] = {"type": {"completed": True}}
    comp["competitors"][0]["linescores"] = [{"displayValue": v} for v in ("30", "25", "28", "27", "10")]
    comp["competitors"][1]["linescores"] = [{"displayValue": v} for v in ("20", "35", "30", "25", "8")]
    # el visitante llega a ir 22 arriba; una jugada sin marcador mantiene el anterior
    raw["plays"] = [{"homeScore": 2, "awayScore": 0}, {"homeScore": 10, "awayScore": 32}, {"text": "timeout"},
                    {"homeScore": 120, "awayScore": 118}]
    r = espn.parse_result(raw)
    assert r["pts"] == {"2": 120, "13": 118} and r["quarters"]["2"] == [30, 25, 28, 27]
    assert r["overtime"] == {"2": 10, "13": 8} and r["max_lead"] == {"2": 2, "13": 22}
    assert r["inicio_utc"] == "2025-12-10T00:30:00+00:00"
    comp["status"] = {"type": {"completed": False}}
    assert espn.parse_result(raw) is None


def test_player_logs_and_team_sums_from_export_format():
    g = espn.parse_summary("401", _summary())
    players = pd.DataFrame([
        {"event_id": "401", "team_id": 2, "player_id": 11, "name": "A", "starter": True, "MIN": 30, "PTS": 20,
         "3PTM": 3, "OREB": 2, "DREB": 6, "AST": 5},
        {"event_id": "401", "team_id": 2, "player_id": 12, "name": "B", "starter": False, "MIN": 0}])
    pl = espn.player_logs_from_games([g], players)
    assert list(pl["PLAYER_ID"]) == [11] and pl.iloc[0]["REB"] == 8 and pl.iloc[0]["FG3M"] == 3
    assert pl.iloc[0]["GAME_DATE"] == pd.Timestamp("2025-12-09")
    tl = espn.team_logs_from_games([g], pl).set_index("TEAM_ID")
    assert tl.loc[2, "REB"] == 8 and tl.loc[2, "WL"] == "W" and tl.loc[13, "WL"] == "L"
