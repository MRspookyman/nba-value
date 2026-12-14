"""Cuándo toca la actualización en la ejecución de cada hora (horario), sin red."""
from __future__ import annotations

import pandas as pd

from nbavalue import horario

UTC = "UTC"


def ts(s: str) -> pd.Timestamp:
    return pd.Timestamp(s, tz=UTC)


def hourly(start: str, end: str) -> list[pd.Timestamp]:
    """Las ejecuciones del cron (minuto 17) entre dos horas."""
    return list(pd.date_range(ts(start), ts(end), freq="h"))


def fetches(starts, runs, skip=()) -> list[pd.Timestamp]:
    """Las consultas que haría la NBA con esas ejecuciones (salvo las de `skip`, que GitHub se salta)."""
    last, out = None, []
    for now in runs:
        if now in skip:
            continue
        if horario.pending(starts, last, now):
            last = now
            out.append(now)
    return out


def test_early_tip_off_on_christmas_is_fetched_before_it_starts():
    # SA @ NY el 25/12 a las 17:00 UTC: con las revisiones fijas de antes (22:17 y 17:17) se quedaba sin cuotas
    xmas = [ts("2026-12-25 17:00"), ts("2026-12-25 19:30"), ts("2026-12-25 22:00"), ts("2026-12-26 01:00")]
    got = fetches(xmas, hourly("2026-12-24 22:17", "2026-12-26 02:17"))
    assert got[0] == ts("2026-12-25 15:17")                               # 1 h 43 min antes del primero
    for start in xmas:                                                    # todos, de entre 1 y 4 h antes
        last = max(f for f in got if f < start)
        assert horario.ANTES_MIN <= start - last <= horario.ANTES_MAX


def test_games_close_together_share_one_fetch():
    night = [ts("2026-12-16 00:00"), ts("2026-12-16 00:30"), ts("2026-12-16 01:00"), ts("2026-12-16 02:00")]
    assert fetches(night, hourly("2026-12-15 18:17", "2026-12-16 02:17")) == [ts("2026-12-15 22:17")]


def test_a_skipped_hourly_run_is_caught_up_by_the_next_one():
    game = [ts("2026-12-16 00:00")]
    runs = hourly("2026-12-15 18:17", "2026-12-16 00:17")
    assert fetches(game, runs) == [ts("2026-12-15 22:17")]
    assert fetches(game, runs, skip={ts("2026-12-15 22:17")}) == [ts("2026-12-15 23:17")]  # aún 43 min antes
    late = {ts("2026-12-15 22:17"), ts("2026-12-15 23:17")}
    assert fetches([ts("2026-12-16 00:30")], runs, skip=late) == []       # a 13 min del inicio ya no da tiempo


def test_nothing_upcoming_is_not_due_except_the_morning_update():
    estado = {"ultima": ts("2026-12-15 07:17"), "nba": None, "futbol": None}  # 8:17 en Madrid
    quiet = horario.plan(ts("2026-12-15 12:17"), {"nba": [], "futbol": []}, estado)
    assert not quiet.due and quiet.reason() == "ningún partido pide cuotas ahora"
    far = horario.plan(ts("2026-12-15 12:17"), {"nba": [ts("2026-12-16 00:00")]}, estado)
    assert not far.due                                                    # dentro de casi 12 h: aún no

    night = {**estado, "ultima": ts("2026-12-16 01:17")}                  # la última, de madrugada
    assert not horario.plan(ts("2026-12-16 06:17"), {}, night).due        # las 7:17 en Madrid: todavía no
    morning = horario.plan(ts("2026-12-16 07:17"), {}, night)             # las 8:17: liquidar lo de anoche
    assert morning.due and morning.morning and not morning.nba
    assert not horario.plan(ts("2026-12-16 08:17"), {}, {**night, "ultima": ts("2026-12-16 07:17")}).due


def test_state_file_round_trip_and_missing_file(tmp_path):
    path = tmp_path / horario.FILE
    assert horario.load(path) == {"ultima": None, "nba": None, "futbol": None}   # primera vez: todo por hacer
    estado = {"ultima": ts("2026-12-16 07:17"), "nba": ts("2026-12-15 22:17"), "futbol": None}
    horario.save(path, estado)
    assert horario.load(path) == estado
