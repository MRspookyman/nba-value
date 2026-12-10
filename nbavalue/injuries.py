"""Parte de lesiones (ESPN, gratis y sin clave) y su impacto estimado en cada equipo."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import requests

from .espn import athlete_id
from .nba_data import match_team
from .player_model import PlayerModel
from .store import Store

ESPN_INJURIES_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"
CACHE_MINUTES = 30
# Probabilidad aproximada de que el jugador NO juegue según el estado publicado.
STATUS_WEIGHT = {"out": 1.0, "suspension": 1.0, "doubtful": 0.75, "questionable": 0.5, "day-to-day": 0.5,
                 "probable": 0.1}
# Impacto en el margen ≈ 0.3 · (Game Score por 36 min − nivel de reemplazo) · minutos/36.
# Con ello una estrella (~25 de GmSc en 35 min) vale ~3,5 puntos y un rotacional ~0,5.
# Calibrado con el banco de pruebas (nbavalue/research.py): 0,2 y 0,5 dan menos error que 0,3 y 0,6. Con 0,5 la
# baja cambia el margen pero no el total (con 0,6 los totales salían sesgados a la baja).
IMPACT_PER_GMSC = 0.2
REPLACEMENT_GMSC36 = 8.0
OWN_SHARE = 0.5  # parte del impacto que baja la anotación propia; el resto sube la del rival
RECENT_TEAM_GAMES = 4  # una baja solo cuenta si el jugador venía jugando (si no, ya está en los ratings)
MIN_RECENT_APPEARANCES = 2


@dataclass(frozen=True)
class Injury:
    team_id: int
    player: str
    status: str
    weight: float  # probabilidad de que no juegue
    comment: str
    player_id: int | None
    impact: float  # puntos de margen que pierde el equipo si no juega
    active_recently: bool

    @property
    def is_out(self) -> bool:
        return self.weight >= 1.0


def fetch_injuries(store: Store) -> tuple[list[dict], str | None]:
    """Parte de ESPN (caché 30 min). Devuelve (equipos, aviso si no se pudo descargar)."""
    raw = store.cache_get("espn:injuries", CACHE_MINUTES * 60)
    if raw is not None:
        return raw, None
    try:
        resp = requests.get(ESPN_INJURIES_URL, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        raw = resp.json().get("injuries") or []
    except (requests.RequestException, ValueError) as exc:
        stale = store.cache_get("espn:injuries", 10 * 86400)
        msg = f"No se pudo descargar el parte de lesiones de ESPN ({exc})"
        return (stale or []), msg + ("; uso el último guardado" if stale else "; el informe NO tiene en cuenta lesiones")
    store.cache_put("espn:injuries", raw)
    return raw, None


def game_score(df: pd.DataFrame) -> pd.Series:
    """Game Score de Hollinger: resumen de la producción de un jugador en un partido."""
    return (df["PTS"] + 0.4 * df["FGM"] - 0.7 * df["FGA"] - 0.4 * (df["FTA"] - df["FTM"]) + 0.7 * df["OREB"]
            + 0.3 * df["DREB"] + df["STL"] + 0.7 * df["AST"] + 0.7 * df["BLK"] - 0.4 * df["PF"] - df["TOV"])


def build_injuries(raw: list[dict], teams: pd.DataFrame, player_logs: pd.DataFrame, players: PlayerModel,
                   asof: pd.Timestamp) -> dict[int, list[Injury]]:
    logs = player_logs[(player_logs["GAME_DATE"] < asof) & (player_logs["MIN"] > 0)]
    team_games = (logs.drop_duplicates(["TEAM_ID", "GAME_ID"]).sort_values("GAME_DATE")
                  .groupby("TEAM_ID")["GAME_ID"].apply(lambda s: set(s.tail(RECENT_TEAM_GAMES))))
    known = set(teams["team_id"].astype(int))
    out: dict[int, list[Injury]] = {}
    for team in raw:
        tid = int(team["id"]) if str(team.get("id") or "").isdigit() and int(team["id"]) in known else \
            match_team(team.get("displayName", ""), teams)
        if tid is None:
            continue
        for item in team.get("injuries") or []:
            athlete = item.get("athlete") or {}
            name = athlete.get("displayName") or ""
            status = item.get("status") or "?"
            weight = STATUS_WEIGHT.get(status.lower(), 0.5)
            pid = athlete_id(athlete)  # id de ESPN, el mismo de los game logs
            if pid is None:
                pid = players.find(name, {tid})
            impact, recent = 0.0, False
            if pid is not None:
                mine = logs[logs["PLAYER_ID"] == pid]
                recent = int(mine["GAME_ID"].isin(team_games.get(tid, set())).sum()) >= MIN_RECENT_APPEARANCES
                last = mine.sort_values("GAME_DATE").tail(10)
                if recent and len(last):
                    minutes = float(last["MIN"].mean())
                    gs36 = float(game_score(last).sum() / last["MIN"].sum() * 36)
                    impact = IMPACT_PER_GMSC * max(0.0, gs36 - REPLACEMENT_GMSC36) * minutes / 36
            out.setdefault(tid, []).append(Injury(tid, name, status, weight, item.get("shortComment") or "",
                                                  pid, round(impact, 2), recent))
    for lst in out.values():
        lst.sort(key=lambda i: -i.impact)
    return out


def team_impact(injuries: list[Injury]) -> float:
    """Puntos de margen esperados que pierde el equipo por sus bajas (ponderado por probabilidad de no jugar)."""
    return sum(i.weight * i.impact for i in injuries)
