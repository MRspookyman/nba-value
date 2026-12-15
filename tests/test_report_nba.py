"""Mensajes del informe sobre las cuotas NBA, cuándo se piden en la nube y el informe entero sin red."""
from __future__ import annotations

from types import SimpleNamespace

import pandas as pd
import pytest
import requests

import nbavalue.__main__ as main
from nbavalue.__main__ import _nba_fixture_sample, _nba_window_note, nba_starts
from nbavalue.oddspapi import OddsPapiError, QuotaError
from nbavalue.value import LOCAL_TZ

NOW = pd.Timestamp("2026-12-12T00:33:00Z")


def test_the_log_says_why_no_nba_game_enters_the_report():
    fixtures = [{"startTime": "2026-12-12T00:10:00.000Z", "statusId": 1},   # la final de la Copa, en juego
                {"startTime": "2026-12-14T01:00:00.000Z", "statusId": 0},
                {"startTime": "2026-12-13T23:30:00.000Z", "statusId": 0}]
    note = _nba_window_note(fixtures, "bet365.es", NOW, 36)
    assert note.startswith("[aviso] bet365.es: 3 partidos NBA en OddsPapi; 0 por empezar en las próximas 36 h, "
                           "1 empezados o terminados")
    nxt = pd.Timestamp("2026-12-13T23:30:00Z").tz_convert(LOCAL_TZ)      # en la hora del sistema (Madrid en la nube)
    assert note.endswith(f"; el siguiente, el {nxt:%d/%m a las %H:%M}")

    soon = [{"startTime": "2026-12-12T23:00:00.000Z", "statusId": 0}]
    assert _nba_window_note(soon, "bet365.es", NOW, 36).endswith("1 por empezar en las próximas 36 h, "
                                                                 "0 empezados o terminados")


def test_the_log_shows_a_sample_of_what_oddspapi_returned():
    fixtures = [{"startTime": "2026-12-13T23:30:00.000Z", "statusId": 0, "participant1Name": "Bucks",
                 "participant2Name": "Grizzlies", "tournamentId": 132},
                {"startTime": "2026-12-12T00:10:00.000Z", "statusId": 1, "participant1Name": "Spurs",
                 "participant2Name": "Celtics", "tournamentId": 132}]
    lines = _nba_fixture_sample(fixtures).splitlines()
    assert lines[0].strip() == "estados (statusId: partidos): {0: 1, 1: 1}"
    assert "Spurs – Celtics" in lines[1] and "Bucks – Grizzlies" in lines[2]       # por hora de inicio


# ---------------------------------------------------------------- partidos que no vienen en la liga regular
TEAMS = pd.DataFrame({"team_id": [2, 24, 15, 29], "tri": ["BOS", "SA", "MIL", "MEM"],
                      "nick": ["Celtics", "Spurs", "Bucks", "Grizzlies"]})
SCHED = pd.DataFrame({
    "game_id": ["401909456", "401937200"],
    "start_utc": pd.to_datetime(["2026-12-12T01:00:00Z", "2026-12-13T01:00:00Z"], utc=True),
    "status": [1, 1], "home_id": [24, 29], "away_id": [2, 15],
    "home_tri": ["SA", "MEM"], "away_tri": ["BOS", "MIL"]})
FINAL = {"fixtureId": "f1", "participant1Id": 9, "participant2Id": 10, "startTime": "2026-12-12T01:00:00.000Z",
         "statusId": 0, "bookmakerOdds": {"bet365.es": {"markets": {}}}}
LEAGUE = [{"fixtureId": "x1", "participant1Id": 3, "participant2Id": 4, "startTime": "2026-12-25T17:00:00.000Z",
           "statusId": 0, "bookmakerOdds": {"bet365.es": {"markets": {}}}}]
PARTS = {"9": "San Antonio Spurs", "10": "Boston Celtics", "3": "Milwaukee Bucks", "4": "Memphis Grizzlies"}


class FakeApi:
    def __init__(self, league, by_id, tournaments):
        self.league, self.by_id, self.tournaments, self.calls = league, by_id, tournaments, []

    def resolve_bookmaker(self, wanted):
        return wanted if wanted == "bet365.es" else None

    def odds_by_tournament(self, tid, slug, cache_min):
        self.calls.append(("odds", tid, slug))
        return self.league if tid == 132 else self.by_id.get(tid, [])

    def nba_tournaments(self):
        self.calls.append(("tournaments",))
        return self.tournaments


def _cfg():
    from types import SimpleNamespace
    return SimpleNamespace(tournament_id=132, bet_bookmaker="bet365.es", bet_bookmaker_fallback="bet365",
                           odds_cache_minutes=15)


def test_espn_games_missing_from_oddspapi_are_found_by_teams():
    from nbavalue.__main__ import _espn_missing
    missing = _espn_missing(SCHED, LEAGUE, PARTS, TEAMS, NOW, 12)
    assert list(missing["game_id"]) == ["401909456"]          # la final; el MIL @ MEM empieza dentro de 24 h
    assert _espn_missing(SCHED, [FINAL], PARTS, TEAMS, NOW, 12).empty


def test_the_cup_final_is_looked_up_in_the_other_nba_tournaments(capsys):
    from nbavalue.__main__ import _feed, _nba_tournament_ids
    api = FakeApi(LEAGUE, {5001: [FINAL]}, [{"tournamentId": 5001, "tournamentName": "NBA Cup"}])
    ids = _nba_tournament_ids(_cfg(), api, SCHED, TEAMS, PARTS, NOW, 15)
    assert ids == [132, 5001]
    out = capsys.readouterr().out
    assert "ESPN tiene 1 partido(s) NBA en las próximas 12 h que no vienen en el torneo 132" in out
    assert "BOS @ SA" in out and "5001 (NBA Cup)" in out
    assert [f["fixtureId"] for f in _feed(api, ids, "bet365.es", 15)] == ["x1", "f1"]


def test_no_lookup_when_the_league_has_every_game():
    from nbavalue.__main__ import _nba_tournament_ids
    api = FakeApi(LEAGUE + [FINAL], {}, [{"tournamentId": 5001, "tournamentName": "NBA Cup"}])
    assert _nba_tournament_ids(_cfg(), api, SCHED, TEAMS, PARTS, NOW, 15) == [132]
    assert ("tournaments",) not in api.calls


def test_only_nba_tournaments_with_games_are_kept(tmp_path):
    from nbavalue.oddspapi import OddsPapi, is_nba_tournament
    from nbavalue.store import Store
    assert is_nba_tournament({"tournamentName": "NBA Cup", "tournamentSlug": "nba-cup"})
    assert is_nba_tournament({"tournamentName": "NBA", "tournamentSlug": "nba"})
    for name in ("WNBA", "NBA G League", "NBA Summer League", "NCAA Division I", "Liga ACB"):
        assert not is_nba_tournament({"tournamentName": name, "tournamentSlug": name.lower().replace(" ", "-")})
    api = OddsPapi("k", Store(tmp_path / "s.sqlite"), 240)
    rows = [{"tournamentId": 132, "tournamentName": "NBA", "upcomingFixtures": 8},
            {"tournamentId": 5001, "tournamentName": "NBA Cup", "futureFixtures": 0, "upcomingFixtures": 1},
            {"tournamentId": 5002, "tournamentName": "NBA Summer League", "upcomingFixtures": 3},
            {"tournamentId": 5003, "tournamentName": "NBA Preseason", "futureFixtures": 0}]
    calls = []
    api._get = lambda endpoint, billable=True, **params: calls.append((endpoint, params)) or rows
    assert [t["tournamentId"] for t in api.nba_tournaments()] == [132, 5001]
    assert [t["tournamentId"] for t in api.nba_tournaments()] == [132, 5001]
    assert calls == [("tournaments", {"sportId": 11})]               # la segunda vez, de la caché


# ---------------------------------------------------------------- la NBA en la ejecución de cada hora
EVENING = SCHED.assign(start_utc=pd.to_datetime(["2026-12-13T18:00:00Z", "2026-12-14T00:30:00Z"], utc=True))


def _args(**kw):
    return SimpleNamespace(**{"refresh": False, "refresh_odds": False, "hours": 36, **kw})


def test_nba_starts_are_the_games_still_to_play():
    assert nba_starts(SCHED.assign(status=[3, 1]), NOW) == [pd.Timestamp("2026-12-13T01:00:00Z")]  # el 1.º terminó
    assert nba_starts(SCHED, pd.Timestamp("2026-12-14T00:00:00Z")) == []


def test_in_the_cloud_nba_odds_are_asked_when_a_game_asks_for_them_and_reused_while_fresh(capsys):
    estado = {"nba": None}
    morning = pd.Timestamp("2026-12-13T09:17:00Z")                       # el primero, dentro de casi 9 h
    assert main._nba_plan(_cfg(), _args(), EVENING, morning, estado, False) == (None, False)
    first = EVENING["start_utc"].iloc[0].tz_convert(LOCAL_TZ)
    assert f"el siguiente empieza el {first:%d/%m a las %H:%M}" in capsys.readouterr().out

    assert main._nba_plan(_cfg(), _args(), EVENING, pd.Timestamp("2026-12-13T16:17:00Z"), estado, False) == \
        (None, False)                                                    # 1 h 43 min antes: aún no
    before = pd.Timestamp("2026-12-13T16:47:00Z")                        # 1 h 13 min antes: se piden
    assert main._nba_plan(_cfg(), _args(), EVENING, before, estado, False) == (15, True)
    estado["nba"] = before
    an_hour_later = before + pd.Timedelta(hours=1)                       # las de hace 1 h, de la caché
    assert main._nba_plan(_cfg(), _args(), EVENING, an_hour_later, estado, False) == (61, False)

    assert main._nba_plan(_cfg(), _args(), EVENING, morning, {"nba": None}, True) == (15, True)   # a mano
    assert main._nba_plan(_cfg(), _args(hours=6), EVENING, morning, {"nba": None}, True) == (None, False)
    assert main._nba_plan(_cfg(), _args(), EVENING, morning, None, False) == (15, False)  # en local, siempre
    assert main._nba_plan(_cfg(), _args(refresh_odds=True), EVENING, morning, None, False) == (0, False)


def test_an_oddspapi_failure_leaves_the_report_without_the_nba(monkeypatch):
    monkeypatch.setattr(main.nba_data, "schedule", lambda cfg, refresh=False: EVENING)
    monkeypatch.setattr(main.nba_data, "teams_from_schedule", lambda sched: TEAMS)
    monkeypatch.setattr(main.nba_data, "player_logs", lambda cfg, refresh=False: None)

    class Down:
        def __init__(self, exc):
            self.exc = exc

        def markets(self):
            raise self.exc

    before = pd.Timestamp("2026-12-13T16:47:00Z")
    for exc in (OddsPapiError("/v4/markets -> HTTP 500"), requests.ConnectionError("sin red")):
        estado = {"nba": None}
        df, *rest = main._nba(_cfg(), _args(), Down(exc), None, before, estado, False)
        assert df.empty and rest == [None, None, 0]
        assert estado["nba"] is None                                     # la ejecución siguiente lo reintenta
    estado = {"nba": None}
    main._nba(_cfg(), _args(), Down(QuotaError("presupuesto alcanzado")), None, before, estado, False)
    assert estado["nba"] == before                                       # sin presupuesto: no se reintenta cada hora


def test_reused_nba_odds_say_how_old_they_are(monkeypatch):
    """Si la ejecución la pide el fútbol, la NBA reutiliza sus cuotas de hasta 2 h: llevan su hora (`cuotas_de`)
    para que la app no las apueste como si fueran de ahora."""
    monkeypatch.setattr(main.nba_data, "schedule", lambda cfg, refresh=False: EVENING)
    monkeypatch.setattr(main, "_nba_odds", lambda *a: (pd.DataFrame([{"partido": "x"}]), "bet365.es", "betfair-ex", 1))
    before = pd.Timestamp("2026-12-13T16:47:00Z")
    estado = {"nba": None}
    assert main._nba(_cfg(), _args(), None, None, before, estado, False)[0]["cuotas_de"].iloc[0] == \
        "2026-12-13T16:47:00Z"                                              # pedidas ahora
    later = before + pd.Timedelta(hours=1, minutes=30)
    assert main._nba(_cfg(), _args(), None, None, later, estado, False)[0]["cuotas_de"].iloc[0] == \
        "2026-12-13T16:47:00Z"                                              # reutilizadas: las de antes


# ---------------------------------------------------------------- de las cuotas a la página, sin red
def _fake_report(monkeypatch, tmp_path, **env):
    """OddsPapi y ESPN falsos para `report` entero: Celtics (participant1) - Spurs con el ganador y un total de bet365
    y el ganador de Betfair. Devuelve (cfg, args, inicio del partido, casas pedidas a OddsPapi)."""
    import argparse

    from nbavalue.config import load_config

    for key, value in {"DATA_DIR": str(tmp_path / "data"), "REPORTS_DIR": str(tmp_path / "reports"), "FUTBOL": "0",
                       "NBA_OFERTA_20": "0", "REF_BOOKMAKER": "betfair-ex", "MIN_EV": "0.03",
                       "THE_ODDS_API_KEY": "", **env}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.chdir(tmp_path)
    start = pd.Timestamp.now(tz="UTC").floor("min") + pd.Timedelta(hours=3)
    sched = pd.DataFrame({"game_id": ["401"], "start_utc": [start], "status": [1], "home_id": [2], "away_id": [24],
                          "home_tri": ["BOS"], "away_tri": ["SA"], "date_et": [start.tz_localize(None).normalize()]})
    plogs = pd.DataFrame(columns=["PLAYER_ID", "PLAYER_NAME", "TEAM_ID", "GAME_ID", "GAME_DATE", "MIN"])
    monkeypatch.setattr(main.nba_data, "schedule", lambda cfg, refresh=False: sched)
    monkeypatch.setattr(main.nba_data, "teams_from_schedule", lambda s: TEAMS)
    monkeypatch.setattr(main.nba_data, "player_logs", lambda cfg, refresh=False: plogs)
    monkeypatch.setattr(main, "fetch_injuries", lambda store: ([], None))

    def market(mid, mtype, handicap, outcomes):
        return {"marketId": mid, "marketName": f"{mtype} (incl. overtime)", "marketType": mtype, "period": "result",
                "handicap": handicap, "playerProp": False,
                "outcomes": [{"outcomeId": o, "outcomeName": n} for o, n in outcomes]}

    catalog = {str(m["marketId"]): m for m in (market(111, "moneyline", 0, [(111, "1"), (112, "2")]),
                                                 market(600, "totals", 224.5, [(600, "Over"), (601, "Under")]))}

    def fixture(slug, prices):
        mk = {mid: {"marketActive": True, "outcomes": {oid: {"players": {"0": {"active": True, "price": p}}}
                                                       for oid, p in outs.items()}}
              for mid, outs in prices.items()}
        return {"fixtureId": "fx", "participant1Id": 10, "participant2Id": 9, "statusId": 0,
                "participant1Name": "Boston Celtics", "participant2Name": "San Antonio Spurs",
                "startTime": start.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                "bookmakerOdds": {slug: {"bookmakerIsActive": True, "fixturePath": "https://bet365", "markets": mk}}}

    odds = {"bet365.es": [fixture("bet365.es", {"111": {"111": 2.60, "112": 1.50}, "600": {"600": 1.90, "601": 1.90}})],
            "betfair-ex": [fixture("betfair-ex", {"111": {"111": 2.40, "112": 1.70}})]}
    asked: list[str] = []

    class Api:
        def __init__(self, *args):
            pass

        markets = staticmethod(lambda: catalog)
        participants = staticmethod(lambda refresh=False: {"10": "Boston Celtics", "9": "San Antonio Spurs"})
        resolve_bookmaker = staticmethod(lambda wanted: wanted if wanted in odds else None)
        usage = staticmethod(lambda: (100, 250))
        has_player_props = staticmethod(lambda slug: False)
        subscription = staticmethod(lambda: {})

        @staticmethod
        def odds_by_tournament(tid, slug, cache_min):
            asked.append(slug)
            return odds[slug] if tid == 132 else []

    monkeypatch.setattr(main, "OddsPapi", Api)
    args = argparse.Namespace(hours=36, min_ev=None, top=15, all=False, no_ref=False, refresh_odds=False,
                              refresh=False, no_open=True)
    return load_config(), args, start, asked


def test_report_goes_from_the_odds_to_the_page_with_betfair_as_the_only_probability(monkeypatch, tmp_path):
    """`report` entero con OddsPapi y ESPN falsos: la probabilidad es la de Betfair sin margen (el punto medio entre
    comprar y vender cada lado), el Ganador con ventaja entra en el plan y la página sale escrita."""
    import argparse
    import json
    import re

    cfg, args, _, _ = _fake_report(monkeypatch, tmp_path)
    df = main.cmd_report(cfg, args, signals_summary={})

    fair = (1 / 2.40 + 1 - 1 / 1.70) / 2
    bos = df[df["seleccion"] == "Boston Celtics"].iloc[0]
    assert "p_modelo" not in df
    assert bos["p"] == pytest.approx(fair) and bos["EV"] == pytest.approx(fair * 2.60 - 1)
    assert bos["veredicto"] == "ganadora" and bos["en_plan"] and bos["nivel"] == "recomendada"
    assert len(df) == 2  # el total no tiene precio de Betfair: no se valora
    html = (tmp_path / "reports" / "index.html").read_text(encoding="utf-8")
    rows = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S)[1])
    assert [r["seleccion"] for r in rows if r["en_plan"]] == ["Boston Celtics"]
    assert "peso_modelo" not in json.loads(re.search(r'<script id="planinfo" type="application/json">(.*?)</script>',
                                                      html, re.S)[1])
    stricter = main.cmd_report(cfg, argparse.Namespace(**{**vars(args), "min_ev": 0.10}), signals_summary={})
    assert not stricter.loc[stricter["seleccion"] == "Boston Celtics", "en_plan"].any()   # --min-ev también elige


def test_with_the_odds_api_betfair_and_pinnacle_come_from_it_and_oddspapi_only_gives_bet365(monkeypatch, tmp_path):
    """Con THE_ODDS_API_KEY, Betfair (y Pinnacle, solo apuntado) del ganador salen de The Odds API, que da los
    equipos al revés que OddsPapi: OddsPapi solo se pide para bet365. Si The Odds API falla, Betfair sale de OddsPapi."""
    cfg, args, start, asked = _fake_report(monkeypatch, tmp_path, THE_ODDS_API_KEY="k")
    event = {"commence_time": start.isoformat(), "home_team": "San Antonio Spurs", "away_team": "Boston Celtics",
             "bookmakers": [{"key": book, "markets": [{"key": "h2h", "outcomes": [
                 {"name": "Boston Celtics", "price": bos}, {"name": "San Antonio Spurs", "price": sas}]}]}
                 for book, bos, sas in (("betfair_ex_eu", 2.40, 1.70), ("pinnacle", 2.30, 1.70))]}
    calls = []

    class OddsApi:
        def __init__(self, *args):
            pass

        @staticmethod
        def odds(sport, start, end):
            calls.append(sport)
            return [event]

    monkeypatch.setattr(main, "TheOddsApi", OddsApi)
    df = main.cmd_report(cfg, args, signals_summary={})
    assert set(asked) == {"bet365.es"} and calls == ["basketball_nba"]
    bos = df[df["seleccion"] == "Boston Celtics"].iloc[0]
    fair = (1 / 2.40 + 1 - 1 / 1.70) / 2
    assert bos["casa_ref"] == "betfair-ex" and bos["p"] == pytest.approx(fair) and bos["en_plan"]
    assert bos["p_pin_vivo"] == pytest.approx((1 / 2.30) / (1 / 2.30 + 1 / 1.70))
    assert len(df) == 2                                   # el total: sin Betfair, no se valora

    class Down(OddsApi):
        @staticmethod
        def odds(sport, start, end):
            raise requests.ConnectionError("sin red")

    monkeypatch.setattr(main, "TheOddsApi", Down)
    asked.clear()
    args.refresh_odds = True                              # sin la caché de la consulta anterior
    df = main.cmd_report(cfg, args, signals_summary={})
    assert set(asked) == {"bet365.es", "betfair-ex"}
    assert df.loc[df["seleccion"] == "Boston Celtics", "p"].iloc[0] == pytest.approx(fair)


def test_test_bets_are_only_proposed_with_apuestas_prueba(monkeypatch, tmp_path):
    """Sin APUESTAS_PRUEBA (desde el 15/12/2026) la página solo propone recomendadas: la prueba que habría (el Ganador
    con menos ventaja que el mínimo) se queda sin proponer, y la página lo dice. Con APUESTAS_PRUEBA=1, como antes."""
    import json
    import re

    def run(**env):
        cfg, args, _, _ = _fake_report(monkeypatch, tmp_path, MIN_EV="0.15", **env)   # Betfair ve +7,7 %
        df = main.cmd_report(cfg, args, signals_summary={})
        html = (tmp_path / "reports" / "index.html").read_text(encoding="utf-8")
        plan = json.loads(re.search(r'<script id="planinfo" type="application/json">(.*?)</script>', html, re.S)[1])
        return df, plan

    df, plan = run()
    bos = df[df["seleccion"] == "Boston Celtics"].iloc[0]
    assert bos["veredicto"] == "explorar" and not bos["en_explorar"] and not df["en_plan"].any()
    assert plan["pruebas"] is False
    df, plan = run(APUESTAS_PRUEBA="1")
    assert df.loc[df["seleccion"] == "Boston Celtics", "en_explorar"].iloc[0] and plan["pruebas"] is True
