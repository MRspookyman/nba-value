"""Datos NBA desde la API pública de ESPN: calendario, resultados, cajas de equipos y jugadores y líneas de cierre.

ESPN responde también desde servidores en la nube (GitHub Actions), donde stats.nba.com no responde. Cada partido
terminado se guarda en la caché local para siempre.
"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pandas as pd
import requests

from .store import Store

BASE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
HEADERS = {"User-Agent": "Mozilla/5.0"}
REGULAR_SEASON = 2
FOREVER = 10 * 365 * 86400
_STATE = {"pre": 1, "in": 2, "post": 3}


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
    cached = store.cache_get(key, FOREVER)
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
    cached = store.cache_get(key, FOREVER)
    if cached is not None:
        return cached or None
    raw = _get(f"{BASE}/summary", event=event_id)
    parsed = parse_summary(event_id, raw)
    store.cache_put(key, parsed or {})
    _put_result(store, event_id, raw)
    return parsed


def season_games(store: Store, season: str, log=print, skip=frozenset()) -> list[dict]:
    """Partidos terminados de la temporada regular con estadísticas y líneas (sin los de `skip`)."""
    days = season_dates(season)
    ids: list[str] = []
    for i, d in enumerate(days):
        ids += [e for e in _event_ids(store, d) if e not in skip]
        if log and i % 30 == 29:
            log(f"  calendario ESPN: {d} ({len(ids)} partidos)")
    games: list[dict] = []
    # La caché SQLite no admite varios hilos: se descargan en paralelo y se guardan desde el hilo principal.
    todo = [e for e in ids if store.cache_get(f"espn:summary2:{e}", FOREVER) is None]
    if log and todo:
        log(f"  {len(ids)} partidos; {len(todo)} sin descargar")
    with ThreadPoolExecutor(8) as pool:
        for n, (e, raw) in enumerate(pool.map(_fetch_summary, todo), 1):
            store.cache_put(f"espn:summary2:{e}", parse_summary(e, raw) or {})
            if (res := parse_result(raw)) is not None:
                _put_result(store, e, res)
            if log and n % 200 == 0:
                log(f"  descargados {n}/{len(todo)}")
    for e in ids:
        g = _summary(store, e)
        if g:
            games.append(g)
    return games


def _fetch_summary(event_id: str) -> tuple[str, dict]:
    return event_id, _get(f"{BASE}/summary", event=event_id)


# ------------------------------------------------------------- resultados para liquidar
def parse_result(data: dict) -> dict | None:
    """Resultado de un partido terminado: puntos, cuartos, prórroga y máxima ventaja de cada equipo.

    `max_lead` sale de la jugada a jugada. Si ESPN no la trae, no hay `max_lead` sino `max_lead_aprox`: la mayor
    ventaja al final de cada periodo, cota inferior de la máxima (la oferta +20 solo se da por cobrada si llega a 20;
    si no, se liquida a mano). Claves por id de equipo como texto (formato JSON). None si el partido no ha terminado."""
    comp = ((data.get("header") or {}).get("competitions") or [{}])[0]
    if not (((comp.get("status") or {}).get("type") or {}).get("completed")):
        return None
    side, pts, quarters, overtime = {}, {}, {}, {}
    for c in comp.get("competitors") or []:
        tid = str((c.get("team") or {}).get("id"))
        lines = [_num(x.get("displayValue", x.get("value"))) for x in c.get("linescores") or []]
        score = _num(c.get("score"))
        if len(lines) < 4 or None in lines or score is None:
            return None
        side[c.get("homeAway")] = tid
        pts[tid], quarters[tid], overtime[tid] = int(score), [int(v) for v in lines[:4]], int(sum(lines[4:]))
    if set(side) != {"home", "away"}:
        return None
    h, a = side["home"], side["away"]
    margins = []
    hs = as_ = 0.0
    for p in data.get("plays") or []:  # marcador tras cada jugada; si falta, sigue el anterior
        hs = _num(p.get("homeScore")) if _num(p.get("homeScore")) is not None else hs
        as_ = _num(p.get("awayScore")) if _num(p.get("awayScore")) is not None else as_
        margins.append(hs - as_)
    key = "max_lead"
    if not margins:  # sin jugada a jugada: ventaja al final de cada periodo (cota inferior de la máxima)
        key = "max_lead_aprox"
        ch = ca = 0
        for qh, qa in zip(quarters[h] + [overtime[h]], quarters[a] + [overtime[a]]):
            ch, ca = ch + qh, ca + qa
            margins.append(ch - ca)
    return {"inicio_utc": pd.Timestamp(comp.get("date")).isoformat(), "pts": pts, "quarters": quarters,
            "overtime": overtime, key: {h: int(max(0, max(margins))), a: int(max(0, -min(margins)))}}


# Resultado sin jugada a jugada (`max_lead_aprox`): ESPN a veces la publica horas después. Se guarda poco tiempo para
# volver a pedirlo; si se guardara para siempre, la oferta +20 de una apuesta perdida no se podría comprobar nunca.
APROX_RETRY_S = 6 * 3600


def _put_result(store: Store, event_id: str, res: dict) -> None:
    """Los resultados con jugada a jugada se guardan para siempre; los aproximados, con otra clave y APROX_RETRY_S."""
    store.cache_put(f"espn:result:{event_id}" if "max_lead" in res else f"espn:result_aprox:{event_id}", res)


def _cached_result(store: Store, event_id: str) -> dict | None:
    full = store.cache_get(f"espn:result:{event_id}", FOREVER)
    if full is not None and "max_lead" in full:  # los de antes de APROX_RETRY_S podían ser aproximados: se repiten
        return full
    return store.cache_get(f"espn:result_aprox:{event_id}", APROX_RETRY_S)


def results(store: Store, event_ids: list[str]) -> dict[str, dict]:
    """Resultados de los partidos terminados de la lista (`_put_result`: los completos se guardan para siempre)."""
    out = {e: r for e in event_ids if (r := _cached_result(store, e)) is not None}
    todo = [e for e in event_ids if e not in out]
    with ThreadPoolExecutor(8) as pool:
        for e, raw in pool.map(_fetch_summary, todo):
            res = parse_result(raw)
            if res is not None:
                _put_result(store, e, res)
                out[e] = res
    return out


# ------------------------------------------------------------- calendario
def teams() -> list[dict]:
    """Los 30 equipos: id, abreviatura y apodo ("Lakers", "Trail Blazers")."""
    data = _get(f"{BASE}/teams")
    out = []
    for lg in (data.get("sports") or [{}])[0].get("leagues") or []:
        for t in lg.get("teams") or []:
            t = t.get("team") or {}
            out.append({"id": int(t["id"]), "abbr": t.get("abbreviation"), "nick": t.get("name")})
    return out


def season_events(season: str) -> list[dict]:
    """Todos los partidos de la temporada publicados (de septiembre a junio, un mes por petición)."""
    start = int(season[:4])
    months = [(start, m) for m in range(9, 13)] + [(start + 1, m) for m in range(1, 7)]
    seen, out = set(), []
    for y, m in months:
        for ev in _get(f"{BASE}/scoreboard", dates=f"{y}{m:02d}", limit=1000).get("events") or []:
            if ev["id"] in seen:
                continue
            seen.add(ev["id"])
            comp = (ev.get("competitions") or [{}])[0]
            st = (ev.get("status") or comp.get("status") or {}).get("type") or {}
            row = {"event_id": str(ev["id"]), "date_utc": ev.get("date") or comp.get("date"),
                   "season_type": (ev.get("season") or {}).get("type"),
                   "state": _STATE.get(st.get("state"), 1), "completed": bool(st.get("completed"))}
            for c in comp.get("competitors") or []:
                team = c.get("team") or {}
                side = c.get("homeAway")
                row.update({f"{side}_id": int(team.get("id") or 0), f"{side}_abbr": team.get("abbreviation"),
                            f"{side}_nick": team.get("name")})
            out.append(row)
    return out


_ATHLETE_ID = re.compile(r"/(?:id|full)/(\d+)")


def athlete_id(athlete: dict) -> int | None:
    """Id de ESPN de un jugador del parte de lesiones (viene en el enlace de su ficha o en la foto)."""
    if athlete.get("id"):
        return int(athlete["id"])
    hrefs = [ln.get("href") or "" for ln in athlete.get("links") or []] + [(athlete.get("headshot") or {}).get("href") or ""]
    for h in hrefs:
        if m := _ATHLETE_ID.search(h):
            return int(m.group(1))
    return None


# ------------------------------------------------------------- game logs
def _et_date(date_utc: str) -> pd.Timestamp:
    return pd.Timestamp(date_utc).tz_convert("America/New_York").tz_localize(None).normalize()


def player_logs_from_games(games: list[dict], players: pd.DataFrame) -> pd.DataFrame:
    """Game logs de jugadores (los que jugaron) con columnas al estilo nba_api e ids de ESPN.

    players: caja de jugadores con el formato de export() (event_id, team_id, player_id, name, MIN, PTS, …)."""
    cols = ["GAME_ID", "GAME_DATE", "TEAM_ID", "PLAYER_ID", "PLAYER_NAME", "STARTER"] + PLAYER_STATS
    if players.empty:
        return pd.DataFrame(columns=cols)
    p = players.rename(columns={"event_id": "GAME_ID", "team_id": "TEAM_ID", "player_id": "PLAYER_ID",
                                "name": "PLAYER_NAME", "starter": "STARTER", "3PTM": "FG3M", "3PTA": "FG3A",
                                "PM": "PLUS_MINUS"})
    for c in PLAYER_STATS:
        p[c] = pd.to_numeric(p[c], errors="coerce").fillna(0.0) if c in p else 0.0
    p["REB"] = p["OREB"] + p["DREB"]
    p["GAME_ID"] = p["GAME_ID"].astype(str)
    p["TEAM_ID"], p["PLAYER_ID"] = p["TEAM_ID"].astype(int), p["PLAYER_ID"].astype(int)
    p["STARTER"] = p["STARTER"].astype(bool) if "STARTER" in p else False
    dates = {g["event_id"]: _et_date(g["date_utc"]) for g in games}
    p["GAME_DATE"] = pd.to_datetime(p["GAME_ID"].map(dates))
    p = p[(p["MIN"] > 0) & p["GAME_DATE"].notna()]
    return p[cols].reset_index(drop=True)


PLAYER_STATS = ["MIN", "PTS", "FGM", "FGA", "FG3M", "FG3A", "FTM", "FTA", "OREB", "DREB", "REB", "AST", "STL",
                "BLK", "TOV", "PF", "PLUS_MINUS"]
TEAM_FROM_PLAYERS = ["FGM", "FG3M", "FTM", "DREB", "REB", "AST", "STL", "BLK", "PF"]


def team_logs_from_games(games: list[dict], player_logs: pd.DataFrame | None = None) -> pd.DataFrame:
    """Game logs por equipo con el formato de nba_api: GAME_ID, GAME_DATE (fecha del este), TEAM_ID, MATCHUP
    ("BOS vs. LAL" en casa, "LAL @ BOS" fuera), PTS, WL, FGA, FTA, OREB, TOV y, si se dan los game logs de
    jugadores, sus sumas por equipo (REB, AST, FG3M, STL, BLK, …)."""
    rows = []
    for g in games:
        d = _et_date(g["date_utc"])
        h, a = g["teams"]["home"], g["teams"]["away"]
        for me, opp, sep in ((h, a, " vs. "), (a, h, " @ ")):
            rows.append({"GAME_ID": g["event_id"], "GAME_DATE": d, "TEAM_ID": me["id"],
                         "MATCHUP": f"{me['abbr']}{sep}{opp['abbr']}", "PTS": me["pts"],
                         "WL": "W" if me["pts"] > opp["pts"] else "L", **g["box"][str(me["id"])]})
    df = pd.DataFrame(rows)
    if player_logs is not None and not df.empty:
        sums = player_logs.groupby(["GAME_ID", "TEAM_ID"])[TEAM_FROM_PLAYERS].sum().reset_index()
        df = df.merge(sums, on=["GAME_ID", "TEAM_ID"], how="left")
    return df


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
