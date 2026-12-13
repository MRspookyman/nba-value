"""Mensajes del informe sobre las cuotas NBA."""
from __future__ import annotations

import pandas as pd

from nbavalue.__main__ import (
    NBA_ODDS_WITHIN,
    _nba_fixture_sample,
    _nba_window_note,
    next_nba_start,
)
from nbavalue.value import LOCAL_TZ

NOW = pd.Timestamp("2026-12-12T00:33:00Z")


def test_the_log_says_why_no_nba_game_enters_the_report():
    fixtures = [{"startTime": "2026-12-12T00:10:00.000Z", "statusId": 1},   # la final de la Copa, en juego
                {"startTime": "2026-12-14T01:00:00.000Z", "statusId": 0},
                {"startTime": "2026-12-13T23:30:00.000Z", "statusId": 0}]
    note = _nba_window_note(fixtures, "bet365.es", NOW, 36)
    assert note.startswith("[aviso] bet365.es: 3 partidos NBA en OddsPapi; 0 por empezar en las próximas 36 h, "
                           "1 empezados o terminados")
    nxt = pd.Timestamp("2026-12-13T23:30:00Z").tz_convert(LOCAL_TZ)      # en la hora del sistema (Madrid en la nube)
    assert note.endswith(f"; el siguiente, el {nxt:%d/%m a las %H:%M}")

    soon = [{"startTime": "2026-12-12T23:00:00.000Z", "statusId": 0}]
    assert _nba_window_note(soon, "bet365.es", NOW, 36).endswith("1 por empezar en las próximas 36 h, "
                                                                 "0 empezados o terminados")


def test_the_log_shows_a_sample_of_what_oddspapi_returned():
    fixtures = [{"startTime": "2026-12-13T23:30:00.000Z", "statusId": 0, "participant1Name": "Bucks",
                 "participant2Name": "Grizzlies", "tournamentId": 132},
                {"startTime": "2026-12-12T00:10:00.000Z", "statusId": 1, "participant1Name": "Spurs",
                 "participant2Name": "Celtics", "tournamentId": 132}]
    lines = _nba_fixture_sample(fixtures).splitlines()
    assert lines[0].strip() == "estados (statusId: partidos): {0: 1, 1: 1}"
    assert "Spurs – Celtics" in lines[1] and "Bucks – Grizzlies" in lines[2]       # por hora de inicio


# ---------------------------------------------------------------- partidos que no vienen en la liga regular
TEAMS = pd.DataFrame({"team_id": [2, 24, 15, 29], "tri": ["BOS", "SA", "MIL", "MEM"],
                      "nick": ["Celtics", "Spurs", "Bucks", "Grizzlies"]})
SCHED = pd.DataFrame({
    "game_id": ["401909456", "401937200"],
    "start_utc": pd.to_datetime(["2026-12-12T01:00:00Z", "2026-12-13T01:00:00Z"], utc=True),
    "status": [1, 1], "home_id": [24, 29], "away_id": [2, 15],
    "home_tri": ["SA", "MEM"], "away_tri": ["BOS", "MIL"]})
FINAL = {"fixtureId": "f1", "participant1Id": 9, "participant2Id": 10, "startTime": "2026-12-12T01:00:00.000Z",
         "statusId": 0, "bookmakerOdds": {"bet365.es": {"markets": {}}}}
LEAGUE = [{"fixtureId": "x1", "participant1Id": 3, "participant2Id": 4, "startTime": "2026-12-25T17:00:00.000Z",
           "statusId": 0, "bookmakerOdds": {"bet365.es": {"markets": {}}}}]
PARTS = {"9": "San Antonio Spurs", "10": "Boston Celtics", "3": "Milwaukee Bucks", "4": "Memphis Grizzlies"}


class FakeApi:
    def __init__(self, league, by_id, tournaments):
        self.league, self.by_id, self.tournaments, self.calls = league, by_id, tournaments, []

    def resolve_bookmaker(self, wanted):
        return wanted if wanted == "bet365.es" else None

    def odds_by_tournament(self, tid, slug, cache_min):
        self.calls.append(("odds", tid, slug))
        return self.league if tid == 132 else self.by_id.get(tid, [])

    def nba_tournaments(self):
        self.calls.append(("tournaments",))
        return self.tournaments


def _cfg():
    from types import SimpleNamespace
    return SimpleNamespace(tournament_id=132, bet_bookmaker="bet365.es", bet_bookmaker_fallback="bet365",
                           odds_cache_minutes=15)


def test_espn_games_missing_from_oddspapi_are_found_by_teams():
    from nbavalue.__main__ import _espn_missing
    missing = _espn_missing(SCHED, LEAGUE, PARTS, TEAMS, NOW, 12)
    assert list(missing["game_id"]) == ["401909456"]          # la final; el MIL @ MEM empieza dentro de 24 h
    assert _espn_missing(SCHED, [FINAL], PARTS, TEAMS, NOW, 12).empty


def test_the_cup_final_is_looked_up_in_the_other_nba_tournaments(capsys):
    from nbavalue.__main__ import _feed, _nba_tournament_ids
    api = FakeApi(LEAGUE, {5001: [FINAL]}, [{"tournamentId": 5001, "tournamentName": "NBA Cup"}])
    ids = _nba_tournament_ids(_cfg(), api, SCHED, TEAMS, PARTS, NOW, 15)
    assert ids == [132, 5001]
    out = capsys.readouterr().out
    assert "ESPN tiene 1 partido(s) NBA en las próximas 12 h que no vienen en el torneo 132" in out
    assert "BOS @ SA" in out and "5001 (NBA Cup)" in out
    assert [f["fixtureId"] for f in _feed(api, ids, "bet365.es", 15)] == ["x1", "f1"]


def test_no_lookup_when_the_league_has_every_game():
    from nbavalue.__main__ import _nba_tournament_ids
    api = FakeApi(LEAGUE + [FINAL], {}, [{"tournamentId": 5001, "tournamentName": "NBA Cup"}])
    assert _nba_tournament_ids(_cfg(), api, SCHED, TEAMS, PARTS, NOW, 15) == [132]
    assert ("tournaments",) not in api.calls


def test_only_nba_tournaments_with_games_are_kept(tmp_path):
    from nbavalue.oddspapi import OddsPapi, is_nba_tournament
    from nbavalue.store import Store
    assert is_nba_tournament({"tournamentName": "NBA Cup", "tournamentSlug": "nba-cup"})
    assert is_nba_tournament({"tournamentName": "NBA", "tournamentSlug": "nba"})
    for name in ("WNBA", "NBA G League", "NBA Summer League", "NCAA Division I", "Liga ACB"):
        assert not is_nba_tournament({"tournamentName": name, "tournamentSlug": name.lower().replace(" ", "-")})
    api = OddsPapi("k", Store(tmp_path / "s.sqlite"), 240)
    rows = [{"tournamentId": 132, "tournamentName": "NBA", "upcomingFixtures": 8},
            {"tournamentId": 5001, "tournamentName": "NBA Cup", "futureFixtures": 0, "upcomingFixtures": 1},
            {"tournamentId": 5002, "tournamentName": "NBA Summer League", "upcomingFixtures": 3},
            {"tournamentId": 5003, "tournamentName": "NBA Preseason", "futureFixtures": 0}]
    calls = []
    api._get = lambda endpoint, billable=True, **params: calls.append((endpoint, params)) or rows
    assert [t["tournamentId"] for t in api.nba_tournaments()] == [132, 5001]
    assert [t["tournamentId"] for t in api.nba_tournaments()] == [132, 5001]
    assert calls == [("tournaments", {"sportId": 11})]               # la segunda vez, de la caché


# ---------------------------------------------------------------- la NBA espera a una revisión más cercana
def test_next_nba_start_is_the_first_game_still_to_play():
    sched = SCHED.assign(status=[3, 1])                                   # el primero ya terminó
    assert next_nba_start(sched, NOW) == pd.Timestamp("2026-12-13T01:00:00Z")
    assert next_nba_start(SCHED, NOW) == pd.Timestamp("2026-12-12T01:00:00Z")
    assert next_nba_start(SCHED, pd.Timestamp("2026-12-14T00:00:00Z")) is None   # sin calendario: no se sabe


def test_no_nba_odds_when_the_first_game_is_more_than_8_hours_away(monkeypatch, capsys):
    from types import SimpleNamespace

    import pytest

    import nbavalue.__main__ as main

    sched = SCHED.assign(start_utc=pd.to_datetime(["2026-12-13T18:00:00Z", "2026-12-14T00:30:00Z"], utc=True))
    monkeypatch.setattr(main, "_models", lambda cfg, refresh: (sched, TEAMS, None, None, None, None, None))

    class NoApi:
        def __getattr__(self, name):
            raise AssertionError(f"OddsPapi.{name}")

    args = SimpleNamespace(refresh=False, refresh_odds=False)
    morning = pd.Timestamp("2026-12-13T09:59:00Z")                      # el primero, dentro de 8 h 1 min
    df, *rest = main._nba_odds(_cfg(), args, NoApi(), None, morning)
    assert df.empty and rest == [[], None, None, 0]                     # ni una petición
    first = sched["start_utc"].iloc[0].tz_convert(LOCAL_TZ)              # en la hora del sistema (Madrid en la nube)
    assert f"NBA: el primer partido empieza el {first:%d/%m a las %H:%M}, dentro de más de 8 h" in capsys.readouterr().out
    assert sched["start_utc"].iloc[0] - morning > NBA_ODDS_WITHIN

    with pytest.raises(AssertionError, match="OddsPapi.markets"):       # dentro de 8 h: se piden
        main._nba_odds(_cfg(), args, NoApi(), None, morning + pd.Timedelta(minutes=2))
    with pytest.raises(AssertionError, match="OddsPapi.markets"):       # a mano con --refresh-odds, siempre
        main._nba_odds(_cfg(), SimpleNamespace(refresh=False, refresh_odds=True), NoApi(), None, morning)
