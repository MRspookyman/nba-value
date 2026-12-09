"""Registro de apuestas: guardar, liquidar con los resultados oficiales de la NBA y medir el rendimiento."""

from __future__ import annotations

import json
import warnings
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .oddspapi import OddsPapi, OddsPapiError
from .player_model import DOUBLE_CATS, STAT_COLUMNS
from .store import Store

WON, LOST, VOID, PENDING = "ganada", "perdida", "devuelta", "pendiente"
STATUSES = (WON, LOST, VOID)
SETTLE_DELAY = pd.Timedelta(hours=3)  # un partido NBA dura ~2,5 h

_SCHEMA = """
CREATE TABLE IF NOT EXISTS bets(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  pick_id TEXT NOT NULL, created_at TEXT NOT NULL,
  partido TEXT, inicio_utc TEXT, mercado TEXT, seleccion TEXT,
  cuota REAL NOT NULL, stake REAL NOT NULL, p REAL, ev REAL, fuente TEXT, casa_ref TEXT,
  bookmaker TEXT, fixture_id TEXT, market_id TEXT, outcome_id TEXT, player_key TEXT, game_id TEXT,
  liquidacion TEXT,
  estado TEXT NOT NULL DEFAULT 'pendiente', resultado TEXT, beneficio REAL, cuota_cierre REAL, liquidada_at TEXT,
  nota TEXT, score INTEGER
)"""
# Columnas añadidas después de la primera versión de la tabla
_ADDED_COLUMNS = {"nota": "TEXT", "score": "INTEGER"}


class BetBook:
    def __init__(self, store: Store):
        self.db = store.db
        self.db.execute(_SCHEMA)
        have = {r[1] for r in self.db.execute("PRAGMA table_info(bets)")}
        for col, typ in _ADDED_COLUMNS.items():
            if col not in have:
                self.db.execute(f"ALTER TABLE bets ADD COLUMN {col} {typ}")
        self.db.commit()

    # ---------------------------------------------------------------- altas
    def add(self, pick: pd.Series, stake: float, odds: float | None) -> int:
        price = float(odds or pick["cuota"])
        p = float(pick["p"])
        nota = pick.get("nota") if isinstance(pick.get("nota"), str) else None
        score = int(pick["score"]) if pd.notna(pick.get("score")) else None
        cur = self.db.execute(
            """INSERT INTO bets(pick_id, created_at, partido, inicio_utc, mercado, seleccion, cuota, stake, p, ev,
               fuente, casa_ref, bookmaker, fixture_id, market_id, outcome_id, player_key, game_id, liquidacion,
               nota, score)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (pick["id"], _now(), pick["partido"], pick["inicio_utc"], pick["mercado"], pick["seleccion"], price,
             stake, p, p * price + float(pick.get("p_push") or 0) - 1, pick["fuente"], pick.get("casa_ref") or "",
             pick["bookmaker"], pick["fixture_id"], str(pick["market_id"]), str(pick["outcome_id"]),
             str(pick["player_key"]), str(pick["game_id"]), pick["liquidacion"], nota, score))
        self.db.commit()
        return int(cur.lastrowid)

    def set_result(self, bet_id: int, status: str, detail: str) -> None:
        row = self.db.execute("SELECT cuota, stake FROM bets WHERE id = ?", (bet_id,)).fetchone()
        if row is None:
            raise KeyError(bet_id)
        price, stake = row
        profit = {WON: stake * (price - 1), LOST: -stake, VOID: 0.0}[status]
        self.db.execute("UPDATE bets SET estado=?, resultado=?, beneficio=?, liquidada_at=? WHERE id=?",
                        (status, detail, round(profit, 2), _now(), bet_id))
        self.db.commit()

    def remove(self, bet_id: int) -> bool:
        cur = self.db.execute("DELETE FROM bets WHERE id = ?", (bet_id,))
        self.db.commit()
        return cur.rowcount > 0

    def frame(self) -> pd.DataFrame:
        return pd.read_sql_query("SELECT * FROM bets ORDER BY inicio_utc, id", self.db)

    # ------------------------------------------------------------ liquidar
    def settle_pending(self, team_logs: pd.DataFrame, player_logs: pd.DataFrame, linescores,
                       now: pd.Timestamp | None = None) -> list[str]:
        """Liquida las pendientes cuyo partido ya terminó. `linescores(fecha)` -> DataFrame de ScoreboardV2."""
        notes = []
        now = now if now is not None else pd.Timestamp.now(tz="UTC")
        pending = self.db.execute(
            "SELECT id, game_id, inicio_utc, liquidacion, seleccion FROM bets WHERE estado = ?", (PENDING,)).fetchall()
        for bet_id, game_id, start, info_json, label in pending:
            if pd.Timestamp(start) + SETTLE_DELAY > now:
                continue
            info = json.loads(info_json or '{"kind": "manual"}')
            if info["kind"] == "manual":
                notes.append(f"#{bet_id} {label}: liquídala a mano (python -m nbavalue bet settle {bet_id} ...)")
                continue
            game = game_result(game_id, team_logs, player_logs, linescores)
            if game is None:
                notes.append(f"#{bet_id} {label}: resultado aún no publicado")
                continue
            outcome = grade(info, game)
            if outcome is None:
                notes.append(f"#{bet_id} {label}: no se pudo liquidar automáticamente; hazlo a mano")
                continue
            self.set_result(bet_id, *outcome)
        return notes

    def fill_closing_odds(self, api: OddsPapi) -> None:
        """Cuota de cierre de la casa (último precio antes del inicio) para medir el CLV. Gratis en OddsPapi."""
        rows = self.db.execute(
            "SELECT id, bookmaker, fixture_id, market_id, outcome_id, player_key, inicio_utc FROM bets "
            "WHERE estado != ? AND cuota_cierre IS NULL", (PENDING,)).fetchall()
        for bet_id, book, fixture, market, outcome, pkey, start in rows:
            try:
                close = api.closing_price(fixture, book, market, outcome, pkey, pd.Timestamp(start))
            except OddsPapiError:
                continue
            if close:
                self.db.execute("UPDATE bets SET cuota_cierre = ? WHERE id = ?", (close, bet_id))
                self.db.commit()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ------------------------------------------------------------------ resultados
def linescores_loader(store: Store):
    """Marcador por cuartos de un día (ScoreboardV2 de stats.nba.com), cacheado para siempre una vez final."""
    from nba_api.stats.endpoints import scoreboardv2

    def load(date_et: str) -> pd.DataFrame:
        key = f"nba:linescore:{date_et}"
        cached = store.cache_get(key, 365 * 86400)
        if cached is not None:
            return pd.DataFrame(cached)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            df = scoreboardv2.ScoreboardV2(game_date=date_et, timeout=60).line_score.get_data_frame()
        if not df.empty:
            store.cache_put(key, df.to_dict(orient="records"))
        return df

    return load


def game_result(game_id: str, team_logs: pd.DataFrame, player_logs: pd.DataFrame, linescores) -> dict | None:
    """Resultado final: puntos por equipo, por cuarto y prórroga, y estadísticas de cada jugador."""
    tl = team_logs[team_logs["GAME_ID"] == game_id]
    if len(tl) < 2:
        return None
    pts = {int(r.TEAM_ID): int(r.PTS) for r in tl.itertuples()}
    quarters, overtime = {}, {}
    ls = linescores(pd.Timestamp(tl["GAME_DATE"].iloc[0]).strftime("%Y-%m-%d"))
    for r in ls[ls["GAME_ID"] == game_id].to_dict(orient="records") if not ls.empty else []:
        tid = int(r["TEAM_ID"])
        q = [int(r[f"PTS_QTR{i}"] or 0) for i in range(1, 5)]
        ot = sum(int(r.get(f"PTS_OT{i}") or 0) for i in range(1, 11))
        if sum(q) + ot == pts.get(tid):  # solo si cuadra con el marcador final
            quarters[tid], overtime[tid] = q, ot
    pl = player_logs[player_logs["GAME_ID"] == game_id]
    players = {int(r["PLAYER_ID"]): r for r in pl.to_dict(orient="records")}
    return {"pts": pts, "quarters": quarters if len(quarters) == 2 else None,
            "overtime": overtime if len(overtime) == 2 else None, "players": players}


def _period_points(game: dict, team: int, period: str, ot: bool) -> int | None:
    if period == "game" and ot:
        return game["pts"][team]
    if game["quarters"] is None:
        return None
    q, extra = game["quarters"][team], game["overtime"][team]
    if period == "game":
        return sum(q)
    if period in ("h1", "h2"):
        part = sum(q[:2]) if period == "h1" else sum(q[2:])
        return part + (extra if period == "h2" and ot else 0)
    n = int(period[1])
    return q[n - 1] + (extra if n == 4 and ot else 0)


def _cmp(value: float, line: float, over: bool) -> str:
    if value == line:
        return VOID
    return WON if (value > line) == over else LOST


def grade(info: dict, game: dict) -> tuple[str, str] | None:
    """(estado, detalle) según las reglas habituales de bet365; None si faltan datos."""
    kind, outcome = info["kind"], info["outcome"]
    if kind.startswith("player"):
        row = game["players"].get(info["player_id"])
        if row is None or not row.get("MIN"):
            return VOID, "no jugó (apuesta anulada)"
        if kind == "player_yesno":
            cats = sum(int(row[c] or 0) >= 10 for c in DOUBLE_CATS)
            hit = cats >= (2 if info["stat"] == "doubledouble" else 3)
            return (WON if hit == (outcome == "Yes") else LOST), f"{cats} categorías con 10+"
        value = sum(int(row[c] or 0) for c in STAT_COLUMNS[info["stat"]])
        detail = f"{value} ({info['stat']})"
        if kind == "player_ou":
            return _cmp(value, info["line"], outcome == "Over"), detail
        if outcome.endswith("+"):
            return (WON if value >= int(outcome[:-1]) else LOST), detail
        if outcome.isdigit():
            return (WON if value == int(outcome) else LOST), detail
        return None
    home, away = info["home"], info["away"]
    hp = _period_points(game, home, info["period"], info["ot"])
    ap = _period_points(game, away, info["period"], info["ot"])
    if hp is None or ap is None:
        return None
    pts = {home: hp, away: ap}
    detail = f"{ap}-{hp} (visitante-local, {info['period']})"
    if kind in ("moneyline", "1x2"):
        if outcome == "X":
            return (WON if hp == ap else LOST), detail
        mine, theirs = pts[info["team"]], pts[away if info["team"] == home else home]
        if mine == theirs:
            return (VOID if kind == "moneyline" else LOST), detail
        return (WON if mine > theirs else LOST), detail
    if kind == "spread":
        mine, theirs = pts[info["team"]], pts[away if info["team"] == home else home]
        return _cmp(mine - theirs + info["line"], 0, True), detail
    if kind == "total":
        return _cmp(hp + ap, info["line"], outcome == "Over"), detail
    if kind == "team_total":
        return _cmp(pts[info["team"]], info["line"], outcome == "Over"), detail
    if kind == "oddeven":
        return (WON if (hp + ap) % 2 == (1 if outcome == "Odd" else 0) else LOST), detail
    return None


# ----------------------------------------------------------------- resumen
def summary(df: pd.DataFrame) -> dict:
    settled = df[df["estado"].isin(STATUSES)]
    staked = float(settled["stake"].sum())
    profit = float(settled["beneficio"].sum())
    decided = settled[settled["estado"] != VOID]
    clv = settled.dropna(subset=["cuota_cierre"])
    return {
        "apuestas": len(df), "liquidadas": len(settled), "pendientes": int((df["estado"] == PENDING).sum()),
        "apostado": round(staked, 2), "beneficio": round(profit, 2),
        "roi": profit / staked if staked else 0.0,
        "acierto": float((decided["estado"] == WON).mean()) if len(decided) else 0.0,
        "beneficio_esperado": round(float((settled["ev"] * settled["stake"]).sum()), 2),
        "clv": float((clv["cuota"] / clv["cuota_cierre"] - 1).mean()) if len(clv) else None,
        "pendiente_en_juego": round(float(df.loc[df["estado"] == PENDING, "stake"].sum()), 2),
    }


def breakdown(df: pd.DataFrame, by: str) -> pd.DataFrame:
    settled = df[df["estado"].isin(STATUSES)]
    if settled.empty:
        return pd.DataFrame()
    g = settled.groupby(by)
    out = pd.DataFrame({"apuestas": g.size(), "apostado": g["stake"].sum(), "beneficio": g["beneficio"].sum(),
                        "clv": (settled["cuota"] / settled["cuota_cierre"] - 1).groupby(settled[by]).mean()})
    out["roi"] = out["beneficio"] / out["apostado"]
    return out.sort_values("apostado", ascending=False)


def find_pick(reports_dir: Path, pick_id: str) -> pd.Series | None:
    """La selección con ese ID en el informe más reciente que la contenga."""
    for csv in sorted(reports_dir.glob("value_*.csv"), reverse=True):
        df = pd.read_csv(csv, dtype={"id": str, "game_id": str, "market_id": str, "outcome_id": str,
                                     "player_key": str})
        if "id" not in df.columns:
            continue
        hit = df[df["id"] == pick_id]
        if not hit.empty:
            return hit.iloc[0]
    return None
