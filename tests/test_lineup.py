"""Modelo de alineaciones con datos sintéticos: valores de jugador conocidos."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from nbavalue.injuries import Injury
from nbavalue.lineup import LineupModel, Lineups, blend_margin, expected_minutes

VALUES = {101: 12.0, 102: 0.0, 103: 0.0, 104: 0.0, 105: 0.0, 106: 0.0, 107: 0.0,  # equipo 1: una estrella
          201: 0.0, 202: 0.0, 203: 0.0, 204: 0.0, 205: 0.0, 206: 0.0, 207: 0.0}


def _logs(seed=1):
    rng = np.random.default_rng(seed)
    team_rows, player_rows = [], []
    for g in range(160):
        date = pd.Timestamp("2025-10-22") + pd.Timedelta(days=g)
        home, away = (1, 2) if g % 2 else (2, 1)
        star_out = g % 5 == 0  # la estrella se pierde 1 de cada 5 partidos
        mins = {}
        for t in (1, 2):
            ids = [t * 100 + k for k in range(1, 8)]
            if t == 1 and star_out:
                ids = ids[1:]
            share = 240 / len(ids)
            mins.update({pid: share for pid in ids})
        margin_1 = sum(VALUES[p] * m / 48 for p, m in mins.items() if p < 200) - \
            sum(VALUES[p] * m / 48 for p, m in mins.items() if p > 200)
        margin_home = (margin_1 if home == 1 else -margin_1) + 2.5 + rng.normal(0, 6)
        pts_h, pts_a = 112 + margin_home / 2, 112 - margin_home / 2
        for t, pts in ((home, pts_h), (away, pts_a)):
            sep = " vs. " if t == home else " @ "
            team_rows.append({"GAME_ID": f"g{g}", "GAME_DATE": date, "TEAM_ID": t, "PTS": pts,
                              "MATCHUP": f"T{t}{sep}T{3 - t}"})
        player_rows += [{"GAME_ID": f"g{g}", "GAME_DATE": date, "PLAYER_ID": p, "TEAM_ID": p // 100, "MIN": m}
                        for p, m in mins.items()]
    return pd.DataFrame(team_rows), pd.DataFrame(player_rows)


def test_recovers_star_value_and_home_advantage():
    tl, pl = _logs()
    m = LineupModel.from_nba_logs(tl, pl, pd.Timestamp("2026-06-01"))
    assert m.value(101) > 6 and abs(m.value(102)) < 2.5 and m.hca == pytest.approx(2.5, abs=1.5)


def test_absent_star_lowers_margin_and_minutes_are_redistributed():
    tl, pl = _logs()
    asof = pd.Timestamp("2026-06-01")
    lu = Lineups(LineupModel.from_nba_logs(tl, pl, asof), pl, asof)
    star = Injury(1, "Star", "Out", 1.0, "", 101, 3.0, True)
    full, without = lu.margin(1, 2), lu.margin(1, 2, {1: [star]})
    assert full - without > 3
    mins = expected_minutes(pl, 1, asof, {101: 1.0})
    assert mins[101] == 0 and len(mins) == 7


def test_blend_keeps_total():
    h, a = blend_margin(115.0, 105.0, 2.0, 0.5)
    assert h + a == pytest.approx(220.0) and h - a == pytest.approx(6.0)
