"""Mensajes del informe sobre las cuotas NBA."""
from __future__ import annotations

import pandas as pd

from nbavalue.__main__ import _nba_fixture_sample, _nba_window_note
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
