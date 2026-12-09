"""Datos NBA gratuitos vía stats.nba.com (nba_api): game logs de equipos/jugadores y calendario.

Tres llamadas cubren toda la temporada; se cachean en disco (pickle) unas horas.
"""

from __future__ import annotations

import re
import time
from pathlib import Path

import pandas as pd
from nba_api.stats.endpoints import leaguegamelog, scheduleleaguev2

from .config import Config

CACHE_HOURS = 6


def _cached(path: Path, fetch, refresh: bool) -> pd.DataFrame:
    if not refresh and path.exists() and time.time() - path.stat().st_mtime < CACHE_HOURS * 3600:
        return pd.read_pickle(path)
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            df = fetch()
            df.to_pickle(path)
            return df
        except Exception as exc:  # stats.nba.com corta conexiones con frecuencia
            last_exc = exc
            time.sleep(3 * (attempt + 1))
    if path.exists():
        print(f"[aviso] stats.nba.com no responde ({last_exc}); uso caché antigua {path.name}")
        return pd.read_pickle(path)
    raise RuntimeError(f"No se pudieron descargar datos de stats.nba.com: {last_exc}") from last_exc


def team_logs(cfg: Config, refresh: bool = False) -> pd.DataFrame:
    def fetch():
        return leaguegamelog.LeagueGameLog(
            season=cfg.season, player_or_team_abbreviation="T", timeout=60
        ).get_data_frames()[0]

    df = _cached(cfg.data_dir / f"team_logs_{cfg.season}.pkl", fetch, refresh)
    df["GAME_DATE"] = pd.to_datetime(df["GAME_DATE"])
    return df


def player_logs(cfg: Config, refresh: bool = False) -> pd.DataFrame:
    def fetch():
        return leaguegamelog.LeagueGameLog(
            season=cfg.season, player_or_team_abbreviation="P", timeout=60
        ).get_data_frames()[0]

    df = _cached(cfg.data_dir / f"player_logs_{cfg.season}.pkl", fetch, refresh)
    df["GAME_DATE"] = pd.to_datetime(df["GAME_DATE"])
    return df


def schedule(cfg: Config, refresh: bool = False) -> pd.DataFrame:
    """Calendario: una fila por partido con equipos local/visitante y hora UTC."""

    def fetch():
        raw = scheduleleaguev2.ScheduleLeagueV2(season=cfg.season, league_id="00", timeout=60).get_data_frames()[0]
        return pd.DataFrame(
            {
                "game_id": raw["gameId"],
                "start_utc": pd.to_datetime(raw["gameDateTimeUTC"], utc=True),
                "date_et": pd.to_datetime(raw["gameDate"], format="%m/%d/%Y %H:%M:%S").dt.normalize(),
                "status": raw["gameStatus"],
                "home_id": raw["homeTeam_teamId"],
                "away_id": raw["awayTeam_teamId"],
                "home_tri": raw["homeTeam_teamTricode"],
                "away_tri": raw["awayTeam_teamTricode"],
                "home_nick": raw["homeTeam_teamName"],
                "away_nick": raw["awayTeam_teamName"],
            }
        )

    df = _cached(cfg.data_dir / f"schedule_{cfg.season}.pkl", fetch, refresh)
    return df[df["home_id"] > 0].reset_index(drop=True)  # quita huecos de playoffs/Copa aún sin equipos


def teams_from_schedule(sched: pd.DataFrame) -> pd.DataFrame:
    """team_id, tricode y apodo ("Lakers", "Trail Blazers") de los 30 equipos."""
    home = sched[["home_id", "home_tri", "home_nick"]].set_axis(["team_id", "tri", "nick"], axis=1)
    away = sched[["away_id", "away_tri", "away_nick"]].set_axis(["team_id", "tri", "nick"], axis=1)
    return pd.concat([home, away]).drop_duplicates("team_id").reset_index(drop=True)


def match_team(name: str, teams: pd.DataFrame) -> int | None:
    """'Los Angeles Lakers' / 'LA Clippers' / 'Portland Trail Blazers' -> team_id por apodo (palabra completa)."""
    words = re.sub(r"[^a-z0-9 ]", "", name.lower()).split()
    hits = [int(t.team_id) for t in teams.itertuples()
            if words[-len(t.nick.split()):] == re.sub(r"[^a-z0-9 ]", "", t.nick.lower()).split()]
    return hits[0] if len(hits) == 1 else None
