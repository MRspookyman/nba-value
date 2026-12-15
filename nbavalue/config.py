from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from dotenv import load_dotenv


def season_for(d: date) -> str:
    """Temporada NBA en formato "AAAA-AA" ("2026-27"); la temporada arranca en octubre."""
    start = d.year if d.month >= 8 else d.year - 1
    return f"{start}-{(start + 1) % 100:02d}"


@dataclass(frozen=True)
class Config:
    oddspapi_key: str
    bet_bookmaker: str
    bet_bookmaker_fallback: str
    ref_bookmaker: str
    tournament_id: int
    season: str
    monthly_budget: int
    min_ev: float
    max_odds: float
    kelly_fraction: float
    initial_bankroll: float
    min_stake: float
    max_picks: int
    max_exposure: float
    hours_ahead: float
    odds_cache_minutes: float
    data_dir: Path
    reports_dir: Path
    nba_offer: bool = True  # oferta «20 puntos de ventaja» de bet365 en el ganador NBA (NBA_OFERTA_20)
    football: bool = False  # fútbol en el informe diario (FUTBOL=1): 1X2 de las cinco grandes ligas y la Championship
    football_offer: bool = True  # pago anticipado de bet365 en el 1X2 (dos goles de ventaja)
    odds_api_key: str = ""  # The Odds API (THE_ODDS_API_KEY): Betfair y Pinnacle sin gastar OddsPapi
    odds_api_budget: int = 480  # créditos al mes como mucho (el plan gratuito da 500)
    ntfy_topic: str = ""  # canal de ntfy para los avisos al móvil (NTFY_TOPIC); vacío, sin avisos
    ntfy_server: str = "https://ntfy.sh"
    # Apuestas de prueba con el mínimo (APUESTAS_PRUEBA=1). Del 15 al 16/12/2026 el workflow no las propuso (en la
    # banca de la app su CLV salió −2,5 % en 10); desde el 16/12 sí, con el tramo de 1 a 3 % del fútbol. En local, no.
    explore_bets: bool = False


def _flag(value: str | None, default: bool) -> bool:
    return default if value is None or not value.strip() else value.strip().lower() in ("1", "true", "si", "sí", "yes")


def load_config() -> Config:
    load_dotenv()
    env = os.getenv
    data_dir = Path(env("DATA_DIR", "data"))
    reports_dir = Path(env("REPORTS_DIR", "reports"))
    data_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)
    return Config(
        oddspapi_key=env("ODDSPAPI_KEY", "").strip(),
        bet_bookmaker=env("BET_BOOKMAKER", "bet365.es"),
        bet_bookmaker_fallback=env("BET_BOOKMAKER_FALLBACK", "bet365"),
        ref_bookmaker=env("REF_BOOKMAKER", "betfair-ex"),
        tournament_id=int(env("NBA_TOURNAMENT_ID", "132")),
        season=env("NBA_SEASON") or season_for(date.today()),
        monthly_budget=int(env("MONTHLY_REQUEST_BUDGET", "240")),
        min_ev=float(env("MIN_EV", "0.03")),
        max_odds=float(env("MAX_ODDS", "5")),
        kelly_fraction=float(env("KELLY_FRACTION", "0.25")),
        initial_bankroll=float(env("INITIAL_BANKROLL", "10")),
        min_stake=float(env("MIN_STAKE", "0.10")),
        max_picks=int(env("MAX_PICKS_DAY", "10")),
        max_exposure=float(env("MAX_EXPOSURE", "1.0")),
        hours_ahead=float(env("HOURS_AHEAD", "36")),
        odds_cache_minutes=float(env("ODDS_CACHE_MINUTES", "15")),
        data_dir=data_dir,
        reports_dir=reports_dir,
        nba_offer=_flag(env("NBA_OFERTA_20"), True),
        football=_flag(env("FUTBOL"), False),
        football_offer=_flag(env("FUTBOL_PAGO_ANTICIPADO"), True),
        odds_api_key=env("THE_ODDS_API_KEY", "").strip(),
        odds_api_budget=int(env("THE_ODDS_API_BUDGET", "480")),
        ntfy_topic=env("NTFY_TOPIC", "").strip(),
        ntfy_server=env("NTFY_SERVER", "").strip() or "https://ntfy.sh",
        explore_bets=_flag(env("APUESTAS_PRUEBA"), False),
    )
