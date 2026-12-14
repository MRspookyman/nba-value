"""Segunda fuente de cuotas: The Odds API (the-odds-api.com), plan gratuito de 500 créditos al mes.

Para qué: el precio de Betfair Exchange (`betfair_ex_eu`) del 1X2 del fútbol y del ganador de la NBA, en lugar de
pedírselo a OddsPapi. OddsPapi (250 peticiones al mes) es la única fuente gratuita con las cuotas de bet365.es, pero no
hace falta para Betfair: con The Odds API cada consulta gasta 1 petición de OddsPapi (bet365) en lugar de 2 o 3, y una
liga más no cuesta nada de OddsPapi si juega a la misma hora que otra. Con la misma llamada llega Pinnacle (hasta 10
casas cuestan lo mismo), que se apunta para medir si confirmar con Pinnacle mejora la regla.

Lo que no da: de Betfair, solo el ganador (en la NBA, ni hándicap ni puntos totales; Pinnacle, una sola línea de cada
uno), ni el dinero del libro de órdenes. Por eso en la NBA, con The Odds API, solo se valora el ganador.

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
NBA = "basketball_nba"
# Casa de The Odds API -> la de OddsPapi con la que el resto de la app la conoce (casa_ref de las filas)
ODDSPAPI_SLUG = {BETFAIR: "betfair-ex", PINNACLE: "pinnacle"}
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
        return self.odds(sport, start, end)

    def odds(self, sport: str, start: pd.Timestamp, end: pd.Timestamp) -> list[dict]:
        """Partidos de `sport` (clave de The Odds API) que empiezan entre `start` y `end` con el ganador (h2h) de
        BOOKS: 1 crédito si hay alguno."""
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


def prices(event: dict, book: str, draw: bool = True) -> dict[str, float] | None:
    """{"home", "draw", "away": cuota} del 1X2 de una casa en un partido de The Odds API (sin "draw" con
    `draw=False`: el ganador de la NBA), o None si falta alguna."""
    for b in event.get("bookmakers") or []:
        if b.get("key") != book:
            continue
        for m in b.get("markets") or []:
            if m.get("key") != "h2h":
                continue
            by_name = {o.get("name"): float(o.get("price") or 0) for o in m.get("outcomes") or []}
            out = {"home": by_name.get(event.get("home_team")), "away": by_name.get(event.get("away_team"))}
            if draw:
                out["draw"] = by_name.get(DRAW)
            return out if all(v and v > 1 for v in out.values()) else None
    return None


def pair(fixtures: list[dict], events: list[dict]) -> dict[str, tuple[dict, bool]]:
    """{fixtureId de OddsPapi: (partido de The Odds API, girado)}: misma hora y nombres más parecidos
    (`futbol_diario.match_event`); girado si The Odds API da como local a participant2."""
    from .futbol_diario import match_event  # aquí y no arriba: futbol_diario importa este módulo

    evs = [{"_inicio": pd.to_datetime(e.get("commence_time"), utc=True), "local": e.get("home_team") or "",
            "local_corto": e.get("home_team") or "", "visitante": e.get("away_team") or "",
            "visitante_corto": e.get("away_team") or "", "_ev": e} for e in events if e.get("commence_time")]
    out: dict[str, tuple[dict, bool]] = {}
    for f in fixtures:
        start = pd.to_datetime(f.get("startTime"), utc=True, errors="coerce")
        if pd.isna(start) or not f.get("fixtureId"):
            continue
        m = match_event({"inicio_utc": start.isoformat(), "local": f.get("participant1Name") or "",
                         "visitante": f.get("participant2Name") or ""}, evs)
        if m is not None:
            out[str(f["fixtureId"])] = (m[0]["_ev"], m[1])
    return out


def winner_fixtures(fixtures: list[dict], events: list[dict], market_id: str,
                    outcomes: tuple[str, str]) -> dict[str, list[dict]]:
    """El ganador de Betfair y de Pinnacle de The Odds API con la forma de los partidos de OddsPapi, para
    `value.evaluate`: {casa de OddsPapi: [partido con bookmakerOdds[casa].markets[market_id]]}, con los fixtureId de
    `fixtures` (los de bet365) y `outcomes` los outcomeId de participant1 y participant2 en el catálogo."""
    out: dict[str, list[dict]] = {slug: [] for slug in ODDSPAPI_SLUG.values()}
    for fid, (e, swapped) in pair(fixtures, events).items():
        for book, slug in ODDSPAPI_SLUG.items():
            p = prices(e, book, draw=False)
            if p is None:
                continue
            one, two = (p["away"], p["home"]) if swapped else (p["home"], p["away"])
            market = {"marketActive": True, "outcomes": {
                oid: {"players": {"0": {"active": True, "price": price}}} for oid, price in zip(outcomes, (one, two))}}
            out[slug].append({"fixtureId": fid, "bookmakerOdds": {slug: {"markets": {market_id: market}}}})
    return out
