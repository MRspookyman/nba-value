"""Modelo de alineaciones: valor de cada jugador y fuerza de un equipo según quién juega.

Valor de cada jugador = puntos de margen por 48 minutos en pista, por regresión ridge del margen de cada partido
sobre los minutos de los jugadores de los dos equipos (APM ponderado por minutos, con las dos temporadas
anteriores y semivida de 300 días). Un partido se predice con los jugadores disponibles y sus minutos habituales:
los minutos de los que faltan se reparten entre los demás, así que una baja vale lo que ese jugador aporta
frente a quien le sustituye.

Elegido con el banco de pruebas (nbavalue/research.py) en 2021-22 a 2024-25 y comprobado en 2025-26 y 2026-27:
mezclado al 50 % con el modelo de equipos con lesiones, el error medio del margen bajó de 11,45 a 11,05 puntos.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

LINEUP_RIDGE = 8.0
LINEUP_HALF_LIFE = 300.0
LINEUP_PREV_SEASONS = 2
LINEUP_WEIGHT = 0.5  # peso en el margen final; el resto, modelo de equipos con ajuste por lesiones
RECENT_TEAM_GAMES = 10  # plantilla = quien ha jugado con el equipo en sus últimos 10 partidos


class LineupModel:
    def __init__(self, players: pd.DataFrame, margins: dict, dates: dict, home_team: dict, asof: pd.Timestamp,
                 ridge: float = LINEUP_RIDGE, half_life_days: float = LINEUP_HALF_LIFE):
        """players: event_id, player_id, team_id, MIN. margins/dates/home_team: por event_id."""
        p = players[(players["MIN"] > 0) & (players["event_id"].map(dates) < asof)]
        events = sorted(set(p["event_id"]))
        if len(events) < 30:
            raise ValueError("Muy pocos partidos para el modelo de alineaciones")
        ids = sorted(set(p["player_id"]))
        self.col = {pid: i for i, pid in enumerate(ids)}
        row = {e: i for i, e in enumerate(events)}
        X = np.zeros((len(events), len(ids) + 1))
        X[:, -1] = 1.0  # ventaja de campo
        sign = np.where(p["team_id"].to_numpy() == p["event_id"].map(home_team).to_numpy(), 1.0, -1.0)
        X[p["event_id"].map(row).to_numpy(), p["player_id"].map(self.col).to_numpy()] = sign * p["MIN"].to_numpy() / 48
        y = np.array([margins[e] for e in events], float)
        age = np.array([(asof - dates[e]).days for e in events], float)
        w = 0.5 ** (age / half_life_days)
        lam = np.full(len(ids) + 1, ridge)
        lam[-1] = 1e-6
        self.beta = np.linalg.solve(X.T @ (w[:, None] * X) + np.diag(lam), X.T @ (w * y))
        self.hca = float(self.beta[-1])

    def value(self, pid: int) -> float:
        """Puntos de margen por 48 minutos (0 = jugador medio; desconocido = 0)."""
        i = self.col.get(pid)
        return float(self.beta[i]) if i is not None else 0.0

    def strength(self, minutes: dict[int, float]) -> float:
        """Margen que aportan los jugadores disponibles, con sus minutos escalados a 240."""
        tot = sum(minutes.values())
        if tot <= 0:
            return 0.0
        return sum(self.value(pid) * m * 240 / tot / 48 for pid, m in minutes.items())

    @classmethod
    def from_nba_logs(cls, team_logs: pd.DataFrame, player_logs: pd.DataFrame, asof: pd.Timestamp) -> "LineupModel":
        """Desde los game logs de nba_data (ESPN; varias temporadas concatenadas)."""
        tl = team_logs.drop_duplicates(["GAME_ID", "TEAM_ID"])
        home = tl[tl["MATCHUP"].str.contains(" vs. ", regex=False)]
        away = tl[tl["MATCHUP"].str.contains(" @ ", regex=False)]
        g = home[["GAME_ID", "TEAM_ID", "PTS", "GAME_DATE"]].merge(away[["GAME_ID", "PTS"]], on="GAME_ID",
                                                                  suffixes=("_h", "_a"))
        players = player_logs.rename(columns={"GAME_ID": "event_id", "PLAYER_ID": "player_id", "TEAM_ID": "team_id"})
        players = players[["event_id", "player_id", "team_id", "MIN"]].fillna({"MIN": 0})
        return cls(players, dict(zip(g["GAME_ID"], g["PTS_h"] - g["PTS_a"])), dict(zip(g["GAME_ID"], g["GAME_DATE"])),
                   dict(zip(g["GAME_ID"], g["TEAM_ID"])), asof)


def expected_minutes(player_logs: pd.DataFrame, team: int, asof: pd.Timestamp,
                     unavailable: dict[int, float] | None = None) -> dict[int, float]:
    """Plantilla actual del equipo y minutos esperados de cada jugador (media de sus últimos 10 partidos).

    unavailable: player_id -> probabilidad de que no juegue (parte de lesiones); sus minutos se reducen en esa
    proporción y el resto de la plantilla los absorbe al escalar a 240."""
    unavailable = unavailable or {}
    logs = player_logs[(player_logs["GAME_DATE"] < asof) & (player_logs["MIN"] > 0)]
    team_games = (logs[logs["TEAM_ID"] == team].drop_duplicates("GAME_ID").sort_values("GAME_DATE")["GAME_ID"]
                  .tail(RECENT_TEAM_GAMES))
    roster = set(logs[logs["GAME_ID"].isin(team_games) & (logs["TEAM_ID"] == team)]["PLAYER_ID"])
    last_team = logs.sort_values("GAME_DATE").groupby("PLAYER_ID")["TEAM_ID"].last()
    out = {}
    for pid in roster:
        if last_team.get(pid) != team:  # traspasado a otro equipo
            continue
        mins = logs[logs["PLAYER_ID"] == pid].sort_values("GAME_DATE")["MIN"].tail(10).mean()
        out[int(pid)] = float(mins) * (1 - unavailable.get(int(pid), 0.0))
    return out


def blend_margin(home_pts: float, away_pts: float, lineup_margin: float, weight: float = LINEUP_WEIGHT
                 ) -> tuple[float, float]:
    """Mezcla el margen con el del modelo de alineaciones sin cambiar el total."""
    if not math.isfinite(lineup_margin):
        return home_pts, away_pts
    total = home_pts + away_pts
    margin = (1 - weight) * (home_pts - away_pts) + weight * lineup_margin
    return (total + margin) / 2, (total - margin) / 2


class Lineups:
    """Modelo de alineaciones listo para predecir con las plantillas actuales y el parte de lesiones."""

    def __init__(self, model: LineupModel, player_logs: pd.DataFrame, asof: pd.Timestamp):
        self.model, self.player_logs, self.asof = model, player_logs, asof
        self._cache: dict[tuple, float] = {}

    def team_strength(self, team: int, unavailable: dict[int, float]) -> float:
        key = (team, tuple(sorted(unavailable.items())))
        if key not in self._cache:
            self._cache[key] = self.model.strength(expected_minutes(self.player_logs, team, self.asof, unavailable))
        return self._cache[key]

    def margin(self, home: int, away: int, injuries: dict | None = None) -> float:
        """Margen esperado del local. injuries: team_id -> lista de Injury (player_id y probabilidad de baja)."""
        out = {}
        for t in (home, away):
            unavailable = {i.player_id: i.weight for i in (injuries or {}).get(t, []) if i.player_id is not None}
            out[t] = self.team_strength(t, unavailable)
        return out[home] - out[away] + self.model.hca
