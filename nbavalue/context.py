"""Contexto de cada equipo para la ficha del partido: casa/fuera, descanso, últimos resultados, enfrentamientos de la
temporada y cambios de plantilla (fichajes y salidas respecto a la temporada anterior).

Es contexto para entender el precio, no una señal para apostar. En el banco de pruebas (ESTUDIO.md, 3.783 partidos
de 2021-22, 2022-23, 2025-26 y 2026-27 con línea de cierre) ninguno de estos factores gana a la línea de cierre de
forma repetible: juntos explican el 0,45 % de lo que el resultado se aparta del hándicap. El mercado ya los descuenta.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

LAST_N = 5  # últimos resultados que se enseñan
NEW_MIN = 15.0  # minutos por partido con su equipo actual para contar como fichaje relevante
GONE_MIN = 20.0  # minutos por partido con el equipo para contar como salida relevante
MAX_LISTED = 4  # fichajes / salidas que se enseñan por equipo


def _games(team_logs: pd.DataFrame, asof: pd.Timestamp) -> pd.DataFrame:
    """Una fila por equipo y partido anterior a `asof`, con rival, marcador, si fue en casa y margen."""
    logs = team_logs[team_logs["GAME_DATE"] < asof]
    opp = logs[["GAME_ID", "TEAM_ID", "PTS"]].rename(columns={"TEAM_ID": "OPP_ID", "PTS": "OPP_PTS"})
    g = logs[["GAME_ID", "GAME_DATE", "TEAM_ID", "MATCHUP", "PTS"]].merge(opp, on="GAME_ID")
    g = g[g["TEAM_ID"] != g["OPP_ID"]].copy()
    g["home"] = g["MATCHUP"].str.contains(" vs. ", regex=False)
    g["margin"] = g["PTS"] - g["OPP_PTS"]
    return g.sort_values("GAME_DATE").reset_index(drop=True)


def _roster_minutes(player_logs: pd.DataFrame | None) -> pd.DataFrame:
    """Por jugador y equipo: partidos, minutos por partido, nombre y fecha del último partido con ese equipo."""
    cols = ["PLAYER_ID", "TEAM_ID", "games", "mpg", "name", "last"]
    if player_logs is None or player_logs.empty:
        return pd.DataFrame(columns=cols)
    p = player_logs[player_logs["MIN"] > 0]
    agg = p.groupby(["PLAYER_ID", "TEAM_ID"]).agg(games=("MIN", "size"), mpg=("MIN", "mean"),
                                                  name=("PLAYER_NAME", "last"), last=("GAME_DATE", "max"))
    return agg.reset_index()[cols]


class TeamContext:
    def __init__(self, team_logs: pd.DataFrame, player_logs: pd.DataFrame | None,
                 prev_player_logs: pd.DataFrame | None, tri: dict[int, str], asof: pd.Timestamp):
        self.tri = tri
        self.g = _games(team_logs, asof)
        cur = player_logs[player_logs["GAME_DATE"] < asof] if player_logs is not None and not player_logs.empty \
            else None
        self.cur = _roster_minutes(cur)
        self.prev = _roster_minutes(prev_player_logs)
        # equipo actual de cada jugador = el de su último partido de esta temporada
        self.current_team = (self.cur.sort_values("last").groupby("PLAYER_ID")["TEAM_ID"].last().to_dict()
                             if not self.cur.empty else {})
        # equipo de cada jugador al acabar la temporada anterior
        self.prev_team = (self.prev.sort_values("last").groupby("PLAYER_ID")["TEAM_ID"].last().to_dict()
                          if not self.prev.empty else {})

    def _t(self, team_id) -> str:
        return self.tri.get(int(team_id), str(team_id)) if team_id is not None else ""

    # ------------------------------------------------------------- resultados
    def split(self, team_id: int, home: bool) -> dict | None:
        """Balance y margen medio de la temporada jugando en casa (home=True) o fuera."""
        t = self.g[(self.g["TEAM_ID"] == team_id) & (self.g["home"] == home)]
        if t.empty:
            return None
        w = int((t["margin"] > 0).sum())
        return {"balance": f"{w}-{len(t) - w}", "margen": round(float(t["margin"].mean()), 1)}

    def rest(self, team_id: int, day: pd.Timestamp) -> dict:
        """Días de descanso antes del partido de `day` (0 = back-to-back) y partidos en los 7 días anteriores."""
        t = self.g[(self.g["TEAM_ID"] == team_id) & (self.g["GAME_DATE"] < day)]
        if t.empty:
            return {"dias": None, "ult7": 0}
        last = t["GAME_DATE"].max()
        return {"dias": int((day - last).days) - 1,
                "ult7": int((t["GAME_DATE"] >= day - pd.Timedelta(days=7)).sum())}

    def last(self, team_id: int, n: int = LAST_N) -> list[dict]:
        t = self.g[self.g["TEAM_ID"] == team_id].tail(n)
        return [{"fecha": r.GAME_DATE.strftime("%d/%m"), "rival": self._t(r.OPP_ID), "casa": bool(r.home),
                 "res": "G" if r.margin > 0 else "P", "marcador": f"{int(r.PTS)}-{int(r.OPP_PTS)}"}
                for r in t.itertuples()][::-1]  # el más reciente primero

    def h2h(self, team_id: int, opp_id: int) -> list[dict]:
        """Enfrentamientos de esta temporada entre los dos equipos (desde el punto de vista de `team_id`)."""
        t = self.g[(self.g["TEAM_ID"] == team_id) & (self.g["OPP_ID"] == opp_id)]
        return [{"fecha": r.GAME_DATE.strftime("%d/%m"), "local": self._t(team_id if r.home else opp_id),
                 "ganador": self._t(team_id if r.margin > 0 else opp_id),
                 "marcador": f"{int(r.PTS)}-{int(r.OPP_PTS)}" if r.home else f"{int(r.OPP_PTS)}-{int(r.PTS)}"}
                for r in t.itertuples()][::-1]

    # ---------------------------------------------------------------- plantilla
    def roster(self, team_id: int) -> dict:
        """Fichajes (juegan ahora aquí con ≥ NEW_MIN minutos y la temporada pasada acabaron en otro equipo o no
        jugaron), salidas (≥ GONE_MIN minutos aquí la temporada pasada o esta, y ahora juegan en otro equipo o no han
        jugado) y continuidad (parte de los minutos de esta temporada de jugadores que ya estaban)."""
        mine = self.cur[self.cur["TEAM_ID"] == team_id]
        out = {"fichajes": [], "salidas": [], "continuidad": None}
        if mine.empty:
            return out
        here = mine[np.array([self.current_team.get(pid) == team_id for pid in mine["PLAYER_ID"]], dtype=bool)]
        if not self.prev.empty:
            stayed = np.array([self.prev_team.get(pid) == team_id for pid in mine["PLAYER_ID"]], dtype=bool)
            mins = mine["games"] * mine["mpg"]
            out["continuidad"] = round(float(mins[stayed].sum() / mins.sum()), 2) if mins.sum() else None
        # Sin la temporada pasada no se sabe quién ha llegado: no se enseñan fichajes
        moved = np.array([not self.prev.empty and self.prev_team.get(pid) != team_id for pid in here["PLAYER_ID"]],
                         dtype=bool)
        new = here[(here["mpg"] >= NEW_MIN).to_numpy() & moved]
        for r in new.sort_values("mpg", ascending=False).head(MAX_LISTED).itertuples():
            before = self._earlier_team(r.PLAYER_ID, team_id)
            out["fichajes"].append({"jugador": r.name, "min": round(float(r.mpg), 1),
                                    "antes": self._t(before) if before is not None
                                    else "no jugó la temporada pasada"})
        # salidas: estaban la temporada pasada (o al principio de esta) y ya no juegan aquí
        gone = []
        if not self.prev.empty:
            last_season = self.prev[(self.prev["TEAM_ID"] == team_id) & (self.prev["mpg"] >= GONE_MIN)]
            for r in last_season.itertuples():
                if self.prev_team.get(r.PLAYER_ID) == team_id and self.current_team.get(r.PLAYER_ID) != team_id:
                    gone.append((r.mpg, r.name, self.current_team.get(r.PLAYER_ID)))
        left = np.array([self.current_team.get(pid) != team_id for pid in mine["PLAYER_ID"]], dtype=bool)
        this_season = mine[(mine["mpg"] >= GONE_MIN).to_numpy() & left]
        seen = {g[1] for g in gone}
        for r in this_season.itertuples():
            if r.name not in seen:
                gone.append((r.mpg, r.name, self.current_team.get(r.PLAYER_ID)))
        for mpg, name, now in sorted(gone, reverse=True)[:MAX_LISTED]:
            out["salidas"].append({"jugador": name, "min": round(float(mpg), 1),
                                   "ahora": self._t(now) if now is not None else "sin jugar esta temporada"})
        return out

    def _earlier_team(self, player_id: int, team_id: int) -> int | None:
        """Equipo anterior del jugador: el de esta temporada antes de llegar, si lo hay; si no, el de la pasada."""
        other = self.cur[(self.cur["PLAYER_ID"] == player_id) & (self.cur["TEAM_ID"] != team_id)]
        if not other.empty:
            return int(other.sort_values("last")["TEAM_ID"].iloc[-1])
        return self.prev_team.get(player_id)

    # -------------------------------------------------------------------- ficha
    def card(self, team_id: int, opp_id: int, home: bool, day: pd.Timestamp) -> dict:
        return {"en_casa": self.split(team_id, True), "fuera": self.split(team_id, False),
                "rol_split": self.split(team_id, home), "descanso": self.rest(team_id, day),
                "ultimos": self.last(team_id), "h2h": self.h2h(team_id, opp_id), **self.roster(team_id)}
