"""docs/resultados.json: fusión con el archivo anterior, ventana de 21 días y cuotas de cierre (sin red)."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pandas as pd
import pytest

from nbavalue import cloud

NOW = pd.Timestamp("2026-12-10T17:00:00Z")
START = pd.Timestamp("2026-12-09T00:30:00Z")
CATALOG = {
    "101": {"marketType": "moneyline", "period": "result", "marketName": "Winner (incl. OT)"},
    "102": {"marketType": "totals", "period": "fulltime", "marketName": "Total Points", "handicap": 220.5},
    "999": {"marketType": "totals", "period": "p1", "marketName": "1st Quarter Total", "handicap": 55.5},
}


def _h(t: str, price: float, active: bool = True) -> dict:
    return {"createdAt": t, "price": price, "active": active}


HISTORY = {
    "101": {"outcomes": {"1": {"players": {"0": [
        _h("2026-12-08T22:00:00Z", 1.80),
        _h("2026-12-09T00:20:00Z", 1.85),           # última activa antes del inicio: cierre
        _h("2026-12-09T00:25:00Z", 9.90, False),    # suspendida
        _h("2026-12-09T00:40:00Z", 1.20),           # en directo
    ]}}}},
    "999": {"outcomes": {"1": {"players": {"0": [_h("2026-12-09T00:00:00Z", 1.9)]}}}},  # cuarto: no se liquida
}


class FakeApi:
    def __init__(self):
        self.calls = []

    def markets(self):
        return CATALOG

    def finished_fixtures(self, tournament_id, since):
        return [{"fixtureId": f, "startTime": START.isoformat()} for f in ("f1", "f2", "f3")]

    def resolve_bookmaker(self, wanted):
        return wanted

    def price_history(self, fixture_id, bookmaker, outcome_id=None):
        self.calls.append((fixture_id, bookmaker))
        return HISTORY if (fixture_id, bookmaker) == ("f2", "bet365") else {}


def _game(start: str, home: int = 5, away: int = 6) -> dict:
    return {"inicio_utc": start, "pts": {home: 110, away: 108}, "quarters": {home: [28, 27, 25, 25], away: [30, 25, 25, 25]},
            "overtime": {home: 5, away: 3}, "max_lead": {home: 21, away: 4}}


@pytest.fixture
def env(tmp_path, monkeypatch):
    api = FakeApi()
    monkeypatch.setattr(cloud, "OddsPapi", lambda *a: api)
    cfg = SimpleNamespace(oddspapi_key="k", monthly_budget=240, tournament_id=132, data_dir=tmp_path,
                          bet_bookmaker="bet365.es", bet_bookmaker_fallback="bet365")
    path = tmp_path / "resultados.json"
    path.write_text(json.dumps({
        "generado": "2026-12-09T22:00:00+00:00",
        "partidos": {"old": {**cloud._game_entry(_game("2026-11-01T00:00:00Z"))},
                     "g1": {**cloud._game_entry(_game("2026-12-05T00:00:00Z"))}},
        "cierre": {"f_old|101|1": 2.0, "f1|101|1": 1.9},
    }))
    return cfg, path, api


def test_merges_prunes_and_adds_closing_prices(env, monkeypatch):
    cfg, path, api = env
    monkeypatch.setattr(cloud.nba_data, "game_results", lambda cfg, since: {"g2": _game("2026-12-09T00:30:00Z")})
    out = cloud.update(cfg, path, NOW, log=lambda _: None)

    assert json.loads(path.read_text()) == out
    assert set(out["partidos"]) == {"g1", "g2"}                      # "old" queda fuera de los 21 días
    assert out["partidos"]["g2"]["max_lead"] == {"5": 21, "6": 4}
    assert out["partidos"]["g2"]["inicio_utc"] == "2026-12-09T00:30:00+00:00"
    # f_old ya no está entre los terminados de la ventana; f1 ya tenía cierre y no se vuelve a pedir
    assert out["cierre"] == {"f1|101|1": 1.9, "f2|101|1": 1.85}
    assert ("f1", "bet365.es") not in api.calls
    assert ("f2", "bet365.es") in api.calls and ("f2", "bet365") in api.calls  # sin bet365.es se prueba bet365


def test_external_failures_keep_previous_data(env, monkeypatch):
    cfg, path, api = env

    def espn_down(cfg, since):
        raise RuntimeError("ESPN no responde")

    def oddspapi_down(*args):
        raise cloud.OddsPapiError("HTTP 503")

    monkeypatch.setattr(cloud.nba_data, "game_results", espn_down)
    monkeypatch.setattr(api, "finished_fixtures", oddspapi_down)
    out = cloud.update(cfg, path, NOW, log=lambda _: None)

    assert set(out["partidos"]) == {"g1"}  # sin datos nuevos: se conserva lo anterior (y se poda lo viejo)
    assert out["cierre"] == {"f_old|101|1": 2.0, "f1|101|1": 1.9}


def test_fixture_without_history_is_not_requested_again_the_same_day(env, monkeypatch):
    cfg, path, api = env
    monkeypatch.setattr(cloud.nba_data, "game_results", lambda cfg, since: {})
    cloud.update(cfg, path, NOW, log=lambda _: None)
    assert ("f3", "bet365") in api.calls
    api.calls.clear()
    cloud.update(cfg, path, NOW, log=lambda _: None)
    assert api.calls == []


def test_closing_price_ignores_quarter_markets_and_suspended_or_live_prices():
    assert cloud.closing_prices(HISTORY, cloud.game_markets(CATALOG), START) == {"101|1": 1.85}
