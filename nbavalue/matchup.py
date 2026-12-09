"""Estadísticas de enfrentamiento: medias de cada equipo, lo que concede a sus rivales y rankings."""

from __future__ import annotations

import pandas as pd

# Estadísticas que se comparan (columnas de los game logs)
STATS = ["PTS", "REB", "AST", "FG3M", "STL", "BLK", "TOV"]
SHRINK_GAMES = 15  # partidos de "prior" hacia la media de liga al calcular cuánto concede un equipo


class MatchupStats:
    def __init__(self, team_logs: pd.DataFrame, asof: pd.Timestamp):
        logs = team_logs[team_logs["GAME_DATE"] < asof]
        opp = logs[["GAME_ID", "TEAM_ID"] + STATS].rename(columns={"TEAM_ID": "OPP_ID", **{s: f"OPP_{s}" for s in STATS}})
        g = logs.merge(opp, on="GAME_ID")
        g = g[g["TEAM_ID"] != g["OPP_ID"]].sort_values("GAME_DATE")
        self.league = {s: float(logs[s].mean()) for s in STATS}
        rows = {}
        for tid, t in g.groupby("TEAM_ID"):
            last10 = t.tail(10)
            row = {"games": len(t), "wins": int((t["WL"] == "W").sum()), "losses": int((t["WL"] == "L").sum()),
                   "pts": t["PTS"].mean(), "pts_allowed": t["OPP_PTS"].mean(),
                   "pts_l10": last10["PTS"].mean(), "pts_allowed_l10": last10["OPP_PTS"].mean(),
                   "wins_l10": int((last10["WL"] == "W").sum())}
            for s in STATS:
                row[f"{s}_for"] = t[s].mean()
                row[f"{s}_allowed"] = t[f"OPP_{s}"].mean()
            rows[tid] = row
        self.teams = pd.DataFrame.from_dict(rows, orient="index")

    def allowed_factor(self, team_id: int, cols: list[str]) -> float:
        """Cuánto concede el equipo en esas estadísticas respecto a la media de liga (1.06 = 6 % más)."""
        if team_id not in self.teams.index:
            return 1.0
        t = self.teams.loc[team_id]
        raw = sum(t[f"{c}_allowed"] for c in cols) / sum(self.league[c] for c in cols)
        return 1.0 + (raw - 1.0) * t["games"] / (t["games"] + SHRINK_GAMES)

    def allowed_rank(self, team_id: int, cols: list[str]) -> int:
        """Puesto defensivo en esas estadísticas: 1 = el que menos concede."""
        allowed = sum(self.teams[f"{c}_allowed"] for c in cols)
        return int(allowed.rank(method="min").get(team_id, 0))

    def card(self, team_id: int) -> dict:
        t = self.teams.loc[team_id]
        rank_def = self.teams["pts_allowed"].rank(method="min")
        rank_off = self.teams["pts"].rank(ascending=False, method="min")
        n10 = min(10, int(t["games"]))
        out = {
            "balance": f"{int(t['wins'])}-{int(t['losses'])}", "ult10": f"{int(t['wins_l10'])}-{n10 - int(t['wins_l10'])}",
            "pts": round(t["pts"], 1), "pts_rank": int(rank_off[team_id]),
            "pts_allowed": round(t["pts_allowed"], 1), "pts_allowed_rank": int(rank_def[team_id]),
            "pts_l10": round(t["pts_l10"], 1), "pts_allowed_l10": round(t["pts_allowed_l10"], 1),
        }
        for s in ("REB", "AST", "FG3M"):
            out[f"{s}_allowed"] = round(t[f"{s}_allowed"], 1)
            out[f"{s}_allowed_rank"] = self.allowed_rank(team_id, [s])
        return out
