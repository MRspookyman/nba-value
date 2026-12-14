"""Segunda fuente de cuotas: The Odds API (the-odds-api.com), plan gratuito de 500 créditos al mes.

Para qué: el precio de Betfair Exchange (`betfair_ex_eu`) del 1X2 del fútbol, en lugar de pedírselo a OddsPapi.
OddsPapi (250 peticiones al mes) es la única fuente gratuita con las cuotas de bet365.es, pero no hace falta para
Betfair: con The Odds API cada consulta del fútbol gasta 1 petición de OddsPapi (bet365, todas las ligas a la vez) en
lugar de 2 o 3, y una liga más no cuesta nada de OddsPapi si juega a la misma hora que otra. Con la misma llamada llega
Pinnacle (hasta 10 casas cuestan lo mismo), que se apunta para medir si confirmar con Pinnacle mejora la regla.

Coste: 1 crédito por liga con partidos (1 mercado, hasta 10 casas); sin partidos, nada. Es opcional: sin
THE_ODDS_API_KEY (o si falla), Betfair sale de OddsPapi como antes. El acceso directo a la API de Betfair no sirve
aquí: bloquea las IP de Estados Unidos, que son las de GitHub Actions.
"""

from __future__ import annotations

import pandas as pd
import requests

BASE = "https://api.the-odds-api.com/v4"
BOOKS = ("betfair_ex_eu", "pinnacle")
BETFAIR, PINNACLE = BOOKS
# Liga del informe diario (id de torneo de OddsPapi, futbol.LEAGUE_TABLE) -> clave de deporte de The Odds API
SPORTS = {17: "soccer_epl", 8: "soccer_spain_la_liga", 23: "soccer_italy_serie_a", 35: "soccer_germany_bundesliga",
          34: "soccer_france_ligue_one", 18: "soccer_efl_champ"}
DRAW = "Draw"


class OddsApiError(Exception):
    pass


class TheOddsApi:
    """Cliente mínimo de /v4/sports/{deporte}/odds. Lleva la cuenta de créditos con las cabeceras de cada respuesta
    (`x-requests-used`) y no pide más cuando llega a `monthly_budget`."""

    def __init__(self, api_key: str, monthly_budget: int, get=None):
        self.api_key = api_key
        self.monthly_budget = monthly_budget
        self.get = get or requests.get
        self.used: int | None = None

    def h2h(self, tournament_id: int, start: pd.Timestamp, end: pd.Timestamp) -> list[dict]:
        """Partidos de la liga que empiezan entre `start` y `end` con el 1X2 de BOOKS (1 crédito si hay alguno)."""
        sport = SPORTS.get(tournament_id)
        if sport is None:
            raise OddsApiError(f"liga {tournament_id} sin clave en The Odds API")
        if self.used is not None and self.used >= self.monthly_budget:
            raise OddsApiError(f"presupuesto mensual alcanzado: {self.used}/{self.monthly_budget} créditos")
        fmt = "%Y-%m-%dT%H:%M:%SZ"
        resp = self.get(f"{BASE}/sports/{sport}/odds", timeout=30, params={
            "apiKey": self.api_key, "markets": "h2h", "oddsFormat": "decimal", "dateFormat": "iso",
            "bookmakers": ",".join(BOOKS), "commenceTimeFrom": start.tz_convert("UTC").strftime(fmt),
            "commenceTimeTo": end.tz_convert("UTC").strftime(fmt)})
        if (used := resp.headers.get("x-requests-used")) is not None:
            self.used = int(float(used))
        if resp.status_code != 200:
            raise OddsApiError(f"/{sport}/odds -> HTTP {resp.status_code}: {resp.text[:200]}")
        data = resp.json()
        return [e for e in data if isinstance(e, dict)] if isinstance(data, list) else []


def prices(event: dict, book: str) -> dict[str, float] | None:
    """{"home", "draw", "away": cuota} del 1X2 de una casa en un partido de The Odds API, o None si falta alguna."""
    for b in event.get("bookmakers") or []:
        if b.get("key") != book:
            continue
        for m in b.get("markets") or []:
            if m.get("key") != "h2h":
                continue
            by_name = {o.get("name"): float(o.get("price") or 0) for o in m.get("outcomes") or []}
            out = {"home": by_name.get(event.get("home_team")), "draw": by_name.get(DRAW),
                   "away": by_name.get(event.get("away_team"))}
            return out if all(v and v > 1 for v in out.values()) else None
    return None
