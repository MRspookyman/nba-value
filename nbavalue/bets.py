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


def _football(info: dict, game: dict) -> tuple[str, str] | None:
    """Resultado final (1X2) del fútbol, con el pago anticipado si `early2`: la apuesta al 1 o al 2 se cobra también
    si el equipo llegó a ir dos goles por delante (`max_lead`). Goles y ventaja por id de participante."""
    pts = {str(k): v for k, v in (game.get("pts") or {}).items()}
    k1, k2 = str(info["home"]), str(info["away"])
    if pts.get(k1) is None or pts.get(k2) is None:
        return None
    g1, g2 = int(pts[k1]), int(pts[k2])
    detail = f"{g1}-{g2} (local-visitante)"
    if info["outcome"] == "X":
        return (WON if g1 == g2 else LOST), detail
    mine, theirs = (g1, g2) if str(info["team"]) == k1 else (g2, g1)
    if mine > theirs:
        return WON, detail
    if not info.get("early2"):
        return LOST, detail
    lead = {str(k): v for k, v in (game.get("max_lead") or {}).items()}.get(str(info["team"]))
    if lead is None:
        return None
    return (WON, f"{detail} · pago anticipado") if lead >= 2 else (LOST, detail)


def grade(info: dict, game: dict) -> tuple[str, str] | None:
    """(estado, detalle) según las reglas habituales de bet365; None si faltan datos."""
    kind, outcome = info["kind"], info["outcome"]
    if info.get("deporte") == "futbol" and kind == "1x2":
        return _football(info, game)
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
        if mine > theirs:
            return WON, detail
        if not info.get("early20"):
            return LOST, detail
        # Oferta +20 de bet365: perdió, pero se cobra si llegó a ir 20 arriba (como la página)
        lead = (game.get("max_lead") or {}).get(info["team"])
        if lead is None:
            return None
        return (WON, f"{detail} · oferta +20 (llegó a +{lead})") if lead >= 20 else (LOST, detail)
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
