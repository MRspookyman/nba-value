"""Parte de lesiones (ESPN, gratis y sin clave) y su impacto estimado en cada equipo (para avisar de las dudas)."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

import pandas as pd
import requests

from .espn import athlete_id
from .nba_data import match_team
from .store import Store

ESPN_INJURIES_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"
CACHE_MINUTES = 30
# Probabilidad aproximada de que el jugador NO juegue según el estado publicado.
STATUS_WEIGHT = {"out": 1.0, "suspension": 1.0, "doubtful": 0.75, "questionable": 0.5, "day-to-day": 0.5,
                 "probable": 0.1}
# Impacto en el margen ≈ 0,2 · (Game Score por 36 min − nivel de reemplazo) · minutos/36: una estrella (25 de Game
# Score en 35 min) vale ~3,4 puntos y un rotacional (6 en 20 min) ~0,3. La página avisa de las dudas de 1,5 o más.
IMPACT_PER_GMSC = 0.2
REPLACEMENT_GMSC36 = 8.0
RECENT_TEAM_GAMES = 4  # una baja solo cuenta si el jugador venía jugando (si no, la cuota ya no lo espera)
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


_SUFFIX = re.compile(r"\b(jr|sr|ii|iii|iv|v)\b")


def normalize_name(name: str) -> str:
    """'Nikola Jokić' / 'Jokic, Nikola' / 'Jaren Jackson Jr.' -> forma comparable."""
    if "," in name:
        last, first = name.split(",", 1)
        name = f"{first} {last}"
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    ascii_name = re.sub(r"[^a-z ]", " ", ascii_name.replace(".", "").replace("'", ""))
    return " ".join(_SUFFIX.sub(" ", ascii_name).split())


def find_player(logs: pd.DataFrame, name: str, team_id: int) -> int | None:
    """Id del jugador por nombre entre los que han jugado con el equipo (None si no hay uno solo)."""
    mine = logs.loc[logs["TEAM_ID"] == team_id, ["PLAYER_ID", "PLAYER_NAME"]].drop_duplicates("PLAYER_ID")
    want = normalize_name(name)
    ids = [int(p) for p, n in zip(mine["PLAYER_ID"], mine["PLAYER_NAME"]) if normalize_name(str(n)) == want]
    return ids[0] if len(ids) == 1 else None


def game_score(df: pd.DataFrame) -> pd.Series:
    """Game Score de Hollinger: resumen de la producción de un jugador en un partido."""
    return (df["PTS"] + 0.4 * df["FGM"] - 0.7 * df["FGA"] - 0.4 * (df["FTA"] - df["FTM"]) + 0.7 * df["OREB"]
            + 0.3 * df["DREB"] + df["STL"] + 0.7 * df["AST"] + 0.7 * df["BLK"] - 0.4 * df["PF"] - df["TOV"])


def build_injuries(raw: list[dict], teams: pd.DataFrame, player_logs: pd.DataFrame,
                   asof: pd.Timestamp) -> dict[int, list[Injury]]:
    """Bajas del parte de ESPN por equipo, con lo que vale cada jugador (Game Score de sus últimos 10 partidos) si
    venía jugando; ordenadas de más a menos impacto."""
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
                pid = find_player(logs, name, tid)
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

