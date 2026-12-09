"""Resultados, estadísticas de equipo y líneas de apuestas de partidos pasados desde la API pública de ESPN.

Sirve para el backtest: ESPN responde también desde servidores en la nube (GitHub Actions), donde stats.nba.com
no responde. Cada partido terminado se guarda en la caché local para siempre.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pandas as pd
import requests

from .store import Store

BASE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
HEADERS = {"User-Agent": "Mozilla/5.0"}
REGULAR_SEASON = 2


def _get(url: str, **params) -> dict:
    last: Exception | None = None
    for _ in range(4):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=30)
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as exc:
            last = exc
    raise RuntimeError(f"ESPN no responde: {url} {params}: {last}")


def season_dates(season: str, today: date | None = None) -> list[date]:
    """Días de la temporada regular "2025-26": de octubre a abril, hasta ayer."""
    start_year = int(season[:4])
    first, last = date(start_year, 10, 1), date(start_year + 1, 4, 30)
    last = min(last, (today or date.today()) - timedelta(days=1))
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


def _event_ids(store: Store, day: date) -> list[str]:
    key = f"espn:scoreboard:{day:%Y%m%d}"
    cached = store.cache_get(key, 10 * 365 * 86400)
    if cached is not None:
        return cached
    data = _get(f"{BASE}/scoreboard", dates=f"{day:%Y%m%d}", limit=100)
    ids, finished = [], True
    for ev in data.get("events") or []:
        if ((ev.get("season") or {}).get("type")) != REGULAR_SEASON:
            continue
        if not (((ev.get("status") or {}).get("type") or {}).get("completed")):
            finished = False
            continue
        ids.append(str(ev["id"]))
    if finished:  # un día con partidos sin terminar se vuelve a pedir la próxima vez
        store.cache_put(key, ids)
    return ids


def _stat(stats: list[dict], *names: str) -> str | None:
    for n in names:
        for s in stats:
            if s.get("name") == n or s.get("label") == n or s.get("abbreviation") == n:
                return s.get("displayValue")
    return None


def _attempts(v: str | None) -> float | None:
    """"40-88" -> 88."""
    if not v or "-" not in v:
        return None
    return float(v.split("-")[1])


def _american(ml) -> float | None:
    try:
        ml = float(ml)
    except (TypeError, ValueError):
        return None
    if ml == 0:
        return None
    return 1 + ml / 100 if ml > 0 else 1 + 100 / abs(ml)


def _num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def parse_summary(event_id: str, data: dict) -> dict | None:
    """Resumen de un partido: equipos, puntos, posesiones y líneas (spread, total y moneyline de cierre)."""
    comp = ((data.get("header") or {}).get("competitions") or [{}])[0]
    teams = {}
    for c in comp.get("competitors") or []:
        side = c.get("homeAway")
        team = c.get("team") or {}
        teams[side] = {"id": int(team.get("id")), "abbr": team.get("abbreviation"), "pts": _num(c.get("score"))}
    if set(teams) != {"home", "away"} or any(t["pts"] is None for t in teams.values()):
        return None
    box = {}  # clave: id del equipo como texto (así sobrevive a la caché JSON)
    for t in (data.get("boxscore") or {}).get("teams") or []:
        tid = int((t.get("team") or {}).get("id"))
        st = t.get("statistics") or []
        fga = _attempts(_stat(st, "fieldGoalsMade-fieldGoalsAttempted", "FG"))
        fta = _attempts(_stat(st, "freeThrowsMade-freeThrowsAttempted", "FT"))
        oreb = _num(_stat(st, "offensiveRebounds", "OR", "Offensive Rebounds"))
        tov = _num(_stat(st, "totalTurnovers", "turnovers", "TO", "Turnovers"))
        if None not in (fga, fta, oreb, tov):
            box[str(tid)] = {"FGA": fga, "FTA": fta, "OREB": oreb, "TOV": tov}
    if len(box) != 2:
        return None
    out = {"event_id": event_id, "date_utc": comp.get("date"), "teams": teams, "box": box,
           "players": parse_players(data),
           "spread_home": None, "total": None, "ml_home": None, "ml_away": None, "provider": None}
    for pc in data.get("pickcenter") or []:
        total = _num(pc.get("overUnder"))
        spread = _num(pc.get("spread"))
        details = (pc.get("details") or "").strip()
        home_odds, away_odds = pc.get("homeTeamOdds") or {}, pc.get("awayTeamOdds") or {}
        home_line = None
        if details.upper() in ("EVEN", "PK", "PICK"):
            home_line = 0.0
        elif spread is not None:
            fav = details.split()[0] if details else None
            if fav == teams["home"]["abbr"] or (fav is None and home_odds.get("favorite")):
                home_line = -abs(spread)
            elif fav == teams["away"]["abbr"] or (fav is None and away_odds.get("favorite")):
                home_line = abs(spread)
        if total is None and home_line is None:
            continue
        out.update({"spread_home": home_line, "total": total, "provider": (pc.get("provider") or {}).get("name"),
                    "ml_home": _american(home_odds.get("moneyLine")), "ml_away": _american(away_odds.get("moneyLine"))})
        break
    return out


# Columnas de la caja de jugadores de ESPN (por "key" o por etiqueta) -> nombre interno
_PLAYER_COLS = {
    "minutes": "MIN", "MIN": "MIN", "points": "PTS", "PTS": "PTS",
    "fieldGoalsMade-fieldGoalsAttempted": "FG", "FG": "FG",
    "freeThrowsMade-freeThrowsAttempted": "FT", "FT": "FT",
    "threePointFieldGoalsMade-threePointFieldGoalsAttempted": "3PT", "3PT": "3PT",
    "offensiveRebounds": "OREB", "OREB": "OREB", "defensiveRebounds": "DREB", "DREB": "DREB",
    "assists": "AST", "AST": "AST", "steals": "STL", "STL": "STL", "blocks": "BLK", "BLK": "BLK",
    "turnovers": "TOV", "TO": "TOV", "fouls": "PF", "PF": "PF", "plusMinus": "PM", "+/-": "PM",
}


def parse_players(data: dict) -> list[dict]:
    """Caja de jugadores: minutos y estadísticas de cada uno (los que no jugaron, con MIN = 0)."""
    out = []
    for team in (data.get("boxscore") or {}).get("players") or []:
        tid = int((team.get("team") or {}).get("id"))
        for block in team.get("statistics") or []:
            names = block.get("keys") or block.get("labels") or block.get("names") or []
            cols = [_PLAYER_COLS.get(n) for n in names]
            for a in block.get("athletes") or []:
                ath = a.get("athlete") or {}
                row = {"team_id": tid, "player_id": int(ath.get("id") or 0), "name": ath.get("displayName"),
                       "starter": bool(a.get("starter")), "MIN": 0.0}
                for c, v in zip(cols, a.get("stats") or []):
                    if c is None:
                        continue
                    if c in ("FG", "FT", "3PT"):
                        made, _, att = str(v).partition("-")
                        row[f"{c}M"], row[f"{c}A"] = _num(made) or 0.0, _num(att) or 0.0
                    else:
                        row[c] = _num(v) or 0.0
                if a.get("didNotPlay"):
                    row["MIN"] = 0.0
                out.append(row)
    return out


def _summary(store: Store, event_id: str) -> dict | None:
    key = f"espn:summary2:{event_id}"
    cached = store.cache_get(key, 10 * 365 * 86400)
    if cached is not None:
        return cached or None
    parsed = parse_summary(event_id, _get(f"{BASE}/summary", event=event_id))
    store.cache_put(key, parsed or {})
    return parsed


def season_games(store: Store, season: str, log=print) -> list[dict]:
    """Todos los partidos terminados de la temporada regular con estadísticas y líneas."""
    days = season_dates(season)
    ids: list[str] = []
    for i, d in enumerate(days):
        ids += _event_ids(store, d)
        if log and i % 30 == 29:
            log(f"  calendario ESPN: {d} ({len(ids)} partidos)")
    games: list[dict] = []
    # La caché SQLite no admite varios hilos: se descargan en paralelo y se guardan desde el hilo principal.
    todo = [e for e in ids if store.cache_get(f"espn:summary2:{e}", 10 * 365 * 86400) is None]
    if log:
        log(f"  {len(ids)} partidos; {len(todo)} sin descargar")

    def fetch(e: str):
        return e, _get(f"{BASE}/summary", event=e)

    with ThreadPoolExecutor(8) as pool:
        for n, (e, raw) in enumerate(pool.map(fetch, todo), 1):
            store.cache_put(f"espn:summary2:{e}", parse_summary(e, raw) or {})
            if log and n % 200 == 0:
                log(f"  descargados {n}/{len(todo)}")
    for e in ids:
        g = _summary(store, e)
        if g:
            games.append(g)
    return games


def team_logs_from_games(games: list[dict]) -> pd.DataFrame:
    """Game logs por equipo con el mismo formato que nba_api (lo que necesita TeamModel)."""
    rows = []
    for g in games:
        d = pd.Timestamp(g["date_utc"]).tz_convert("America/New_York").tz_localize(None).normalize()
        h, a = g["teams"]["home"], g["teams"]["away"]
        for me, opp, sep in ((h, a, " vs. "), (a, h, " @ ")):
            rows.append({"GAME_ID": g["event_id"], "GAME_DATE": d, "TEAM_ID": me["id"],
                         "MATCHUP": f"{me['abbr']}{sep}{opp['abbr']}", "PTS": me["pts"], **g["box"][str(me["id"])]})
    return pd.DataFrame(rows)


# ------------------------------------------------------------- exportación a CSV
GAME_COLS = ["event_id", "date_utc", "home_id", "home_abbr", "home_pts", "away_id", "away_abbr", "away_pts",
             "spread_home", "total", "ml_home", "ml_away", "provider"]
BOX_COLS = ["FGA", "FTA", "OREB", "TOV"]


def export(games: list[dict], folder, season: str) -> None:
    """Guarda la temporada en dos CSV (partidos y jugadores) para trabajar sin conexión."""
    from pathlib import Path

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    rows, players = [], []
    for g in games:
        h, a = g["teams"]["home"], g["teams"]["away"]
        row = {"event_id": g["event_id"], "date_utc": g["date_utc"], "home_id": h["id"], "home_abbr": h["abbr"],
               "home_pts": h["pts"], "away_id": a["id"], "away_abbr": a["abbr"], "away_pts": a["pts"],
               **{k: g.get(k) for k in ("spread_home", "total", "ml_home", "ml_away", "provider")}}
        for side, t in (("home", h), ("away", a)):
            row.update({f"{side}_{k}": g["box"][str(t["id"])][k] for k in BOX_COLS})
        rows.append(row)
        players += [{"event_id": g["event_id"], **p} for p in g.get("players") or []]
    pd.DataFrame(rows).to_csv(folder / f"games_{season}.csv", index=False)
    pd.DataFrame(players).to_csv(folder / f"players_{season}.csv.gz", index=False, compression="gzip")


def load_export(folder, season: str) -> tuple[list[dict], pd.DataFrame]:
    """Inverso de export(): (partidos con el formato de season_games, caja de jugadores)."""
    from pathlib import Path

    folder = Path(folder)
    df = pd.read_csv(folder / f"games_{season}.csv", dtype={"event_id": str})
    games = []
    for r in df.to_dict(orient="records"):
        nz = lambda v: None if pd.isna(v) else v  # noqa: E731
        games.append({
            "event_id": r["event_id"], "date_utc": r["date_utc"],
            "teams": {"home": {"id": int(r["home_id"]), "abbr": r["home_abbr"], "pts": r["home_pts"]},
                      "away": {"id": int(r["away_id"]), "abbr": r["away_abbr"], "pts": r["away_pts"]}},
            "box": {str(int(r[f"{s}_id"])): {k: r[f"{s}_{k}"] for k in BOX_COLS} for s in ("home", "away")},
            **{k: nz(r[k]) for k in ("spread_home", "total", "ml_home", "ml_away", "provider")},
        })
    pp = folder / f"players_{season}.csv.gz"
    players = pd.read_csv(pp, dtype={"event_id": str}) if pp.exists() else pd.DataFrame()
    return games, players
