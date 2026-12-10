"""Liquidación de una apuesta de equipo o jugador con el resultado final (reglas habituales de bet365).

La liquidación del registro de apuestas se hace en el navegador (docs/apuestas.html) con docs/resultados.json;
aquí queda la misma lógica para el backtest con cuotas reales (backtest_cuotas.py).
"""

from __future__ import annotations

from .player_model import DOUBLE_CATS, STAT_COLUMNS

WON, LOST, VOID = "ganada", "perdida", "devuelta"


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
