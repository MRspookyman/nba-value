"""Datos NBA gratuitos vía ESPN: game logs de equipos/jugadores, calendario y resultados para liquidar.

Ids de ESPN en todo: equipo (int), partido (GAME_ID / game_id, texto) y jugador (PLAYER_ID, int).
Las temporadas pasadas salen de las exportaciones de historico/; la actual se descarga de ESPN (cada partido
terminado queda en la caché SQLite para siempre) y los game logs montados se guardan en data/ unas horas.
"""

from __future__ import annotations

import re
import time
from pathlib import Path

import pandas as pd

from . import espn
from .config import Config
from .store import Store

CACHE_HOURS = 6
HISTORICO = Path(__file__).resolve().parent.parent / "historico"


def _cached(path: Path, fetch, refresh: bool, hours: float = CACHE_HOURS):
    if not refresh and path.exists() and time.time() - path.stat().st_mtime < hours * 3600:
        return pd.read_pickle(path)
    try:
        obj = fetch()
    except RuntimeError as exc:  # ESPN no responde
        if path.exists():
            print(f"[aviso] {exc}; uso caché antigua {path.name}")
            return pd.read_pickle(path)
        raise
    pd.to_pickle(obj, path)
    return obj


def _store(cfg: Config) -> Store:
    return Store(cfg.data_dir / "nbavalue.sqlite")


def _season_logs(cfg: Config, season: str, refresh: bool) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(game logs de equipos, game logs de jugadores) de la temporada regular."""
    past = season != cfg.season  # temporadas terminadas: no cambian, se guardan 30 días

    def fetch():
        games, players = [], pd.DataFrame()
        if (HISTORICO / f"games_{season}.csv").exists():
            games, players = espn.load_export(HISTORICO, season)
        if not past or not games:  # lo que falte de la exportación, desde ESPN
            store = _store(cfg)
            try:
                new = espn.season_games(store, season, log=None, skip={g["event_id"] for g in games})
            finally:
                store.close()
            fresh = [{"event_id": g["event_id"], **p} for g in new for p in g.get("players") or []]
            games = games + new
            players = pd.concat([players, pd.DataFrame(fresh)], ignore_index=True)
        plogs = espn.player_logs_from_games(games, players)
        return espn.team_logs_from_games(games, plogs), plogs

    return _cached(cfg.data_dir / f"espn_logs_{season}.pkl", fetch, refresh and not past,
                   30 * 24 if past else CACHE_HOURS)


def team_logs(cfg: Config, refresh: bool = False, season: str | None = None) -> pd.DataFrame:
    """Un registro por equipo y partido: GAME_ID, GAME_DATE, TEAM_ID, MATCHUP, PTS, WL, FGA, FTA, OREB, TOV,
    FGM, FG3M, FTM, DREB, REB, AST, STL, BLK, PF."""
    return _season_logs(cfg, season or cfg.season, refresh)[0]


def player_logs(cfg: Config, refresh: bool = False, season: str | None = None) -> pd.DataFrame:
    """Un registro por jugador y partido jugado (MIN > 0): GAME_ID, GAME_DATE, TEAM_ID, PLAYER_ID, PLAYER_NAME,
    STARTER, MIN, PTS, FGM, FGA, FG3M, FG3A, FTM, FTA, OREB, DREB, REB, AST, STL, BLK, TOV, PF, PLUS_MINUS."""
    return _season_logs(cfg, season or cfg.season, refresh)[1]


def previous_seasons(season: str, n: int) -> list[str]:
    """"2026-27", 2 -> ["2024-25", "2025-26"]."""
    start = int(season[:4])
    return [f"{y}-{(y + 1) % 100:02d}" for y in range(start - n, start)]


def schedule(cfg: Config, refresh: bool = False) -> pd.DataFrame:
    """Calendario: una fila por partido entre dos de los 30 equipos (pretemporada incluida) con hora UTC,
    fecha del este, estado (1 por jugar, 2 en juego, 3 terminado), tricode y apodo de cada equipo."""

    def fetch():
        nba = {t["id"] for t in espn.teams()}
        ev = pd.DataFrame(espn.season_events(cfg.season))
        ev = ev[ev["home_id"].isin(nba) & ev["away_id"].isin(nba)]
        start = pd.to_datetime(ev["date_utc"], utc=True)
        return pd.DataFrame({
            "game_id": ev["event_id"].astype(str),
            "start_utc": start,
            "date_et": start.dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize(),
            "status": ev["state"].astype(int),
            "completed": ev["completed"].astype(bool),
            "season_type": ev["season_type"],
            "home_id": ev["home_id"].astype(int),
            "away_id": ev["away_id"].astype(int),
            "home_tri": ev["home_abbr"],
            "away_tri": ev["away_abbr"],
            "home_nick": ev["home_nick"],
            "away_nick": ev["away_nick"],
        }).sort_values("start_utc").reset_index(drop=True)

    return _cached(cfg.data_dir / f"espn_sched_{cfg.season}.pkl", fetch, refresh)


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


def game_results(cfg: Config, since: pd.Timestamp) -> dict[str, dict]:
    """Partidos terminados que empezaron desde `since`, por game_id:
    {"inicio_utc": ISO, "pts": {team_id: int}, "quarters": {team_id: [q1, q2, q3, q4]},
     "overtime": {team_id: int}, "max_lead": {team_id: int}} (máxima ventaja según la jugada a jugada)."""
    since = pd.Timestamp(since)
    since = since.tz_localize("UTC") if since.tzinfo is None else since
    sched = schedule(cfg)
    now = pd.Timestamp.now(tz="UTC")
    ids = sched[(sched["start_utc"] >= since) & (sched["start_utc"] <= now)]["game_id"].tolist()
    store = _store(cfg)
    try:
        raw = espn.results(store, ids)
    finally:
        store.close()
    out = {}
    for gid, r in raw.items():
        out[gid] = {"inicio_utc": r["inicio_utc"],
                    **{k: {int(t): v for t, v in r[k].items()} for k in ("pts", "quarters", "overtime", "max_lead")}}
    return out
