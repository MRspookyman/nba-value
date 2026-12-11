"""Ficha de equipo: casa/fuera, descanso, últimos resultados, enfrentamientos y cambios de plantilla."""

from __future__ import annotations

import pandas as pd

from nbavalue.context import TeamContext

TRI = {1: "AAA", 2: "BBB", 3: "CCC"}


def _game(gid, day, home, away, hp, ap):
    d = pd.Timestamp(day)
    return [{"GAME_ID": gid, "GAME_DATE": d, "TEAM_ID": home, "MATCHUP": f"{TRI[home]} vs. {TRI[away]}", "PTS": hp},
            {"GAME_ID": gid, "GAME_DATE": d, "TEAM_ID": away, "MATCHUP": f"{TRI[away]} @ {TRI[home]}", "PTS": ap}]


TEAM_LOGS = pd.DataFrame(
    _game("g1", "2026-11-01", 1, 2, 110, 100)      # AAA gana en casa a BBB
    + _game("g2", "2026-11-03", 2, 1, 120, 105)    # AAA pierde en BBB
    + _game("g3", "2026-11-04", 1, 3, 99, 101)     # AAA pierde en casa con CCC (back-to-back)
    + _game("g4", "2026-11-09", 3, 1, 90, 100)     # AAA gana en CCC
    + _game("g5", "2026-11-20", 1, 2, 130, 90))    # después de la fecha del informe: no cuenta


def _pl(pid, name, team, gid, day, minutes):
    return {"PLAYER_ID": pid, "PLAYER_NAME": name, "TEAM_ID": team, "GAME_ID": gid, "GAME_DATE": pd.Timestamp(day),
            "MIN": minutes}


# Temporada pasada: Ana y Carla en AAA, Bea en BBB, Eva en AAA (ya no juega)
PREV = pd.DataFrame([_pl(10, "Ana", 1, "p1", "2026-03-01", 34), _pl(11, "Bea", 2, "p1", "2026-03-01", 30),
                     _pl(12, "Carla", 1, "p1", "2026-03-01", 28), _pl(14, "Eva", 1, "p1", "2026-03-01", 22)])
# Esta temporada: Ana sigue, Bea llega desde BBB, Dora es nueva, Carla se va a CCC
CUR = pd.DataFrame([_pl(10, "Ana", 1, g, d, 35) for g, d in (("g1", "2026-11-01"), ("g2", "2026-11-03"))]
                   + [_pl(11, "Bea", 1, g, d, 30) for g, d in (("g1", "2026-11-01"), ("g2", "2026-11-03"))]
                   + [_pl(13, "Dora", 1, "g3", "2026-11-04", 18), _pl(13, "Dora", 1, "g4", "2026-11-09", 22)]
                   + [_pl(12, "Carla", 3, "g3", "2026-11-04", 25)])
ASOF = pd.Timestamp("2026-11-12")


def ctx():
    return TeamContext(TEAM_LOGS, CUR, PREV, TRI, ASOF)


def test_home_and_away_splits_and_results():
    c = ctx()
    assert c.split(1, True) == {"balance": "1-1", "margen": 4.0}      # +10 y −2
    assert c.split(1, False) == {"balance": "1-1", "margen": -2.5}    # −15 y +10
    last = c.last(1)
    assert [g["rival"] for g in last] == ["CCC", "CCC", "BBB", "BBB"]  # el más reciente primero, sin el g5
    assert last[0] == {"fecha": "09/11", "rival": "CCC", "casa": False, "res": "G", "marcador": "100-90"}


def test_rest_days_and_back_to_back():
    c = ctx()
    assert c.rest(1, pd.Timestamp("2026-11-04")) == {"dias": 0, "ult7": 2}   # jugó el 3 y el 1
    assert c.rest(1, pd.Timestamp("2026-11-12")) == {"dias": 2, "ult7": 1}
    assert c.rest(2, pd.Timestamp("2026-10-01"))["dias"] is None


def test_head_to_head_from_both_sides():
    c = ctx()
    assert c.h2h(1, 2) == [{"fecha": "03/11", "local": "BBB", "ganador": "BBB", "marcador": "120-105"},
                           {"fecha": "01/11", "local": "AAA", "ganador": "AAA", "marcador": "110-100"}]
    assert c.h2h(2, 1) == c.h2h(1, 2)


def test_roster_changes_and_continuity():
    r = ctx().roster(1)
    assert r["fichajes"] == [{"jugador": "Bea", "min": 30.0, "antes": "BBB"},
                             {"jugador": "Dora", "min": 20.0, "antes": "no jugó la temporada pasada"}]
    assert {(x["jugador"], x["ahora"]) for x in r["salidas"]} == {("Carla", "CCC"), ("Eva", "sin jugar esta temporada")}
    assert r["continuidad"] == round(70 / (70 + 60 + 40), 2)    # solo Ana ya estaba


def test_card_without_previous_season():
    card = TeamContext(TEAM_LOGS, CUR, None, TRI, ASOF).card(1, 2, True, pd.Timestamp("2026-11-12"))
    assert card["continuidad"] is None and card["fichajes"] == [] and card["salidas"] == []
    assert card["rol_split"] == card["en_casa"] and card["descanso"]["dias"] == 2
