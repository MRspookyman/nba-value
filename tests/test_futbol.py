import math

import pandas as pd
import pytest

from nbavalue import futbol

HEADER = ("Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,B365H,B365D,B365A,BFEH,BFED,BFEA,PSH,PSD,PSA,AvgH,AvgD,AvgA,"
          "B365CH,B365CD,B365CA,BFECH,BFECD,BFECA,PSCH,PSCD,PSCA")


def _csv(path, rows, header=HEADER, bom=False):
    text = "\n".join([header, *rows]) + "\n"
    path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + text.encode("latin-1"))
    return path


def _match(date, home, away, ftr, b365, bfe, ps, avg, b365c, bfec, psc):
    fmt = lambda xs: ",".join("" if x is None else str(x) for x in xs)  # noqa: E731
    return f"E0,{date},15:00,{home},{away},1,0,{ftr},{fmt(b365)},{fmt(bfe)},{fmt(ps)},{fmt(avg)},{fmt(b365c)}," \
           f"{fmt(bfec)},{fmt(psc)}"


@pytest.fixture
def frame(tmp_path):
    # Partido 1: bet365 paga 2,30 al local y Betfair lo ve al 47,6 % sin margen → ventaja ≈ +9,5 %. Gana el local.
    # Partido 2: sin ventaja; gana el visitante. Partido 3 (otra temporada, fecha con año de 2 cifras): ventaja en el
    # empate, sin cierre de Pinnacle (se usa el de Betfair) y pierde.
    a = _csv(tmp_path / "2526_E0.csv", [
        _match("16/08/2025", "Arsenal", "Leeds", "H", (2.30, 3.40, 3.10), (2.08, 3.60, 3.90), (2.10, 3.55, 3.80),
               (2.20, 3.40, 3.30), (2.10, 3.50, 3.60), (2.00, 3.70, 4.10), (2.02, 3.65, 4.00)),
        _match("17/08/2025", "Spurs", "Burnley", "A", (1.50, 4.20, 6.50), (1.52, 4.50, 7.40), (1.53, 4.40, 7.20),
               (1.51, 4.30, 6.80), (1.50, 4.30, 7.00), (1.52, 4.50, 7.40), (1.53, 4.40, 7.20)),
    ], bom=True)
    b = _csv(tmp_path / "2425_E0.csv", [
        _match("17/08/24", "Chelsea", "City", "H", (3.00, 3.80, 2.30), (3.10, 3.50, 2.40), (3.05, 3.55, 2.38),
               (3.00, 3.60, 2.35), (3.10, 3.40, 2.40), (3.20, 3.30, 2.40), (None, None, None)),
    ])
    return futbol.load([a, b])


def test_load_reads_both_date_formats_the_bom_and_the_season(frame):
    assert len(frame) == 3
    assert list(frame["temporada"]) == ["2526", "2526", "2425"]
    assert frame["fecha"].dt.strftime("%Y-%m-%d").tolist() == ["2025-08-16", "2025-08-17", "2024-08-17"]
    assert "Div" in frame.columns  # el BOM no se queda en el nombre de la primera columna


def test_fair_removes_the_margin_and_needs_all_three_prices():
    odds = pd.DataFrame({"H": [2.0, 2.0], "D": [4.0, None], "A": [4.0, 4.0]})
    p = futbol.fair(odds)
    assert p.iloc[0].sum() == pytest.approx(1.0)
    assert p.iloc[0]["H"] == pytest.approx(0.5)
    assert p.iloc[1].isna().all()


def test_odds_use_the_first_prefix_with_data():
    df = pd.DataFrame({"AvgH": [None, 2.0], "AvgD": [None, 3.0], "AvgA": [None, 4.0],
                       "BbAvH": [2.5, 9.0], "BbAvD": [3.1, 9.0], "BbAvA": [2.9, 9.0]})
    out = futbol._odds(df, ("Avg", "BbAv"))
    assert out.loc[0].tolist() == [2.5, 3.1, 2.9]
    assert out.loc[1].tolist() == [2.0, 3.0, 4.0]


def test_signals_keep_the_nba_filters(frame):
    cand = futbol.candidates(frame)
    assert len(cand) == 9
    sig = futbol.signals(cand, "betfair", 0.03)
    picks = {(r.partido, r.resultado) for r in sig.itertuples()}
    assert (0, "H") in picks  # 2,30 frente al 47,6 % de Betfair
    p_home = (1 / 2.08) / (1 / 2.08 + 1 / 3.60 + 1 / 3.90)
    assert sig.set_index(["partido", "resultado"]).loc[(0, "H"), "ev"] == pytest.approx(p_home * 2.30 - 1)
    assert all(futbol.MIN_ODDS <= c <= futbol.MAX_ODDS for c in sig["cuota"])
    # la banda de 1 a 3 % no repite las de 3 % o más
    low = futbol.signals(cand, "betfair", 0.01, 0.03)
    assert not set(zip(low["partido"], low["resultado"])) & picks


def test_signals_drop_big_gaps_and_long_odds():
    cand = pd.DataFrame({"cuota": [6.0, 2.0, 2.0], "p_casa": [0.16, 0.30, 0.48], "p_betfair": [0.20, 0.55, 0.53]})
    sig = futbol.signals(cand, "betfair", 0.03)
    assert sig.index.tolist() == [2]  # cuota de 6 fuera; 25 puntos de diferencia fuera


def test_metrics_measure_clv_against_the_close_and_profit_with_the_result(frame):
    cand = futbol.candidates(frame)
    sig = futbol.signals(cand, "betfair", 0.03)
    one = sig[(sig["partido"] == 0) & (sig["resultado"] == "H")]
    m = futbol.metrics(one)
    pc = (1 / 2.02) / (1 / 2.02 + 1 / 3.65 + 1 / 4.00)  # cierre de Pinnacle sin margen
    assert m["clv_bolsa"] == pytest.approx(pc * 2.30 - 1)
    pc365 = (1 / 2.10) / (1 / 2.10 + 1 / 3.50 + 1 / 3.60)
    assert m["clv_bet365"] == pytest.approx(pc365 * 2.30 - 1)
    assert m["beneficio"] == pytest.approx(1.30)
    assert m["clv_bolsa_ic"] is None  # con un solo partido no hay intervalo


def test_metrics_fall_back_to_the_betfair_close_and_cluster_by_match(frame):
    cand = futbol.candidates(frame)
    third = cand[cand["partido"] == 2]
    assert third["pc_pinnacle"].isna().all() and third["pc_bolsa"].notna().all()
    two = pd.concat([third.assign(ev=0.05).iloc[:2], cand[cand["partido"] == 0].assign(ev=0.05).iloc[:1]])
    m = futbol.metrics(two)
    assert (m["apuestas"], m["partidos"]) == (3, 2)
    per_match = [two[two["partido"] == 2]["beneficio"].mean(), two[two["partido"] == 0]["beneficio"].mean()]
    assert m["beneficio"] == pytest.approx(sum(per_match) / 2)
    assert m["beneficio_ic"] is not None and m["beneficio_ic"][0] < m["beneficio"] < m["beneficio_ic"][1]


def test_report_runs_and_says_when_a_reference_is_missing(frame, tmp_path):
    text = futbol.backtest_report(frame)
    assert "| 25/26 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |" in text
    assert "| 24/25 | 1 | 1 | 1 | 1 | 0 | 1 | 1 |" in text
    assert "Columnas de Betfair: BFEA, BFECA, BFECD, BFECH, BFED, BFEH." in text
    assert "| Betfair Exchange | 5 % o más |" in text
    assert "## Betfair Exchange, ventaja de 3 % o más, por partes" in text
    old = futbol.load([_csv(tmp_path / "1920_E0.csv", ["E0,10/08/19,Liverpool,Norwich,H,1.5,4,6"],
                            header="Div,Date,HomeTeam,AwayTeam,FTR,B365H,B365D,B365A")])
    text = futbol.backtest_report(old)
    assert "| Betfair Exchange | – | sin datos |" in text
    assert "Columnas de Betfair: ninguna." in text
    assert "| Todas | 2 | 2,75 | 50 % | – (–) | – (–) | −25,0 % (–) |" in text  # 1,5 gana y 4 pierde; 6 fuera
    assert "No se pudo" in futbol.backtest_report(pd.DataFrame())


def test_download_caches_old_seasons_and_skips_missing_files(tmp_path):
    calls = []

    class Resp:
        def __init__(self, status, body=b""):
            self.status_code, self.content = status, body

    class Session:
        def get(self, url, **kw):
            calls.append(url)
            return Resp(404) if "/2627/" in url else Resp(200, b"x" * 200)

    old = tmp_path / "2425_E0.csv"
    old.write_bytes(b"ya estaba")
    paths = futbol.download(tmp_path, ["E0"], ("2425", "2526", "2627"), log=lambda *_: None, session=Session())
    assert paths == [old, tmp_path / "2526_E0.csv"]
    assert old.read_bytes() == b"ya estaba"
    assert [u.rsplit("/", 2)[1] for u in calls] == ["2526", "2627"]


# ------------------------------------------------------------------------------------------------- OddsPapi
MARKETS = [
    {"marketId": 104, "sportId": 10, "marketType": "1x2", "period": "firsthalf",
     "outcomes": [{"outcomeId": 1041}, {"outcomeId": 1042}, {"outcomeId": 1043}]},
    {"marketId": 101, "sportId": 10, "marketType": "1x2", "period": "fulltime", "marketName": "1X2",
     "outcomes": [{"outcomeId": 101, "outcomeName": "1"}, {"outcomeId": 102, "outcomeName": "X"},
                  {"outcomeId": 103, "outcomeName": "2"}]},
    {"marketId": 111, "sportId": 11, "marketType": "moneyline", "period": "fulltime", "outcomes": []},
]
TOURS = [
    {"tournamentId": 17, "tournamentName": "Premier League", "categoryName": "England", "futureFixtures": 30},
    {"tournamentId": 999, "tournamentName": "Premier League", "categoryName": "Russia", "futureFixtures": 40},
    {"tournamentId": 8, "tournamentName": "LaLiga", "categoryName": "Spain", "futureFixtures": 30},
    {"tournamentId": 23, "tournamentName": "Serie A Italia", "categoryName": "Italia", "futureFixtures": 30},
]


def _fx(fid, tid, start, slug, prices, names=("Local", "Visitante")):
    outcomes = {str(o): {"players": {"0": {"price": p, "active": True}}} for o, p in zip((101, 102, 103), prices)}
    return {"fixtureId": fid, "tournamentId": tid, "startTime": start, "participant1Name": names[0],
            "participant2Name": names[1], "bookmakerOdds": {slug: {"markets": {"101": {"outcomes": outcomes}}}}}


def test_find_tournaments_by_name_and_country_or_by_id():
    found = futbol.find_tournaments(TOURS)
    assert [t["tournamentId"] for t in found] == [17, 8, 23]  # Rusia no; Serie A por su id


def test_one_x_two_prefers_the_full_time_market():
    assert futbol.one_x_two(MARKETS, 10)["marketId"] == 101
    assert futbol.one_x_two(MARKETS, 12) is None


def test_fixture_signals_compare_bet365_with_betfair_before_the_start():
    now = pd.Timestamp("2026-12-11 12:00", tz="UTC")
    book = [_fx("a", 17, "2026-12-13T15:00:00Z", "bet365.es", (2.30, 3.40, 3.10)),
            _fx("b", 17, "2026-12-11T10:00:00Z", "bet365.es", (2.30, 3.40, 3.10)),  # ya empezado
            _fx("c", 8, "2026-12-13T20:00:00Z", "bet365.es", (1.50, 4.20, 6.50))]  # sin Betfair
    exch = [_fx("a", 17, "2026-12-13T15:00:00Z", "betfair-ex", (2.08, 3.60, 3.90)),
            _fx("b", 17, "2026-12-11T10:00:00Z", "betfair-ex", (2.08, 3.60, 3.90))]
    sig, count = futbol.fixture_signals(book, exch, "bet365.es", "betfair-ex", MARKETS[1], now)
    assert count == {"17": {"bet": 2, "ref": 2, "ambas": 2}, "8": {"bet": 1, "ref": 0, "ambas": 0}}
    assert [(s["partido"], s["apuesta"]) for s in sig] == [("Local – Visitante", "Local (1)")]
    assert sig[0]["ev"] == pytest.approx(sig[0]["p_ref"] * 2.30 - 1)
    assert math.isclose(sum(futbol.fair(pd.DataFrame([[2.08, 3.60, 3.90]])).iloc[0]), 1)


class FakeApi:
    def __init__(self, used=60, limit=250, fail_multi=False):
        self.used, self.limit, self.fail_multi, self.calls = used, limit, fail_multi, []

    def usage(self):
        return self.used, self.limit

    def resolve_bookmaker(self, wanted):
        return {"bet365.es": "bet365.es", "betfair-ex": "betfair-ex", "pinnacle": "pinnacle+30"}.get(wanted)

    def _get(self, endpoint, billable=True, **params):
        from nbavalue.oddspapi import OddsPapiError

        self.calls.append((endpoint, params))
        self.used += billable
        if endpoint == "tournaments":
            return TOURS
        if endpoint == "markets":
            return MARKETS
        if endpoint == "odds-by-tournaments":
            if params["bookmaker"] == "betfair-ex":
                if self.fail_multi and "," in params["tournamentIds"]:
                    raise OddsPapiError("demasiados torneos")
                return [_fx("a", 17, "2099-12-13T15:00:00Z", "betfair-ex", (2.08, 3.60, 3.90))]
            return {"a": _fx("a", 17, "2099-12-13T15:00:00Z", "bet365.es", (2.30, 3.40, 3.10))}
        raise AssertionError(endpoint)


def test_discover_reports_ids_market_and_signals_within_its_budget():
    api = FakeApi()
    text = futbol.discover(api, "bet365.es", "betfair-ex", log=lambda *_: None)
    assert [c[0] for c in api.calls] == ["tournaments", "markets", "odds-by-tournaments", "odds-by-tournaments"]
    assert api.calls[2][1]["tournamentIds"] == "17,8,23"
    assert "| Premier League | 17 | England | 30 |" in text
    assert "101: 1X2 (fulltime); resultados 101 = 1, 102 = X, 103 = 2." in text
    assert "| Premier League | 1 | 1 | 1 |" in text
    assert "## Señales de ahora (ventaja de 1 % o más según Betfair, filtros de las ganadoras): 1" in text
    assert "Peticiones gastadas: 4 (van 64 de 250 este mes)." in text


def test_discover_retries_betfair_with_one_league_and_respects_the_nba_reserve():
    api = FakeApi(fail_multi=True)
    futbol.discover(api, "bet365.es", "betfair-ex", log=lambda *_: None)
    assert [c[1].get("tournamentIds") for c in api.calls[3:]] == ["17,8,23", "17"]
    tight = FakeApi(used=250 - futbol.NBA_RESERVE)
    text = futbol.discover(tight, "bet365.es", "betfair-ex", log=lambda *_: None)
    assert tight.calls == [] and "Peticiones gastadas: 0" in text
