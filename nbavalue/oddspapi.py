"""Cliente mínimo de OddsPapi v4 (plan gratuito: 250 peticiones/mes, pre-partido).

Coste por ejecución de `report`: 1 petición por casa (bet365 + referencia) gracias a
/v4/odds-by-tournaments, que devuelve todos los partidos de la liga en una llamada.
/v4/markets y /v4/participants se cachean durante días; /v4/account es gratis.
"""

from __future__ import annotations

import json
import random
import time

import pandas as pd
import requests

from .store import Store

BASE_URL = "https://api.oddspapi.io/v4"
BASKETBALL_SPORT_ID = 11
# Espera mínima entre dos llamadas al mismo endpoint (docs: errors.md#rate-limits). El límite es por clave: si otro
# workflow usa la misma (el informe diario y el estudio *cuotas* piden los dos /historical-odds), la API responde
# RATE_LIMITED y se reintenta con espera exponencial (1, 2, 4… veces el intervalo, hasta 60 s, más un azar para que
# los dos no vuelvan a chocar), unos 2,5 min en total antes de rendirse.
MIN_INTERVAL_S = {"fixtures": 2.05, "historical-odds": 5.1}
DEFAULT_INTERVAL_S = 1.05
RATE_LIMIT_TRIES = 6
MAX_BACKOFF_S = 60.0


class OddsPapiError(RuntimeError):
    pass


class QuotaError(OddsPapiError):
    pass


class OddsPapi:
    def __init__(self, api_key: str, store: Store, monthly_budget: int):
        if not api_key:
            raise OddsPapiError(
                "Falta ODDSPAPI_KEY. Regístrate gratis en https://oddspapi.io/us/sign-up y guárdala como secreto del "
                "repositorio (Settings → Secrets and variables → Actions) o, para ejecutarlo en local, en .env"
            )
        self.api_key = api_key
        self.store = store
        self.monthly_budget = monthly_budget
        self._last_call: dict[str, float] = {}
        self._subscription: dict | None = None
        self._session_calls = 0

    # ------------------------------------------------------------------ HTTP
    def _get(self, endpoint: str, billable: bool = True, **params):
        if billable:
            self._check_budget()
        interval = MIN_INTERVAL_S.get(endpoint, DEFAULT_INTERVAL_S)
        for attempt in range(RATE_LIMIT_TRIES):
            wait = self._last_call.get(endpoint, 0.0) + interval - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            resp = requests.get(f"{BASE_URL}/{endpoint}", params={**params, "apiKey": self.api_key}, timeout=60)
            self._last_call[endpoint] = time.monotonic()
            if resp.status_code == 200:
                if billable:
                    self._session_calls += 1
                return resp.json()
            err = _error_body(resp)
            code = err.get("code")
            if billable and resp.status_code != 401 and code != "REQUEST_LIMIT_EXCEEDED":
                self._session_calls += 1  # la API cobra también las respuestas de error
            if code == "RATE_LIMITED" and attempt + 1 < RATE_LIMIT_TRIES:
                backoff = min(MAX_BACKOFF_S, interval * 2 ** attempt)
                time.sleep(max(err.get("retryMs", 1000) / 1000, backoff) + random.uniform(0, interval))
                continue
            if code == "REQUEST_LIMIT_EXCEEDED":
                raise QuotaError(err.get("details") or "Cuota mensual de OddsPapi agotada")
            if resp.status_code == 404:
                return None
            raise OddsPapiError(
                f"/v4/{endpoint} -> HTTP {resp.status_code} {code}: {err.get('details') or err.get('message')}"
            )

    def _check_budget(self) -> None:
        sub = self.subscription()
        used = int(sub.get("request_count") or 0) + self._session_calls
        limit = min(self.monthly_budget, int(sub.get("request_limit") or self.monthly_budget))
        if used >= limit:
            raise QuotaError(f"Presupuesto mensual alcanzado: {used}/{limit} peticiones (MONTHLY_REQUEST_BUDGET)")

    # -------------------------------------------------------------- account
    def subscription(self) -> dict:
        """Suscripción activa (endpoint gratuito, no consume cuota)."""
        if self._subscription is None:
            acc = self._get("account", billable=False)
            subs = acc.get("subscriptions") or []
            current = acc.get("current_subscription_id")
            active = [s for s in subs if s.get("subscription_id") == current] or [s for s in subs if s.get("is_active")]
            if not active:
                raise OddsPapiError("La cuenta de OddsPapi no tiene ninguna suscripción activa")
            self._subscription = active[0]
        return self._subscription

    def usage(self) -> tuple[int, int]:
        sub = self.subscription()
        return int(sub.get("request_count") or 0) + self._session_calls, int(sub.get("request_limit") or 0)

    def resolve_bookmaker(self, wanted: str) -> str | None:
        """Slug real permitido por el plan (p. ej. 'pinnacle' -> 'pinnacle+30' en planes con retardo)."""
        allowed = self.subscription().get("bookmakers") or {}
        if not allowed or wanted in allowed:
            return wanted
        delayed = sorted(slug for slug in allowed if slug.startswith(wanted + "+"))
        return delayed[0] if delayed else None

    def has_player_props(self, slug: str) -> bool:
        info = (self.subscription().get("bookmakers") or {}).get(slug) or {}
        return bool(info.get("has_player_props"))

    # ------------------------------------------------------------ catálogos
    def markets(self) -> dict[str, dict]:
        """Catálogo de mercados de baloncesto por marketId (caché 7 días, 1 petición)."""
        data = self.store.cache_get("oddspapi:markets", 7 * 86400)
        if data is None:
            data = [m for m in self._get("markets", language="en") if m.get("sportId") == BASKETBALL_SPORT_ID]
            self.store.cache_put("oddspapi:markets", data)
        return {str(m["marketId"]): m for m in data}

    def participants(self, refresh: bool = False) -> dict[str, str]:
        """participantId -> nombre del equipo (caché 30 días, 1 petición)."""
        data = None if refresh else self.store.cache_get("oddspapi:participants", 30 * 86400)
        if data is None:
            data = self._get("participants", sportId=BASKETBALL_SPORT_ID, language="en") or {}
            self.store.cache_put("oddspapi:participants", data)
        return data

    def nba_tournaments(self, max_age_h: float = 72) -> list[dict]:
        """Torneos de baloncesto de la NBA con partidos, además de la liga regular: la fase final de la Copa NBA
        (diciembre) no viene en el torneo 132. Nombre con «NBA», sin WNBA, G League ni Summer League (caché 3 días,
        1 petición; solo se pide cuando ESPN tiene partidos que no llegan de OddsPapi)."""
        data = self.store.cache_get("oddspapi:tournaments:nba", max_age_h * 3600)
        if data is None:
            rows = self._get("tournaments", sportId=BASKETBALL_SPORT_ID) or []
            rows = list(rows.values()) if isinstance(rows, dict) else rows
            data = [t for t in rows if isinstance(t, dict) and is_nba_tournament(t)]
            self.store.cache_put("oddspapi:tournaments:nba", data)
        return [t for t in data if sum(int(t.get(k) or 0) for k in ("futureFixtures", "upcomingFixtures",
                                                                       "liveFixtures")) > 0]

    # ---------------------------------------------------------------- cuotas
    def odds_by_tournament(self, tournament_id: int, bookmaker: str, max_age_min: float) -> list[dict]:
        """Todos los partidos próximos de la liga con las cuotas de UNA casa (1 petición)."""
        key = f"oddspapi:odds:{tournament_id}:{bookmaker}"
        data = self.store.cache_get(key, max_age_min * 60)
        if data is None:
            data = self._get("odds-by-tournaments", tournamentIds=tournament_id, bookmaker=bookmaker, verbosity=3)
            if isinstance(data, dict):
                data = [data] if "fixtureId" in data else list(data.values())
            data = data or []
            self.store.cache_put(key, data)
        return data

    def odds_by_tournaments(self, tournament_ids, bookmaker: str) -> list[dict]:
        """Partidos próximos de varias ligas con las cuotas de UNA casa (1 petición, sin caché: el fútbol guarda lo
        que necesita en docs/futbol.json)."""
        data = self._get("odds-by-tournaments", tournamentIds=",".join(str(t) for t in tournament_ids),
                         bookmaker=bookmaker, verbosity=3)
        if isinstance(data, dict):
            data = [data] if "fixtureId" in data else list(data.values())
        return [f for f in (data or []) if isinstance(f, dict)]

    def finished_fixtures(self, tournament_id: int, since: pd.Timestamp) -> list[dict]:
        """Partidos terminados de la liga desde `since` (1 petición; caché 24 h). `since` cambia cada día, así que se
        pide una vez al día, en la primera ejecución con los partidos de la noche ya terminados (con 12 h de caché,
        alguna ejecución de la tarde la volvía a pedir)."""
        key = f"oddspapi:finished:{tournament_id}:{since:%Y-%m-%d}"
        data = self.store.cache_get(key, 24 * 3600)
        if data is None:
            data = self._get("fixtures", tournamentId=tournament_id, statusId=2,
                             **{"from": since.strftime("%Y-%m-%dT%H:%M:%SZ")}) or []
            self.store.cache_put(key, data)
        return data

    def price_history(self, fixture_id: str, bookmaker: str, outcome_id: str | None = None) -> dict:
        """Historial completo de cuotas de un partido terminado (gratis). Las bolsas y mercados de predicción
        exigen una sola casa y un solo outcomeId por llamada."""
        params = {"fixtureId": fixture_id, "bookmakers": bookmaker}
        if outcome_id is not None:
            params["outcomeId"] = outcome_id
        data = self._get("historical-odds", billable=False, **params) or {}
        return ((data.get("bookmakers") or {}).get(bookmaker) or {}).get("markets") or {}

    def price_histories(self, fixture_id: str, bookmakers: tuple[str, ...]) -> dict[str, dict]:
        """Historial de hasta 3 casas (no bolsas) de un partido terminado en una sola llamada gratuita:
        {casa: mercados}."""
        data = self._get("historical-odds", billable=False, fixtureId=fixture_id,
                         bookmakers=",".join(bookmakers[:3])) or {}
        books = data.get("bookmakers") or {}
        return {b: (books.get(b) or {}).get("markets") or {} for b in bookmakers[:3]}

    def cached_finished(self) -> list[dict]:
        """Partidos terminados que ya están en la caché (los de la ventana de liquidación del informe diario), sin
        gastar peticiones; sin repetir."""
        rows = self.store.db.execute("SELECT payload FROM cache WHERE key LIKE 'oddspapi:finished:%'").fetchall()
        seen: dict[str, dict] = {}
        for (payload,) in rows:
            data = json.loads(payload)
            for f in (data if isinstance(data, list) else []):
                if isinstance(f, dict) and f.get("fixtureId"):
                    seen.setdefault(str(f["fixtureId"]), f)
        return list(seen.values())


_NOT_NBA = ("wnba", "g-league", "g league", "gleague", "summer", "women", "ncaa", "college")


def is_nba_tournament(t: dict) -> bool:
    """«NBA» como palabra en el nombre o el slug del torneo, sin WNBA, G League, Summer League ni universitarios."""
    text = f"{t.get('tournamentName') or ''} {t.get('tournamentSlug') or ''}".lower()
    words = text.replace("-", " ").split()
    return "nba" in words and not any(x in text for x in _NOT_NBA)


def _error_body(resp: requests.Response) -> dict:
    try:
        body = resp.json()
    except ValueError:
        return {"message": resp.text[:200]}
    return body.get("error", body) if isinstance(body, dict) else {"message": str(body)[:200]}
