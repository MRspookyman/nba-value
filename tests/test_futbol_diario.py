"""Fútbol en el informe diario (futbol_diario): cuotas cuando los partidos las piden sin tocar la reserva de la NBA,
filas del informe con el pago anticipado, pruebas y señales, y resultados y cierres para liquidar (sin red)."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from nbavalue import futbol_diario as fd
from nbavalue.bets import grade
from nbavalue.html_report import candidates
from nbavalue.selection import (MAX_EXPLORE, MAX_EXPLORE_FUTBOL, Rules, explore_candidates, grade_frame,
                               signal_type)
from nbavalue.store import Store
from nbavalue.value import pick_id

NOW = pd.Timestamp("2026-12-11T17:20:00Z")
RULES = Rules(min_ev=0.03, max_odds=5.0, kelly_fraction=0.5, min_stake=0.10, max_picks=10, max_exposure=1.0)
BET, REF = "bet365.es", "betfair-ex"


def _market(prices) -> dict:
    return {"marketActive": True, "outcomes": {oid: {"players": {"0": {"active": True, "price": p}}}
                                               for oid, p in zip(fd.SIDES, prices)}}


def fixture(fid: str, tid: int, start: str, book=None, ref=None, names=("Arsenal", "Chelsea"), ids=(1, 2)) -> dict:
    odds = {}
    if book:
        odds[BET] = {"markets": {fd.MARKET: _market(book)}, "fixturePath": f"https://www.bet365.es/{fid}"}
    if ref:
        odds[REF] = {"markets": {fd.MARKET: _market(ref)}}
    return {"fixtureId": fid, "tournamentId": tid, "startTime": start, "participant1Id": ids[0],
            "participant2Id": ids[1], "participant1Name": names[0], "participant2Name": names[1],
            "bookmakerOdds": odds}


class FakeApi:
    monthly_budget = 240

    def __init__(self, used=60, book=(), exch=(), history=None, betfair_down=False):
        self.used, self.book, self.exch, self.history = used, list(book), list(exch), history or {}
        self.betfair_down = betfair_down
        self.calls: list = []

    def usage(self):
        return self.used, 250

    def resolve_bookmaker(self, wanted):
        return wanted

    def odds_by_tournaments(self, ids, bookmaker):
        self.calls.append((tuple(ids), bookmaker))
        self.used += 1
        if self.betfair_down and bookmaker == REF:
            raise fd.OddsPapiError("/v4/odds-by-tournaments -> HTTP 500")
        return [f for f in (self.book if bookmaker == BET else self.exch) if f["tournamentId"] in ids]

    def price_history(self, fixture_id, bookmaker, outcome_id=None):
        self.calls.append((fixture_id, bookmaker))
        return self.history.get((fixture_id, bookmaker), {})


class Resp:
    def __init__(self, events):
        self.events = events

    def raise_for_status(self):
        pass

    def json(self):
        return {"events": self.events}


def espn(events_by_slug: dict, months_down: bool = False):
    """ESPN de mentira, como el real en el fútbol: los partidos de un mes (AAAAMM) o de un día (AAAAMMDD); un rango de
    días da 400. Con `months_down`, también fallan los meses."""
    def get(url, params=None, **kw):
        slug, dates = url.split("/soccer/")[1].split("/")[0], params["dates"]
        get.calls.append((slug, dates))
        if slug not in events_by_slug:
            raise fd.requests.ConnectionError("sin red")
        if "-" in dates or (months_down and len(dates) == 6):
            raise fd.requests.HTTPError(f"400 Client Error: Bad Request for url: {url}?dates={dates}")
        return Resp([e for e in events_by_slug[slug] if pd.Timestamp(e["date"]).strftime("%Y%m%d").startswith(dates)])
    get.calls = []
    return get


def soon(hours: float, state: str = "pre") -> dict:
    return {"date": (NOW + pd.Timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%MZ"), "status": {"type": {"state": state}}}


def test_offer_extra_follows_the_study_table():
    assert fd.offer_extra(0.05) == pytest.approx(0.0216)
    assert fd.offer_extra(0.0) == pytest.approx(0.0216)           # fuera de la tabla: el extremo
    assert fd.offer_extra(0.97) == pytest.approx(0.0128)
    assert fd.offer_extra(0.30) == pytest.approx((0.0192 + 0.0175) / 2)


def test_refresh_asks_only_for_leagues_with_games(tmp_path):
    path = tmp_path / fd.FILE
    get = espn({"eng.1": [soon(20)], "esp.1": [soon(30), soon(-1, "in")], "ita.1": [soon(50)],
                "ger.1": [soon(-3, "post")], "fra.1": []})
    start = (NOW + pd.Timedelta(hours=20)).isoformat()
    api = FakeApi(book=[fixture("a", 17, start, (2.1, 3.4, 3.6)), fixture("b", 8, start, (1.9, 3.5, 4.2)),
                        fixture("c", 8, start, (2.5, 3.1, 2.9))],          # sin Betfair: fuera
                  exch=[fixture("a", 17, start, ref=(2.2, 3.5, 3.6)), fixture("b", 8, start, ref=(1.95, 3.6, 4.4))])
    snap, done = fd.refresh(api, path, NOW, 36, BET, REF, log=lambda _: None, get=get)

    assert done and api.calls == [((17, 8), BET), ((17, 8), REF)]       # 2 ligas: 1 petición de cada casa
    assert sorted(f["fixture_id"] for f in snap["partidos"]) == ["a", "b"]
    assert snap["generado"] == "2026-12-11T17:20:00Z" and fd.load(path) == snap
    assert path.read_text(encoding="utf-8").count("\n") == 4              # cabecera, un partido por línea y cierre

    api.calls.clear()
    quiet = espn({slug: [] for _, slug in fd.LEAGUES.values()})
    assert fd.refresh(api, path, NOW + pd.Timedelta(days=1), 36, BET, REF, log=lambda _: None, get=quiet) == (snap, False)
    assert api.calls == []                                                # sin partidos: no se gasta nada


def test_espn_is_asked_by_month_and_day_by_day_if_the_month_fails():
    events = {"eng.1": [soon(20), soon(30), soon(-30, "post")]}
    get = espn(events)
    assert fd.upcoming(NOW, 36, get, log=lambda _: None)[17] == 2
    assert [d for s, d in get.calls if s == "eng.1"] == ["202612"]       # nunca un rango de días: ESPN da 400

    flaky = espn(events, months_down=True)
    assert fd.upcoming(NOW, 36, flaky, log=lambda _: None)[17] == 2
    assert [d for s, d in flaky.calls if s == "eng.1"] == ["202612", "20261211", "20261212", "20261213"]

    new_year = espn({"eng.1": []})
    fd._espn_window(new_year, "eng.1", pd.Timestamp("2026-12-31T12:00Z"), pd.Timestamp("2027-01-01T20:00Z"))
    assert [d for _, d in new_year.calls] == ["202612", "202701"]


class FakeOddsApi:
    """The Odds API de mentira: los partidos de cada liga (id de OddsPapi) con Betfair y, si se da, Pinnacle."""

    def __init__(self, events=(), fail=False):
        self.events, self.fail, self.calls, self.used = list(events), fail, [], 7

    def h2h(self, tid, start, end):
        self.calls.append(tid)
        if self.fail:
            raise fd.theoddsapi.OddsApiError("/soccer_epl/odds -> HTTP 401")
        return [e for e in self.events if e["_liga"] == tid]


def odds_event(tid, start, home, away, bf, pin=None) -> dict:
    def book(key, prices):
        return {"key": key, "markets": [{"key": "h2h", "outcomes": [
            {"name": home, "price": prices[0]}, {"name": "Draw", "price": prices[1]}, {"name": away, "price": prices[2]}]}]}
    books = [book("betfair_ex_eu", bf)] + ([book("pinnacle", pin)] if pin else [])
    return {"_liga": tid, "commence_time": start, "home_team": home, "away_team": away, "bookmakers": books}


def test_with_the_odds_api_betfair_costs_no_oddspapi_request(tmp_path):
    """Betfair (y Pinnacle) del fútbol de The Odds API: OddsPapi solo se gasta en bet365. Los equipos se emparejan por
    nombre y hora, aunque vengan al revés; si The Odds API falla o no trae el partido, Betfair sale de OddsPapi."""
    get = espn({"eng.1": [soon(2)], "esp.1": [], "ita.1": [], "ger.1": [], "fra.1": [], "eng.2": []})
    start = (NOW + pd.Timedelta(hours=2)).isoformat()
    book = [fixture("a", 17, start, (2.6, 3.4, 2.9), names=("Arsenal", "Chelsea"))]
    exch = [fixture("a", 17, start, ref=(2.5, 3.5, 3.1), names=("Arsenal", "Chelsea"))]
    swapped = odds_event(17, start, "Chelsea FC", "Arsenal FC", bf=(3.0, 3.5, 2.5), pin=(3.05, 3.45, 2.45))
    api, alt = FakeApi(book=book, exch=exch), FakeOddsApi([swapped])
    snap, done = fd.refresh(api, tmp_path / fd.FILE, NOW, 4, BET, REF, log=lambda _: None, get=get, odds_api=alt)
    assert done and api.calls == [((17,), BET)] and alt.calls == [17]          # 1 petición de OddsPapi, no 2
    f = snap["partidos"][0]
    assert f["ref"] == {"101": 2.5, "102": 3.5, "103": 3.0} and f["pin"]["101"] == 2.45   # el 1 es el Arsenal
    assert snap["fuente_ref"] == "the-odds-api" and f["bolsa"] == {}
    rows = fd.rows(snap, NOW, 4, True, 10, 0.5).set_index("outcome_id")
    p_pin = 1 / 2.45 / (1 / 3.05 + 1 / 3.45 + 1 / 2.45)
    assert rows.loc["101", "p_pin_vivo"] == pytest.approx(p_pin)
    assert rows.loc["101", "ev_pin_vivo"] == pytest.approx((p_pin + fd.offer_extra(p_pin)) * 2.6 - 1)

    for other in (FakeOddsApi([swapped], fail=True),                            # The Odds API no responde
                  FakeOddsApi([odds_event(17, start, "Everton", "Fulham", bf=(2.0, 3.4, 4.0))])):  # otro partido
        api = FakeApi(book=book, exch=exch)
        snap, done = fd.refresh(api, tmp_path / "otro.json", NOW, 4, BET, REF, log=lambda _: None, get=get,
                                odds_api=other)
        assert done and api.calls == [((17,), BET), ((17,), REF)]            # Betfair, de OddsPapi
        assert snap["partidos"][0]["ref"] == {"101": 2.5, "102": 3.5, "103": 3.1} and snap["fuente_ref"] == "oddspapi"


def test_the_odds_api_client_counts_its_credits():
    calls = []

    class R:
        def __init__(self, status=200, used="12"):
            self.status_code, self.headers, self.text = status, {"x-requests-used": used}, "error"

        def json(self):
            return [{"id": "e1"}]

    def get(url, params=None, timeout=None):
        calls.append((url, params))
        return R()

    client = fd.theoddsapi.TheOddsApi("k", monthly_budget=12, get=get)
    assert client.h2h(18, NOW, NOW + pd.Timedelta(hours=4)) == [{"id": "e1"}] and client.used == 12
    url, params = calls[0]
    assert url.endswith("/sports/soccer_efl_champ/odds") and params["bookmakers"] == "betfair_ex_eu,pinnacle"
    assert params["commenceTimeFrom"] == "2026-12-11T17:20:00Z" and params["markets"] == "h2h"
    with pytest.raises(fd.theoddsapi.OddsApiError):                             # presupuesto agotado: no pide
        client.h2h(17, NOW, NOW + pd.Timedelta(hours=4))
    assert len(calls) == 1
    assert set(fd.LEAGUES) <= set(fd.theoddsapi.SPORTS)                         # cada liga del informe tiene clave


def test_nba_winner_of_the_odds_api_goes_to_its_own_game_even_with_two_los_angeles_teams_at_once():
    t = "2026-12-15T03:00:00Z"

    def ev(home, away, h, a):
        return {"commence_time": t, "home_team": home, "away_team": away, "bookmakers": [
            {"key": "betfair_ex_eu", "markets": [{"key": "h2h", "outcomes": [{"name": home, "price": h},
                                                                             {"name": away, "price": a}]}]}]}

    events = [ev("Los Angeles Lakers", "Utah Jazz", 1.40, 3.20), ev("Denver Nuggets", "Los Angeles Clippers", 1.80, 2.10)]
    fixtures = [{"fixtureId": "lal", "startTime": t, "participant1Name": "Los Angeles Lakers",
                 "participant2Name": "Utah Jazz"},
                {"fixtureId": "lac", "startTime": t, "participant1Name": "LA Clippers",       # al revés y abreviado
                 "participant2Name": "Denver Nuggets"}]
    refs = fd.theoddsapi.winner_fixtures(fixtures, events, "111", ("111", "112"))
    got = {f["fixtureId"]: f["bookmakerOdds"]["betfair-ex"]["markets"]["111"]["outcomes"] for f in refs["betfair-ex"]}
    def price(fid, oid):
        return got[fid][oid]["players"]["0"]["price"]

    assert (price("lal", "111"), price("lal", "112")) == (1.40, 3.20)
    assert (price("lac", "111"), price("lac", "112")) == (2.10, 1.80)          # participant1 = Clippers
    assert refs["pinnacle"] == []                                               # sin Pinnacle en esos partidos


def test_refresh_leaves_the_nba_and_the_coming_days_their_requests(tmp_path):
    reserve = fd.nba_reserve(NOW) + fd.football_reserve(NOW)
    assert fd.nba_reserve(NOW) == fd.NBA_PER_DAY * 21                     # del 11 al 31 de diciembre
    assert fd.football_reserve(NOW) == fd.FUTBOL_PER_DAY * 20             # del 12 al 31
    assert fd.football_reserve(pd.Timestamp("2026-12-31T17:00:00Z")) == 0
    msgs = []
    five = espn({slug: [soon(5)] for _, slug in fd.LEAGUES.values()})     # las seis ligas juegan
    api = FakeApi(used=240 - reserve - 2)                                 # caben 2, hacen falta 3
    snap, done = fd.refresh(api, tmp_path / fd.FILE, NOW, 36, BET, REF, log=msgs.append, get=five)
    assert api.calls == [] and snap["generado"] is None
    assert done                                                           # sin presupuesto: no se reintenta cada hora
    assert msgs[-1].startswith(f"[aviso] Fútbol: no se piden cuotas. Van {240 - reserve - 2} peticiones de 240")

    api = FakeApi(used=240 - reserve - 3)
    fd.refresh(api, tmp_path / fd.FILE, NOW, 36, BET, REF, log=lambda _: None, get=five)
    assert [c[1] for c in api.calls] == [BET, REF, REF]                   # 6 ligas: Betfair en dos tandas
    assert [len(c[0]) for c in api.calls] == [6, 3, 3]


def test_without_betfair_nothing_is_saved_and_the_next_run_retries(tmp_path):
    path = tmp_path / fd.FILE
    get = espn({"eng.1": [soon(2)], "esp.1": [], "ita.1": [], "ger.1": [], "fra.1": []})
    start = (NOW + pd.Timedelta(hours=2)).isoformat()
    book, exch = [fixture("a", 17, start, (2.6, 3.4, 2.9))], [fixture("a", 17, start, ref=(2.5, 3.5, 3.1))]
    down = FakeApi(book=book, exch=exch, betfair_down=True)
    snap, done = fd.refresh(down, path, NOW, 4, BET, REF, log=lambda _: None, get=get)
    assert not done and snap["generado"] is None and not path.exists()    # las de bet365 solas no sirven

    later = NOW + pd.Timedelta(hours=1)
    snap, done = fd.refresh(FakeApi(book=book, exch=exch), path, later, 4, BET, REF, log=lambda _: None, get=get,
                            scheduled=True, last=None)
    assert done and snap["generado"] == "2026-12-11T18:20:00Z" and fd.load(path) == snap


SATURDAY = pd.Timestamp("2026-12-12T11:20:00Z")


def at(ts: pd.Timestamp, state: str = "pre") -> dict:
    return {"date": ts.strftime("%Y-%m-%dT%H:%MZ"), "status": {"type": {"state": state}}}


def _weekend(used: int):
    """Sábado: Premier a las 12:30 y a las 20:00, LaLiga a las 20:00 y Bundesliga el domingo a las 14:30 (UTC)."""
    starts = {"p1": (17, "2026-12-12T12:30:00Z"), "p2": (17, "2026-12-12T20:00:00Z"),
              "l1": (8, "2026-12-12T20:00:00Z"), "b1": (35, "2026-12-13T14:30:00Z")}
    get = espn({"eng.1": [at(pd.Timestamp(starts[k][1])) for k in ("p1", "p2")],
                "esp.1": [at(pd.Timestamp(starts["l1"][1]))], "ger.1": [at(pd.Timestamp(starts["b1"][1]))],
                "ita.1": [], "fra.1": []})
    api = FakeApi(used=used, book=[fixture(k, t, st, (2.6, 3.4, 2.9)) for k, (t, st) in starts.items()],
                  exch=[fixture(k, t, st, ref=(2.5, 3.5, 3.1)) for k, (t, st) in starts.items()])
    return get, api


def test_each_game_gets_its_odds_a_little_before_it_starts_only_for_the_leagues_that_play(tmp_path):
    path, msgs = tmp_path / fd.FILE, []
    get, api = _weekend(used=60)
    hours = fd.horario.ANTES_MAX / pd.Timedelta(hours=1)

    def run(now, last):
        api.calls.clear()
        return fd.refresh(api, path, now, hours, BET, REF, log=msgs.append, get=get, scheduled=True, last=last)

    snap, done = run(SATURDAY, None)                                      # la Premier de las 12:30, dentro de 1 h 10
    assert done and api.calls == [((17,), BET), ((17,), REF)]             # solo la liga que juega: 2 peticiones

    noon = SATURDAY + pd.Timedelta(hours=3)                               # lo siguiente, a las 20:00: aún no
    assert run(noon, SATURDAY) == (snap, False) and api.calls == []
    assert msgs[-1] == "Fútbol: ningún partido pide cuotas ahora"
    assert fd.rows(snap, SATURDAY + pd.Timedelta(hours=5), 36, True, 10, 0.5).empty   # las de las 11:20, viejas

    evening = SATURDAY + pd.Timedelta(hours=7, minutes=30)                # 18:50: Premier y LaLiga a las 20:00
    snap, done = run(evening, SATURDAY)
    assert done and api.calls == [((17, 8), BET), ((17, 8), REF)]
    seen = {f["fixture_id"]: f["visto"] for f in snap["partidos"]}
    assert seen == {"p1": "2026-12-12T11:20:00Z", "p2": "2026-12-12T18:50:00Z", "l1": "2026-12-12T18:50:00Z"}
    df = fd.rows(snap, evening, 36, True, 10, 0.5).drop_duplicates("fixture_id").set_index("fixture_id")
    assert df["cuotas_de"].to_dict() == {"p2": "2026-12-12T18:50:00Z", "l1": "2026-12-12T18:50:00Z"}

    assert run(evening + pd.Timedelta(minutes=30), evening) == (fd.load(path), False)  # ya cubiertos: no se repiten
    assert api.calls == []


def _snap(*fixtures, generado=NOW) -> dict:
    snap = {"generado": None, "partidos": []}
    book, exch = [f for f, _ in fixtures], [f for _, f in fixtures]
    fd.merge(snap, book, exch, BET, REF, generado, generado + pd.Timedelta(days=3))
    return snap


def _pair(fid, start_h, book, ref, tid=17, **kw):
    start = (NOW + pd.Timedelta(hours=start_h)).isoformat()
    return fixture(fid, tid, start, book=book, **kw), fixture(fid, tid, start, ref=ref, **kw)


def test_rows_add_the_offer_to_the_teams_and_keep_the_report_columns():
    snap = _snap(_pair("a", 20, (2.6, 3.4, 2.9), (2.5, 3.5, 3.1)))
    df = fd.rows(snap, NOW, 36, offer=True, bankroll=10, kelly_fraction=0.5).set_index("outcome_id")
    s = 1 / 2.5 + 1 / 3.5 + 1 / 3.1
    p1, px = (1 / 2.5) / s, (1 / 3.5) / s
    assert df.loc["101", "p_ref"] == pytest.approx(p1)
    assert df.loc["101", "p_extra"] == pytest.approx(fd.offer_extra(p1))
    assert df.loc["101", "EV"] == pytest.approx((p1 + fd.offer_extra(p1)) * 2.6 - 1)
    assert df.loc["102", "p_extra"] == 0                                       # el empate, sin oferta
    assert df.loc["102", "EV"] == pytest.approx(px * 3.4 - 1)
    assert df.loc["102", "seleccion"] == "Empate" and df.loc["101", "seleccion"] == "Arsenal"
    assert df.loc["101", "suma_ref"] == pytest.approx(s, abs=1e-4)
    info = json.loads(df.loc["103", "liquidacion"])
    assert info == {"kind": "1x2", "deporte": "futbol", "period": "game", "ot": False, "line": 0.0, "outcome": "2",
                    "home": 1, "away": 2, "team": 2, "early2": True}
    assert "team" not in json.loads(df.loc["102", "liquidacion"])
    assert df.loc["101", "id"] == pick_id("a", fd.MARKET, "101", "0") and df.loc["101", "game_id"] == "fut:a"
    assert (df["deporte"] == "futbol").all() and (df["liga"] == "Premier League").all()
    assert (df["casa_ref"] == REF).all()

    plain = fd.rows(snap, NOW, 36, offer=False, bankroll=10, kelly_fraction=0.5)
    assert (plain["p_extra"] == 0).all() and "early2" not in plain["liquidacion"].iloc[0]


def test_rows_only_from_recent_odds_and_within_the_horizon():
    snap = _snap(_pair("a", 20, (2.6, 3.4, 2.9), (2.5, 3.5, 3.1)), _pair("far", 45, (2.6, 3.4, 2.9), (2.5, 3.5, 3.1)),
                 _pair("thin", 10, (2.6, 3.4, 2.9), (2.0, 3.0, 3.0)),   # Betfair suma 1,17: sin liquidez
                 _pair("soon", 1, (2.6, 3.4, 2.9), (2.5, 3.5, 3.1), names=("Uno", "Dos")))
    assert set(fd.rows(snap, NOW, 36, True, 10, 0.5)["fixture_id"]) == {"a", "soon"}
    later = NOW + pd.Timedelta(hours=1, minutes=30)
    assert set(fd.rows(snap, later, 36, True, 10, 0.5)["fixture_id"]) == {"a"}                    # «soon» empezó
    assert fd.rows(snap, NOW + fd.horario.ANTES_MAX, 36, True, 10, 0.5).empty   # cuotas de hace ANTES_MAX: no


def test_football_winners_by_league_tests_signals_and_caps():
    # 2: Betfair 31,6 % + oferta 1,8 % a 3,30 → +10,4 %; 1: 40,7 % + 1,8 % a 2,30 → −2,3 %
    games = [_pair(f"g{i}", 20 + i, (2.3, 3.5, 3.3), (2.45, 3.6, 3.15), names=(f"Local {i}", f"Visitante {i}"))
             for i in range(6)]                                                     # Premier League
    serie_a = [_pair(f"s{i}", 20 + i, (2.3, 3.5, 3.3), (2.45, 3.6, 3.15), tid=23,
                     names=(f"Casa {i}", f"Fuera {i}")) for i in range(6)]
    low = _pair("low", 20, (1.95, 3.5, 4.4), (2.0, 3.55, 4.75), names=("Uno", "Dos"))     # 2: +2,1 % con la oferta
    high = _pair("high", 20, (1.4, 4.8, 7.5), (1.45, 4.6, 7.0), names=("Tres", "Cuatro"))  # 2 a 7,50: fuera de rango
    fav = _pair("fav", 20, (2.2, 3.4, 3.6), (2.0, 3.6, 4.2), names=("Cinco", "Seis"))       # 1 a 2,20: +12,9 %
    snap = _snap(*games, *serie_a, low, high, fav)
    df = grade_frame(fd.rows(snap, NOW, 36, True, 10, 0.5), RULES)
    team2 = df[(df["outcome_id"] == "103") & df["fixture_id"].str.startswith("g")]
    assert (team2["veredicto"] == "ganadora").all() and team2["nota"].isin(["A", "B"]).all()   # liga «fuerte»
    assert (team2["nivel"] == "recomendada").all()
    assert team2["a_favor"].str.contains("Pago anticipado de bet365").all()
    assert team2["a_favor"].str.contains("Premier League: en el backtest la regla").all()
    assert team2["motivo"].str.contains("contando el pago anticipado, en la Premier League").all()
    weak = df[(df["outcome_id"] == "103") & df["fixture_id"].str.startswith("s")]
    assert (weak["veredicto"] == "explorar").all() and (weak["explorar_tipo"] == "futbol").all()
    assert (weak["nota"] == "C").all() and (weak["nivel"] == "prueba").all()
    assert weak["motivo"].str.contains("Por qué no es ganadora: en el backtest la regla").all()
    one = df[(df["fixture_id"] == "fav") & (df["outcome_id"] == "101")].iloc[0]
    assert one["ev_mercado"] > 0.03 and one["veredicto"] == "explorar"               # cuota < 2,50: prueba
    assert "cuota por debajo de 2.50" in one["motivo"]
    draw = df[(df["fixture_id"] == "g0") & (df["outcome_id"] == "102")].iloc[0]
    assert draw["nivel"] == "no_apostar" and draw["ev_mercado"] < -0.02                     # el empate, sin oferta
    two = df[(df["fixture_id"] == "low") & (df["outcome_id"] == "103")].iloc[0]
    assert 0.01 <= two["ev_mercado"] < 0.03 and signal_type(two, RULES)[0] == "futbol"     # de 1 a 3 %: prueba
    assert (two["veredicto"], two["nivel"], two["explorar_tipo"]) == ("explorar", "prueba", "futbol")
    assert "no llega al 3% de las recomendadas (en el backtest, las de 1% a 3% ganan al cierre un +1.5%)" in \
        two["motivo"]
    far = df[(df["fixture_id"] == "high") & (df["outcome_id"] == "103")].iloc[0]
    assert far["ev_mercado"] > 0.03 and far["veredicto"] == "descartada" and signal_type(far, RULES) is None

    # El tope del fútbol va aparte del de la NBA y hay una prueba por partido
    nba = pd.DataFrame([{"partido": f"N{i}", "veredicto": "explorar", "explorar_tipo": "principal", "ev_mercado": 0.05,
                         "liquidacion": json.dumps({"kind": "spread", "period": "game"}), "mercado": "Spread"}
                        for i in range(5)])
    both = pd.concat([df[~df["fixture_id"].str.startswith("g")], nba], ignore_index=True)
    picked = both.loc[explore_candidates(both, RULES)]
    football = both[both["veredicto"].eq("explorar") & both["explorar_tipo"].eq("futbol")]
    assert football["partido"].nunique() > MAX_EXPLORE_FUTBOL == 6 and MAX_EXPLORE == 4            # los topes se notan
    assert (picked["explorar_tipo"] == "futbol").sum() == MAX_EXPLORE_FUTBOL
    assert (picked["explorar_tipo"] == "principal").sum() == MAX_EXPLORE
    assert picked.loc[picked["explorar_tipo"] == "futbol", "partido"].is_unique


def test_betfair_money_is_kept_and_little_money_makes_it_a_test_bet():
    # Premier League, el 2 con +8–10 % de ventaja. Con mucho dinero (margen 0,8 %), recomendada. Con poco (margen
    # 5,7 %), de prueba. El libro de órdenes (exchangeMeta) se guarda y llega a la página.
    rich = _pair("rich", 20, (2.3, 3.5, 3.3), (2.45, 3.6, 3.15), names=("Rico", "Mucho"))
    poor = _pair("poor", 20, (2.3, 3.5, 3.3), (2.3, 3.4, 3.05), names=("Pobre", "Poco"))
    meta = {"availableToBack": [{"price": 3.15, "size": 412.5}, {"price": 1.01, "size": 900}],
            "availableToLay": [{"price": 3.2, "size": 88}, {"price": 3.25, "size": 10}]}
    rich[1]["bookmakerOdds"][REF]["markets"][fd.MARKET]["outcomes"]["103"]["players"]["0"]["exchangeMeta"] = meta
    snap = _snap(rich, poor)
    saved = {f["fixture_id"]: f for f in snap["partidos"]}
    assert saved["rich"]["bolsa"] == {"103": {"bf_dinero": 412.5, "bf_venta": 3.2, "bf_dinero_venta": 88.0}}
    assert saved["poor"]["bolsa"] == {}
    df = grade_frame(fd.rows(snap, NOW, 36, True, 10, 0.5), RULES).set_index(["fixture_id", "outcome_id"])
    r, p = df.loc[("rich", "103")], df.loc[("poor", "103")]
    assert (r["nivel"], r["bf_dinero"], r["bf_venta"]) == ("recomendada", 412.5, 3.2)
    assert p["ev_mercado"] > 0.03 and (p["veredicto"], p["nivel"], p["explorar_tipo"]) == ("explorar", "prueba", "futbol")
    assert "Betfair cobra un 5.7% de margen" in p["motivo"] and pd.isna(p.get("bf_dinero"))


def test_the_page_shows_every_outcome_of_each_match():
    snap = _snap(_pair("a", 20, (2.6, 3.4, 2.9), (2.5, 3.5, 3.1)))
    df = grade_frame(fd.rows(snap, NOW, 36, True, 10, 0.5), RULES)
    web = candidates(df)
    assert sorted(web["outcome_id"]) == ["101", "102", "103"] and web["linea_principal"].all()


# ---------------------------------------------------------------------------------------- resultados y cierre
def _goal(team_id: str) -> dict:
    return {"scoringPlay": True, "team": {"id": team_id}}


def finished(start: pd.Timestamp, home: str, away: str, score: tuple[int, int], seq: str) -> dict:
    ids = {"H": "10", "A": "20"}
    return {"date": start.strftime("%Y-%m-%dT%H:%MZ"), "competitions": [{
        "status": {"type": {"completed": True}},
        "competitors": [{"homeAway": "home", "score": str(score[0]),
                         "team": {"id": "10", "displayName": home, "shortDisplayName": home}},
                        {"homeAway": "away", "score": str(score[1]),
                         "team": {"id": "20", "displayName": away, "shortDisplayName": away}}],
        "details": [_goal(ids[g]) for g in seq]}]}


def _hist(start: pd.Timestamp, prices) -> dict:
    t = (start - pd.Timedelta(minutes=10)).isoformat()
    return {fd.MARKET: {"outcomes": {oid: {"players": {"0": [{"createdAt": t, "price": p, "active": True}]}}
                                     for oid, p in zip(fd.SIDES, prices)}}}


def test_update_results_reads_espn_goals_and_the_closing_odds(tmp_path):
    start = NOW - pd.Timedelta(days=1)
    snap = {"partidos": [
        {"fixture_id": "a", "torneo": 17, "inicio_utc": fd._iso(start), "p1": 1, "p2": 2,
         "local": "Arsenal", "visitante": "Chelsea"},
        # OddsPapi los da al revés que ESPN: participant1 (Everton) es el visitante
        {"fixture_id": "b", "torneo": 17, "inicio_utc": fd._iso(start), "p1": 3, "p2": 4,
         "local": "Everton", "visitante": "Liverpool"},
        {"fixture_id": "live", "torneo": 17, "inicio_utc": fd._iso(NOW - pd.Timedelta(hours=1)), "p1": 5, "p2": 6,
         "local": "Fulham", "visitante": "Brentford"},
    ]}
    get = espn({"eng.1": [finished(start, "Arsenal", "Chelsea", (2, 2), "HHAA"),
                          finished(start, "Liverpool", "Everton", (1, 2), "HAA")]})
    api = FakeApi(history={("a", BET): _hist(start, (2.0, 3.6, 3.9)),
                           ("b", BET): {fd.MARKET: _hist(start, (1.5, 4.0, 6.0))[fd.MARKET] | {"outcomes": {}}}})
    store = Store(tmp_path / "db.sqlite")
    data = {"partidos": {}, "cierre": {}}
    fd.update_results(data, snap, NOW, api, store, [BET, "bet365"], log=lambda _: None, get=get)

    assert data["partidos"]["fut:a"]["pts"] == {"1": 2, "2": 2}
    assert data["partidos"]["fut:a"]["max_lead"] == {"1": 2, "2": 0}
    assert data["partidos"]["fut:b"]["pts"] == {"3": 2, "4": 1}           # Everton (p1) ganó fuera 1-2
    assert data["partidos"]["fut:b"]["max_lead"] == {"3": 1, "4": 1}
    assert "fut:live" not in data["partidos"]                             # aún se juega
    assert data["cierre"] == {"a|101|101": 2.0, "a|101|102": 3.6, "a|101|103": 3.9}
    assert ("b", "bet365") in api.calls                                   # sin cierre en bet365.es: se prueba bet365

    # El empate 2-2 tras ir 2-0: el 1 se cobra con el pago anticipado; el 2 y la X, como siempre
    game = data["partidos"]["fut:a"]
    info = {"kind": "1x2", "deporte": "futbol", "period": "game", "ot": False, "outcome": "1", "home": 1, "away": 2,
            "team": 1, "early2": True}
    assert grade(info, game)[0] == "ganada"
    assert grade({**info, "early2": False}, game)[0] == "perdida"
    assert grade({**info, "outcome": "2", "team": 2}, game)[0] == "perdida"
    assert grade({**info, "outcome": "X"}, game)[0] == "ganada"

    api.calls.clear()
    fd.update_results(data, snap, NOW, api, store, [BET, "bet365"], log=lambda _: None, get=get)
    assert api.calls == []                                                # ni se repite «a» ni «b» el mismo día


def test_match_event_needs_a_clear_name_match():
    start = NOW - pd.Timedelta(days=1)
    f = {"fixture_id": "x", "inicio_utc": fd._iso(start), "local": "Real Madrid", "visitante": "Real Sociedad"}
    ev = lambda h, a, dt=0: {**fd.parse_goals(finished(start + pd.Timedelta(hours=dt), h, a, (1, 0), "H")),
                             "_inicio": start + pd.Timedelta(hours=dt)}
    assert fd.match_event(f, [ev("Real Madrid", "Real Sociedad"), ev("Sevilla", "Real Betis")])[1] is False
    assert fd.match_event(f, [ev("Real Sociedad", "Real Madrid")])[1] is True
    assert fd.match_event(f, [ev("Real Madrid", "Real Sociedad", dt=24)]) is None    # otro día
    assert fd.match_event(f, [ev("Getafe", "Osasuna")]) is None


def upcoming_event(hours: float, home: str, away: str, form=("WWDLW", "LLDWD")) -> dict:
    """Partido de ESPN por jugar, con la forma de cada equipo como la da el marcador de ESPN."""
    return {**soon(hours), "competitions": [{"competitors": [
        {"homeAway": "home", "form": form[0], "team": {"displayName": home, "shortDisplayName": home}},
        {"homeAway": "away", "form": form[1], "team": {"displayName": away, "shortDisplayName": away}}]}]}


def test_refresh_keeps_the_espn_form_of_each_team_for_the_page(tmp_path):
    start = (NOW + pd.Timedelta(hours=20)).isoformat()
    get = espn({"eng.1": [upcoming_event(20, "Arsenal", "Chelsea"),
                          # ESPN da al Everton de visitante: OddsPapi lo da como participant1
                          upcoming_event(20, "Liverpool", "Everton", form=("WWWWD", "LDLLL")),
                          upcoming_event(20, "Fulham", "Brentford", form=("", "XYZ"))]})   # sin forma válida
    api = FakeApi(book=[fixture("a", 17, start, (2.1, 3.4, 3.6)),
                        fixture("b", 17, start, (6.0, 4.2, 1.5), names=("Everton", "Liverpool"), ids=(3, 4)),
                        fixture("c", 17, start, (2.4, 3.3, 3.0), names=("Fulham", "Brentford"), ids=(5, 6))],
                  exch=[fixture("a", 17, start, ref=(2.2, 3.5, 3.6)),
                        fixture("b", 17, start, ref=(6.2, 4.3, 1.55), names=("Everton", "Liverpool"), ids=(3, 4)),
                        fixture("c", 17, start, ref=(2.5, 3.3, 3.1), names=("Fulham", "Brentford"), ids=(5, 6))])
    msgs: list[str] = []
    snap, _ = fd.refresh(api, tmp_path / fd.FILE, NOW, 36, BET, REF, log=msgs.append, get=get)
    by = {f["fixture_id"]: f for f in snap["partidos"]}
    assert (by["a"]["forma_local"], by["a"]["forma_visitante"]) == ("WWDLW", "LLDWD")
    assert (by["b"]["forma_local"], by["b"]["forma_visitante"]) == ("LDLLL", "WWWWD")   # en el orden de OddsPapi
    assert "forma_local" not in by["c"]
    assert any("forma de ESPN en 2" in m for m in msgs)
    assert fd.load(tmp_path / fd.FILE)["partidos"] == snap["partidos"]

    df = fd.rows(snap, NOW, 36, True, 10, 0.5).set_index("fixture_id")
    assert set(df.loc["b", "forma_local"]) == {"LDLLL"} and set(df.loc["c", "forma_visitante"]) == {""}
    page = candidates(grade_frame(fd.rows(snap, NOW, 36, True, 10, 0.5), RULES))
    assert {"forma_local", "forma_visitante"} <= set(page.columns)


def test_scheduled_reads_only_well_formed_espn_events():
    assert fd.scheduled({"date": "2026-12-12T15:00Z", "competitions": [{"competitors": [{"homeAway": "home"}]}]}) is None
    assert fd.scheduled({"competitions": []}) is None
    e = fd.scheduled(upcoming_event(3, "Girona", "Getafe", form=("wdl", None)))
    assert e["forma_l"] == "WDL" and e["forma_v"] == "" and e["local"] == "Girona"
