"""Modelo de equipos: ratings ofensivo/defensivo por 100 posesiones y ritmo, ajustados por rival.

Mínimos cuadrados ponderados con ridge:
  - puntos/100 pos. = media liga + ataque[equipo] − defensa[rival] ± ventaja local + efectos back-to-back
  - posesiones     = media liga + ritmo[local] + ritmo[visitante]
Los partidos recientes pesan más (semivida en días). La dispersión (sd por equipo y
correlación entre los dos marcadores) sale de los residuos, mezclada con valores NBA típicos
para que no sea sobreconfiada a principio de temporada.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .probability import normal_between

# Valores NBA típicos: sd margen ≈ 13, sd total ≈ 19  ->  sd equipo ≈ 11.5, correlación ≈ 0.36.
PRIOR_TEAM_SD = 11.5
PRIOR_RHO = 0.36
PRIOR_GAMES = 150
OT_SHARE = 5 / 48  # una prórroga = 5 de 48 minutos


@dataclass(frozen=True)
class GamePrediction:
    home_pts: float
    away_pts: float
    sd: float  # sd de los puntos de cada equipo
    rho: float  # correlación entre los puntos de ambos equipos

    @property
    def margin_sd(self) -> float:
        return self.sd * math.sqrt(2 * (1 - self.rho))

    @property
    def total_sd(self) -> float:
        return self.sd * math.sqrt(2 * (1 + self.rho))

    @property
    def p_overtime(self) -> float:
        return normal_between(self.home_pts - self.away_pts, self.margin_sd, -0.5, 0.5)


def prepare_games(team_logs: pd.DataFrame) -> pd.DataFrame:
    """Una fila por partido jugado: puntos, posesiones y back-to-back de local y visitante."""
    df = team_logs.copy()
    df["is_home"] = df["MATCHUP"].str.contains(" vs. ", regex=False)
    df["poss"] = df["FGA"] + 0.44 * df["FTA"] - df["OREB"] + df["TOV"]
    df = df.sort_values(["TEAM_ID", "GAME_DATE"])
    df["b2b"] = df.groupby("TEAM_ID")["GAME_DATE"].diff().dt.days.eq(1)
    # PTS_FIT: puntos «con la plantilla completa» (corregidos por las bajas de ese partido), si se dan.
    df["PTS_FIT"] = df["PTS_ADJ"] if "PTS_ADJ" in df else df["PTS"]
    cols = ["GAME_ID", "GAME_DATE", "TEAM_ID", "PTS", "PTS_FIT", "poss", "b2b"]
    games = df[df["is_home"]][cols].merge(df[~df["is_home"]][cols], on="GAME_ID", suffixes=("_h", "_a"))
    return pd.DataFrame(
        {
            "game_id": games["GAME_ID"],
            "date": games["GAME_DATE_h"],
            "home_id": games["TEAM_ID_h"],
            "away_id": games["TEAM_ID_a"],
            "home_pts": games["PTS_h"].astype(float),
            "away_pts": games["PTS_a"].astype(float),
            "home_fit": games["PTS_FIT_h"].astype(float),
            "away_fit": games["PTS_FIT_a"].astype(float),
            "poss": (games["poss_h"] + games["poss_a"]) / 2,
            "home_b2b": games["b2b_h"].astype(float),
            "away_b2b": games["b2b_a"].astype(float),
        }
    )


def _ridge(X: np.ndarray, y: np.ndarray, w: np.ndarray, lam: np.ndarray, b0: np.ndarray | None = None) -> np.ndarray:
    """Ridge ponderado que encoge cada coeficiente hacia b0 (0 si no se da)."""
    A = X.T @ (w[:, None] * X) + np.diag(lam)
    rhs = X.T @ (w * y) + (lam * b0 if b0 is not None else 0)
    return np.linalg.solve(A, rhs)


@dataclass(frozen=True)
class TeamPrior:
    """Ratings de partida de un equipo (normalmente los de la temporada anterior, regresados a la media)."""
    off: float
    deff: float
    pace: float


class TeamModel:
    def __init__(self, team_logs: pd.DataFrame, asof: pd.Timestamp, half_life_days: float = 45.0,
                 team_ridge: float = 8.0, b2b_ridge: float = 40.0, prior: dict[int, TeamPrior] | None = None,
                 prior_ridge: float = 0.0, blowout_weight: float = 1.0, min_games: int = 30):
        """prior + prior_ridge: los ratings se encogen hacia los de la temporada anterior en vez de hacia la media
        (pesa como prior_ridge partidos; útil a principio de temporada). blowout_weight: peso de los partidos
        decididos por más de 20 puntos (minutos de la basura)."""
        games = prepare_games(team_logs)
        games = games[games["date"] < asof]
        if len(games) < min_games:
            raise ValueError(f"Muy pocos partidos jugados ({len(games)}) para ajustar el modelo de equipos")
        self.last_game = (
            pd.concat([games[["home_id", "date"]].set_axis(["team", "date"], axis=1),
                       games[["away_id", "date"]].set_axis(["team", "date"], axis=1)])
            .groupby("team")["date"].max().to_dict()
        )
        teams = sorted(set(games["home_id"]) | set(games["away_id"]))
        self.idx = {t: i for i, t in enumerate(teams)}
        n, g = len(teams), len(games)
        age = (asof - games["date"]).dt.days.to_numpy(float)
        w_game = 0.5 ** (age / half_life_days)
        if blowout_weight != 1.0:
            w_game = w_game * np.where((games["home_pts"] - games["away_pts"]).abs().to_numpy() > 20,
                                       blowout_weight, 1.0)
        hi = games["home_id"].map(self.idx).to_numpy()
        ai = games["away_id"].map(self.idx).to_numpy()
        rows = np.arange(g)

        # --- eficiencia: 2 filas por partido (ataque local, ataque visitante)
        # columnas: 0 intercepto | 1..n ataque | n+1..2n defensa | 2n+1 local(±1) | 2n+2 ataque en b2b | 2n+3 rival en b2b
        k = 2 * n + 4
        X = np.zeros((2 * g, k))
        X[:, 0] = 1
        X[rows, 1 + hi] = 1
        X[rows, 1 + n + ai] = -1
        X[rows, 2 * n + 1] = 1
        X[rows, 2 * n + 2] = games["home_b2b"]
        X[rows, 2 * n + 3] = games["away_b2b"]
        X[g + rows, 1 + ai] = 1
        X[g + rows, 1 + n + hi] = -1
        X[g + rows, 2 * n + 1] = -1
        X[g + rows, 2 * n + 2] = games["away_b2b"]
        X[g + rows, 2 * n + 3] = games["home_b2b"]
        poss = games["poss"].to_numpy()
        y = np.concatenate([games["home_fit"].to_numpy() / poss, games["away_fit"].to_numpy() / poss]) * 100
        lam = np.full(k, team_ridge)
        lam[0] = 1e-9
        lam[2 * n + 1] = 1e-6
        lam[2 * n + 2:] = b2b_ridge
        b0 = np.zeros(k)
        b0_pace = np.zeros(n + 1)
        if prior and prior_ridge > 0:
            for t, i in self.idx.items():
                if t in prior:
                    b0[1 + i], b0[1 + n + i], b0_pace[1 + i] = prior[t].off, prior[t].deff, prior[t].pace
                    lam[1 + i] = lam[1 + n + i] = prior_ridge
        w_eff = np.concatenate([w_game, w_game])
        self.eff = _ridge(X, y, w_eff, lam, b0)
        # Influencia de cada fila (diagonal de la matriz sombrero de la ridge ponderada): el residuo dentro de la
        # muestra subestima el error de predicción de un partido nuevo; r / (1 − h) es el residuo leave-one-out.
        A_inv = np.linalg.inv(X.T @ (w_eff[:, None] * X) + np.diag(lam))
        lev = np.clip(w_eff * np.einsum("ij,jk,ik->i", X, A_inv, X), 0.0, 0.9)

        # --- ritmo: 1 fila por partido
        P = np.zeros((g, n + 1))
        P[:, 0] = 1
        P[rows, 1 + hi] += 1
        P[rows, 1 + ai] += 1
        lam_p = np.full(n + 1, team_ridge)
        lam_p[0] = 1e-9
        if prior and prior_ridge > 0:
            lam_p[1:] = np.where(b0_pace[1:] != 0, prior_ridge, team_ridge)
        self.pace = _ridge(P, poss, w_game, lam_p, b0_pace)
        self.n = n

        # --- dispersión a partir de residuos (marcador predicho con posesiones predichas)
        pred = [self._points(h, a, hb, ab) for h, a, hb, ab in
                zip(games["home_id"], games["away_id"], games["home_b2b"], games["away_b2b"])]
        rh = (games["home_pts"].to_numpy() - np.array([p[0] for p in pred])) / (1 - lev[:g])
        ra = (games["away_pts"].to_numpy() - np.array([p[1] for p in pred])) / (1 - lev[g:])
        wn = w_game / w_game.sum()
        var_h, var_a = np.sum(wn * rh ** 2), np.sum(wn * ra ** 2)
        cov = np.sum(wn * rh * ra)
        var_team = (g * (var_h + var_a) / 2 + PRIOR_GAMES * PRIOR_TEAM_SD ** 2) / (g + PRIOR_GAMES)
        rho_data = cov / math.sqrt(var_h * var_a)
        self.sd = math.sqrt(var_team)
        self.rho = (g * rho_data + PRIOR_GAMES * PRIOR_RHO) / (g + PRIOR_GAMES)
        self.games_used = g

    def priors(self, regress: float) -> dict[int, TeamPrior]:
        """Ratings actuales multiplicados por `regress` (0 = media de la liga), para la temporada siguiente."""
        n = self.n
        return {t: TeamPrior(regress * self.eff[1 + i], regress * self.eff[1 + n + i], regress * self.pace[1 + i])
                for t, i in self.idx.items()}

    @property
    def home_advantage_pts(self) -> float:
        """Ventaja de campo en puntos de margen a ritmo medio."""
        return 2 * self.eff[2 * self.n + 1] * self.pace[0] / 100

    def _points(self, home_id: int, away_id: int, home_b2b: float, away_b2b: float) -> tuple[float, float]:
        n, e = self.n, self.eff
        h, a = self.idx[home_id], self.idx[away_id]
        poss = self.pace[0] + self.pace[1 + h] + self.pace[1 + a]
        ppp_h = e[0] + e[1 + h] - e[1 + n + a] + e[2 * n + 1] + e[2 * n + 2] * home_b2b + e[2 * n + 3] * away_b2b
        ppp_a = e[0] + e[1 + a] - e[1 + n + h] - e[2 * n + 1] + e[2 * n + 2] * away_b2b + e[2 * n + 3] * home_b2b
        return ppp_h * poss / 100, ppp_a * poss / 100

    def is_b2b(self, team_id: int, game_date_et: pd.Timestamp) -> bool:
        last = self.last_game.get(team_id)
        return last is not None and (game_date_et.normalize() - last).days == 1

    def predict(self, home_id: int, away_id: int, game_date_et: pd.Timestamp) -> GamePrediction:
        hp, ap = self._points(home_id, away_id, float(self.is_b2b(home_id, game_date_et)),
                              float(self.is_b2b(away_id, game_date_et)))
        return GamePrediction(hp, ap, self.sd, self.rho)

    def ratings(self, teams: pd.DataFrame) -> pd.DataFrame:
        """Tabla de ratings (ataque, defensa, neto, ritmo) para inspección."""
        n, e = self.n, self.eff
        rows = []
        for _, t in teams.iterrows():
            i = self.idx.get(t["team_id"])
            if i is None:
                continue
            rows.append({"equipo": t["tri"], "ORtg": e[0] + e[1 + i], "DRtg": e[0] - e[1 + n + i],
                         "Net": e[1 + i] + e[1 + n + i], "ritmo": self.pace[0] + 2 * self.pace[1 + i]})
        return pd.DataFrame(rows).sort_values("Net", ascending=False).reset_index(drop=True)
