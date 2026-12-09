"""Modelo de jugadores para props: distribución de cada estadística a partir de sus últimos partidos."""

from __future__ import annotations

import re
import unicodedata

import numpy as np
import pandas as pd

from .probability import CountDist

STAT_COLUMNS: dict[str, list[str]] = {
    "points": ["PTS"],
    "rebounds": ["REB"],
    "assists": ["AST"],
    "3pointers": ["FG3M"],
    "steals": ["STL"],
    "blocks": ["BLK"],
    "turnovers": ["TOV"],
    "ptsassreb": ["PTS", "REB", "AST"],
    "ptsreb": ["PTS", "REB"],
    "ptsass": ["PTS", "AST"],
    "assreb": ["AST", "REB"],
    "stlblo": ["STL", "BLK"],
}
DOUBLE_CATS = ["PTS", "REB", "AST", "STL", "BLK"]
_SUFFIX = re.compile(r"\b(jr|sr|ii|iii|iv|v)\b")


def normalize_name(name: str) -> str:
    """'Nikola Jokić' / 'Jokic, Nikola' / 'Jaren Jackson Jr.' -> forma comparable."""
    if "," in name:
        last, first = name.split(",", 1)
        name = f"{first} {last}"
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    ascii_name = re.sub(r"[^a-z ]", " ", ascii_name.replace(".", "").replace("'", ""))
    return " ".join(_SUFFIX.sub(" ", ascii_name).split())


class PlayerModel:
    def __init__(self, player_logs: pd.DataFrame, asof: pd.Timestamp, half_life_games: float = 10.0,
                 max_games: int = 30, min_games: int = 5):
        logs = player_logs[(player_logs["GAME_DATE"] < asof) & (player_logs["MIN"] > 0)]
        logs = logs.sort_values("GAME_DATE", ascending=False)
        self.min_games = min_games
        self.half_life = half_life_games
        self.games = {pid: g.head(max_games) for pid, g in logs.groupby("PLAYER_ID")}
        latest = logs.drop_duplicates("PLAYER_ID")
        self.team = dict(zip(latest["PLAYER_ID"], latest["TEAM_ID"]))
        self.name = dict(zip(latest["PLAYER_ID"], latest["PLAYER_NAME"]))
        self.by_name: dict[str, list[int]] = {}
        for pid, nm in self.name.items():
            self.by_name.setdefault(normalize_name(nm), []).append(pid)

    def find(self, name: str, team_ids: set[int]) -> int | None:
        """Jugador por nombre, restringido a los dos equipos del partido."""
        cands = [p for p in self.by_name.get(normalize_name(name), []) if self.team.get(p) in team_ids]
        return cands[0] if len(cands) == 1 else None

    def _weights(self, n: int) -> np.ndarray:
        w = 0.5 ** (np.arange(n) / self.half_life)
        return w / w.sum()

    def dist(self, pid: int, stat: str, scale: float = 1.0) -> CountDist | None:
        """Distribución de la estadística; `scale` multiplica la media (y la varianza, manteniendo la dispersión)."""
        g = self.games.get(pid)
        if g is None or len(g) < self.min_games:
            return None
        x = g[STAT_COLUMNS[stat]].sum(axis=1).to_numpy(float)
        w = self._weights(len(x))
        mean = float(np.sum(w * x))
        var = float(np.sum(w * (x - mean) ** 2)) * len(x) / (len(x) - 1)
        return CountDist(mean * scale, var * scale)

    def averages(self, pid: int, stat: str) -> tuple[float, float, float] | None:
        """(media de los últimos partidos guardados, media de los últimos 5, minutos últimos 5)."""
        g = self.games.get(pid)
        if g is None or g.empty:
            return None
        x = g[STAT_COLUMNS[stat]].sum(axis=1)
        return float(x.mean()), float(x.head(5).mean()), float(g["MIN"].head(5).mean())

    def p_multi_double(self, pid: int, cats: int) -> float | None:
        """P(doble-doble) con cats=2, P(triple-doble) con cats=3; frecuencia ponderada con suavizado."""
        g = self.games.get(pid)
        if g is None or len(g) < self.min_games:
            return None
        hits = (g[DOUBLE_CATS].to_numpy() >= 10).sum(axis=1) >= cats
        w = self._weights(len(hits))
        n_eff = 1.0 / np.sum(w ** 2)
        return float((np.sum(w * hits) * n_eff + 0.5) / (n_eff + 1.0))
