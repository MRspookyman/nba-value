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
    model_weight: float
    min_ev: float
    max_odds: float
    kelly_fraction: float
    initial_bankroll: float
    min_stake: float
    max_picks: int
    max_exposure: float
    validation_bets: int
    hours_ahead: float
    odds_cache_minutes: float
    early_payout_until: date | None  # oferta "+20 puntos" de bet365 en el ganador NBA, hasta esa fecha incluida
    data_dir: Path
    reports_dir: Path
    football: bool = False  # fútbol en el informe diario (FUTBOL=1): 1X2 de las cinco grandes ligas
    football_offer: bool = True  # pago anticipado de bet365 en el 1X2 (dos goles de ventaja)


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
        model_weight=float(env("MODEL_WEIGHT", "0")),
        min_ev=float(env("MIN_EV", "0.03")),
        max_odds=float(env("MAX_ODDS", "5")),
        kelly_fraction=float(env("KELLY_FRACTION", "0.25")),
        initial_bankroll=float(env("INITIAL_BANKROLL", "10")),
        min_stake=float(env("MIN_STAKE", "0.10")),
        max_picks=int(env("MAX_PICKS_DAY", "10")),
        max_exposure=float(env("MAX_EXPOSURE", "1.0")),
        validation_bets=int(env("VALIDATION_BETS", "50")),
        hours_ahead=float(env("HOURS_AHEAD", "36")),
        odds_cache_minutes=float(env("ODDS_CACHE_MINUTES", "15")),
        early_payout_until=date.fromisoformat(v) if (v := env("EARLY_PAYOUT_UNTIL", "").strip()) else None,
        data_dir=data_dir,
        reports_dir=reports_dir,
        football=_flag(env("FUTBOL"), False),
        football_offer=_flag(env("FUTBOL_PAGO_ANTICIPADO"), True),
    )
