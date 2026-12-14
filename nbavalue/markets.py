"""Traduce el catálogo de mercados de OddsPapi (/v4/markets) a especificaciones que la app sabe liquidar."""

from __future__ import annotations

import re
from dataclasses import dataclass

_ORDINALS = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4}
_ORD_RE = re.compile(r"\b(first|1st|second|2nd|third|3rd|fourth|4th)\b")


@dataclass(frozen=True)
class MarketSpec:
    kind: str  # moneyline | 1x2 | spread | total | team_total | oddeven
    period: str  # game | h1 | h2 | q1..q4
    overtime: bool  # el mercado incluye la prórroga
    line: float
    team: int | None = None  # 1/2 para totales de equipo (participant1/participant2)


def _period(market: dict) -> tuple[str, bool] | None:
    name = market.get("marketName", "").lower()
    per = market.get("period", "")
    overtime = per == "result" or "overtime" in name
    m = _ORD_RE.search(name)
    if "quarter" in name and m:
        return f"q{_ORDINALS[m.group(1)]}", overtime
    if "half" in name and m and _ORDINALS[m.group(1)] <= 2:
        return f"h{_ORDINALS[m.group(1)]}", overtime
    if per in ("result", "fulltime"):
        return "game", overtime
    return None  # periodo no reconocido: no se valora


def classify(market: dict) -> MarketSpec | None:
    """None = mercado que la app no valora (los props de jugador, entre ellos)."""
    if market.get("playerProp"):
        return None
    mtype = market.get("marketType", "")
    period = _period(market)
    if period is None:
        return None
    per, ot = period
    line = float(market.get("handicap") or 0.0)
    if mtype in ("moneyline", "1x2", "oddeven"):
        return MarketSpec(mtype, per, ot, 0.0)
    if mtype == "spreads":
        return MarketSpec("spread", per, ot, line)
    if mtype == "totals":
        return MarketSpec("total", per, ot, line)
    if mtype in ("teamtotals-team1", "teamtotals-team2"):
        return MarketSpec("team_total", per, ot, line, team=int(mtype[-1]))
    return None
