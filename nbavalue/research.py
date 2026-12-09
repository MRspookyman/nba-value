"""Banco de pruebas del modelo de equipos con temporadas históricas (historico/, exportadas de ESPN).

Cada temporada se recorre día a día como si fuera real: el modelo de cada día solo ve los partidos anteriores.
Se comparan variantes del modelo con:
  - el resultado (error absoluto medio del margen y del total, log-loss del ganador);
  - la línea de cierre (peso óptimo del modelo: cuánto mejora la línea al moverla hacia el modelo).

Las bajas se simulan con el parte «perfecto»: jugadores habituales (2 de los últimos 4 partidos del equipo) que
no jugaron. En producción el parte de ESPN se publica antes del partido y casi siempre coincide; aquí es una
cota optimista del ajuste por lesiones.

Uso:  python -m nbavalue.research [carpeta] (compara las variantes de VARIANTS)
"""

from __future__ import annotations

import bisect
import math
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
import pandas as pd

from . import espn
from .backtest import optimal_weight
from .injuries import IMPACT_PER_GMSC, OWN_SHARE, REPLACEMENT_GMSC36, game_score
from .probability import norm_cdf
from .lineup import LINEUP_HALF_LIFE, LINEUP_PREV_SEASONS, LINEUP_RIDGE, LineupModel
from .team_model import TeamModel

SEASONS = ["2021-22", "2022-23", "2023-24", "2024-25", "2025-26", "2026-27"]
TUNE = SEASONS[:4]  # para elegir la variante
VALIDATE = SEASONS[4:]  # para comprobarla con temporadas que no se usaron al elegir
SKIP_GAMES = 100  # se evalúa desde el partido 100 de cada temporada (todas las variantes, mismos partidos)


@dataclass(frozen=True)
class Variant:
    name: str
    half_life_days: float = 45.0
    team_ridge: float = 8.0
    b2b_ridge: float = 40.0
    blowout_weight: float = 1.0
    prior_regress: float = 0.0  # 0 = sin prior de la temporada anterior
    prior_ridge: float = 0.0
    injuries: bool = False
    impact_per_gmsc: float = IMPACT_PER_GMSC
    replacement: float = REPLACEMENT_GMSC36
    own_share: float = OWN_SHARE
    roster_adjust: bool = False  # ajusta también los partidos pasados por sus bajas (ratings con plantilla completa)
    extra: dict = field(default_factory=dict, hash=False, compare=False)


# --------------------------------------------------------------- bajas simuladas
class Availability:
    """Quién jugó cada partido y la producción reciente de cada jugador, para simular el parte de lesiones."""

    def __init__(self, players: pd.DataFrame, logs: pd.DataFrame):
        p = players.copy()
        for c in ("FGM", "FGA", "FTM", "FTA", "OREB", "DREB", "STL", "AST", "BLK", "PF", "TOV", "PTS", "MIN"):
            if c not in p:
                p[c] = 0.0
        p = p.fillna(0.0)
        dates = logs.drop_duplicates("GAME_ID").set_index("GAME_ID")["GAME_DATE"]
        p["date"] = p["event_id"].map(dates)
        p = p.dropna(subset=["date"])
        played = p[p["MIN"] > 0].copy()
        played["gs"] = game_score(played)
        self.played = {(e, t): set(g["player_id"]) for (e, t), g in played.groupby(["event_id", "team_id"])}
        # por equipo: partidos en orden de fecha
        tl = logs.sort_values("GAME_DATE")
        self.team_games = {t: (list(g["GAME_DATE"]), list(g["GAME_ID"])) for t, g in tl.groupby("TEAM_ID")}
        # por jugador: fechas, game score y minutos
        played = played.sort_values("date")
        self.hist = {pid: (list(g["date"]), g["gs"].to_numpy(), g["MIN"].to_numpy())
                     for pid, g in played.groupby("player_id")}

    def missing_impact(self, event_id: str, team: int, day: pd.Timestamp, v: Variant) -> float:
        """Puntos de margen que pierde el equipo por los habituales que no jugaron (fórmula de producción)."""
        dates, gids = self.team_games.get(team, ([], []))
        k = bisect.bisect_left(dates, day)
        recent = gids[max(0, k - 4):k]
        if not recent:
            return 0.0
        counts: dict[int, int] = {}
        for g in recent:
            for pid in self.played.get((g, team), ()):
                counts[pid] = counts.get(pid, 0) + 1
        regulars = {pid for pid, c in counts.items() if c >= 2}
        absent = regulars - self.played.get((event_id, team), set())
        total = 0.0
        for pid in absent:
            d, gs, mins = self.hist[pid]
            j = bisect.bisect_left(d, day)
            if j == 0:
                continue
            gs10, m10 = gs[max(0, j - 10):j], mins[max(0, j - 10):j]
            gs36 = gs10.sum() / m10.sum() * 36
            total += v.impact_per_gmsc * max(0.0, gs36 - v.replacement) * m10.mean() / 36
        return total


# ------------------------------------------------------------------ recorrido
@dataclass
class SeasonData:
    season: str
    games: list[dict]
    logs: pd.DataFrame
    players: pd.DataFrame
    _avail: Availability | None = None

    @property
    def avail(self) -> Availability:
        if self._avail is None:
            self._avail = Availability(self.players, self.logs)
        return self._avail


def load(folder: Path, seasons=SEASONS) -> dict[str, SeasonData]:
    out = {}
    for s in seasons:
        if not (folder / f"games_{s}.csv").exists():
            continue
        games, players = espn.load_export(folder, s)
        out[s] = SeasonData(s, games, espn.team_logs_from_games(games), players)
    return out


def _model(logs: pd.DataFrame, day: pd.Timestamp, v: Variant, prior) -> TeamModel:
    return TeamModel(logs, day, half_life_days=v.half_life_days, team_ridge=v.team_ridge, b2b_ridge=v.b2b_ridge,
                     prior=prior, prior_ridge=v.prior_ridge if prior else 0.0, blowout_weight=v.blowout_weight,
                     min_games=10 if prior else 30)


def season_prior(data: dict[str, SeasonData], season: str, v: Variant):
    """Ratings finales de la temporada anterior (regresados) como punto de partida."""
    if v.prior_regress <= 0:
        return None
    i = SEASONS.index(season)
    prev = data.get(SEASONS[i - 1]) if i > 0 else None
    if prev is None:
        return None
    end = prev.logs["GAME_DATE"].max() + pd.Timedelta(days=1)
    return _model(prev.logs, end, replace(v, prior_regress=0.0), None).priors(v.prior_regress)


def adjusted_logs(sd: SeasonData, v: Variant) -> pd.DataFrame:
    """Logs con PTS_ADJ: lo que habría anotado cada equipo con su plantilla habitual completa."""
    logs = sd.logs.copy()
    imp = {(r.GAME_ID, r.TEAM_ID): sd.avail.missing_impact(r.GAME_ID, r.TEAM_ID, r.GAME_DATE, v)
           for r in logs.itertuples()}
    opp = logs.groupby("GAME_ID")["TEAM_ID"].transform(lambda s: s.iloc[::-1].to_numpy())
    mine = np.array([imp[(g, t)] for g, t in zip(logs["GAME_ID"], logs["TEAM_ID"])])
    theirs = np.array([imp[(g, t)] for g, t in zip(logs["GAME_ID"], opp)])
    logs["PTS_ADJ"] = logs["PTS"] + v.own_share * mine - (1 - v.own_share) * theirs
    return logs


def run_season(data: dict[str, SeasonData], season: str, v: Variant) -> pd.DataFrame:
    sd = data[season]
    prior = season_prior(data, season, v)
    fit_logs = adjusted_logs(sd, v) if v.roster_adjust else sd.logs
    info = {g["event_id"]: g for g in sd.games}
    order = sd.logs.sort_values("GAME_DATE").drop_duplicates("GAME_ID")[["GAME_ID", "GAME_DATE"]]
    evaluated = set(order["GAME_ID"].iloc[SKIP_GAMES:])
    rows = []
    for day, todays in order.groupby("GAME_DATE"):
        todays = [g for g in todays["GAME_ID"] if g in evaluated]
        if not todays:
            continue
        model = _model(fit_logs, day, v, prior)
        for gid in todays:
            g = info[gid]
            h, a = g["teams"]["home"], g["teams"]["away"]
            try:
                p = model.predict(h["id"], a["id"], day)
            except KeyError:
                continue
            hp, ap = p.home_pts, p.away_pts
            if v.injuries:
                ih = sd.avail.missing_impact(gid, h["id"], day, v)
                ia = sd.avail.missing_impact(gid, a["id"], day, v)
                hp, ap = hp - v.own_share * ih + (1 - v.own_share) * ia, ap - v.own_share * ia + (1 - v.own_share) * ih
            rows.append({"temporada": season, "fecha": day, "event_id": gid,
                         "margen_modelo": hp - ap, "total_modelo": hp + ap, "sd_margen": p.margin_sd,
                         "margen_linea": -g["spread_home"] if g["spread_home"] is not None else np.nan,
                         "total_linea": g["total"] if g["total"] is not None else np.nan,
                         "ml_home": g["ml_home"], "ml_away": g["ml_away"],
                         "margen_real": h["pts"] - a["pts"], "total_real": h["pts"] + a["pts"]})
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ métricas
def metrics(df: pd.DataFrame) -> dict:
    out = {"partidos": len(df),
           "mae_margen": float((df["margen_modelo"] - df["margen_real"]).abs().mean()),
           "mae_total": float((df["total_modelo"] - df["total_real"]).abs().mean()),
           "sesgo_total": float((df["total_modelo"] - df["total_real"]).mean())}
    d = df[df["margen_real"] != 0]
    p = (d["margen_modelo"] / d["sd_margen"]).map(norm_cdf).clip(1e-6, 1 - 1e-6)
    y = (d["margen_real"] > 0).astype(float)
    out["logloss"] = float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean())
    for kind in ("margen", "total"):
        x = df.dropna(subset=[f"{kind}_linea"])
        w = optimal_weight(x[f"{kind}_modelo"], x[f"{kind}_linea"], x[f"{kind}_real"])
        out[f"peso_{kind}"], out[f"se_{kind}"] = w.slope, w.se
        out[f"mae_{kind}_linea"] = float((x[f"{kind}_linea"] - x[f"{kind}_real"]).abs().mean())
        out[f"mae_{kind}_mod_l"] = float((x[f"{kind}_modelo"] - x[f"{kind}_real"]).abs().mean())
    return out


def compare(data: dict[str, SeasonData], variants: list[Variant], seasons) -> pd.DataFrame:
    rows = []
    for v in variants:
        df = pd.concat([run_season(data, s, v) for s in seasons if s in data])
        rows.append({"variante": v.name, **metrics(df)})
        print(f"  {v.name}: {rows[-1]['mae_margen']:.3f} / {rows[-1]['mae_total']:.3f} / "
              f"peso margen {rows[-1]['peso_margen']:+.2f}", file=sys.stderr, flush=True)
    return pd.DataFrame(rows).set_index("variante")


BASE = Variant("actual")


def main() -> None:
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else "historico")
    data = load(folder)
    print(f"Temporadas: {', '.join(data)}")
    print(compare(data, [BASE], [s for s in TUNE if s in data]).round(3).T.to_string())


if __name__ == "__main__":
    main()


# ------------------------------------------------------------ modelo de alineaciones
def expected_minutes(avail: Availability, team: int, event_id: str, day: pd.Timestamp,
                     players_today: set[int]) -> dict[int, float]:
    """Minutos esperados (media de sus últimos 10 partidos) de los jugadores que juegan hoy."""
    out = {}
    for pid in players_today:
        h = avail.hist.get(pid)
        j = bisect.bisect_left(h[0], day) if h else 0
        out[pid] = float(h[2][max(0, j - 10):j].mean()) if j else 8.0
    return out


def run_season_lineup(data: dict[str, SeasonData], season: str, ridge: float = LINEUP_RIDGE,
                      half_life: float = LINEUP_HALF_LIFE, prev_seasons: int = LINEUP_PREV_SEASONS) -> pd.DataFrame:
    """Margen según el modelo de alineaciones, con los jugadores que de verdad jugaron (parte «perfecto»)."""
    sd = data[season]
    i = SEASONS.index(season)
    pool = [data[s] for s in SEASONS[max(0, i - prev_seasons):i + 1] if s in data]
    players = pd.concat([s.players for s in pool])
    games = [g for s in pool for g in s.games]
    margins = {g["event_id"]: g["teams"]["home"]["pts"] - g["teams"]["away"]["pts"] for g in games}
    home = {g["event_id"]: g["teams"]["home"]["id"] for g in games}
    dates: dict = {}
    for s in pool:
        dates.update(s.logs.drop_duplicates("GAME_ID").set_index("GAME_ID")["GAME_DATE"].to_dict())
    info = {g["event_id"]: g for g in sd.games}
    order = sd.logs.sort_values("GAME_DATE").drop_duplicates("GAME_ID")[["GAME_ID", "GAME_DATE"]]
    evaluated = set(order["GAME_ID"].iloc[SKIP_GAMES:])
    out = []
    for day, todays in order.groupby("GAME_DATE"):
        todays = [g for g in todays["GAME_ID"] if g in evaluated]
        if not todays:
            continue
        m = LineupModel(players, margins, dates, home, day, ridge, half_life)
        for gid in todays:
            st = {}
            for side in ("home", "away"):
                t = info[gid]["teams"][side]["id"]
                st[side] = m.strength(expected_minutes(sd.avail, t, gid, day, sd.avail.played.get((gid, t), set())))
            out.append({"event_id": gid, "margen_alineacion": st["home"] - st["away"] + m.hca})
    return pd.DataFrame(out)
