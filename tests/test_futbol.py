import math
from datetime import date

import pandas as pd
import pytest

from nbavalue import futbol, futbol_diario
from nbavalue.selection import Rules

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
    return {"fixtureId": fid, "tournamentId": tid, "startTime": start, "participant1Id": 1, "participant2Id": 2,
            "participant1Name": names[0], "participant2Name": names[1],
            "bookmakerOdds": {slug: {"markets": {"101": {"outcomes": outcomes}}}}}


RULES = Rules(min_ev=0.03, max_odds=5.0, kelly_fraction=0.5, min_stake=0.10, max_picks=10, max_exposure=1.0)
NOW = pd.Timestamp("2026-12-11 12:00", tz="UTC")


def test_find_tournaments_by_name_and_country_or_by_id():
    found = futbol.find_tournaments(TOURS)
    assert [t["tournamentId"] for t in found] == [17, 8, 23]  # Rusia no; Serie A por su id


def test_one_x_two_prefers_the_full_time_market():
    assert futbol.one_x_two(MARKETS, 10)["marketId"] == 101
    assert futbol.one_x_two(MARKETS, 12) is None


def test_fixture_signals_use_the_daily_rule_before_the_start():
    book = [_fx("a", 17, "2026-12-13T15:00:00Z", "bet365.es", (2.30, 3.40, 3.10)),
            _fx("b", 17, "2026-12-11T10:00:00Z", "bet365.es", (2.30, 3.40, 3.10)),  # ya empezado
            _fx("c", 8, "2026-12-13T20:00:00Z", "bet365.es", (1.50, 4.20, 6.50))]  # sin Betfair
    exch = [_fx("a", 17, "2026-12-13T15:00:00Z", "betfair-ex", (2.08, 3.60, 3.90)),
            _fx("b", 17, "2026-12-11T10:00:00Z", "betfair-ex", (2.08, 3.60, 3.90))]
    sig, count = futbol.fixture_signals(book, exch, "bet365.es", "betfair-ex", NOW, RULES)
    assert count == {"17": {"bet": 2, "ref": 2, "ambas": 2}, "8": {"bet": 1, "ref": 0, "ambas": 0}}
    assert list(zip(sig["partido"], sig["seleccion"])) == [("Local – Visitante", "Local")]  # el 1, con la oferta
    r = sig.iloc[0]
    assert r["p_extra"] > 0 and r["EV"] == pytest.approx((r["p_ref"] + r["p_extra"]) * 2.30 - 1)
    plain, _ = futbol.fixture_signals(book, exch, "bet365.es", "betfair-ex", NOW, RULES, offer=False)
    assert plain.empty                                                  # sin la oferta no es señal
    assert math.isclose(sum(futbol.fair(pd.DataFrame([[2.08, 3.60, 3.90]])).iloc[0]), 1)


class FakeApi:
    monthly_budget = 240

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
                return [_fx("a", 17, "2026-12-13T15:00:00Z", "betfair-ex", (2.08, 3.60, 3.90))]
            return {"a": _fx("a", 17, "2026-12-13T15:00:00Z", "bet365.es", (2.30, 3.40, 3.10))}
        raise AssertionError(endpoint)


def test_discover_reports_ids_market_and_signals_within_its_budget():
    api = FakeApi()
    text = futbol.discover(api, "bet365.es", "betfair-ex", RULES, log=lambda *_: None, now=NOW)
    assert [c[0] for c in api.calls] == ["tournaments", "markets", "odds-by-tournaments", "odds-by-tournaments"]
    assert api.calls[2][1]["tournamentIds"] == "17,8,23"
    assert "| Premier League | 17 | England | 30 |" in text
    assert "101: 1X2 (fulltime); resultados 101 = 1, 102 = X, 103 = 2." in text
    assert "| Premier League | 1 | 1 | 1 |" in text
    assert ("## Señales de ahora (ventaja de 1 % o más según Betfair con el pago anticipado, filtros de las "
            "ganadoras): 1") in text
    assert "Peticiones gastadas: 4 (van 64 de 240 este mes)." in text


def test_discover_retries_betfair_with_one_league_and_leaves_the_month_its_requests():
    api = FakeApi(fail_multi=True)
    futbol.discover(api, "bet365.es", "betfair-ex", RULES, log=lambda *_: None, now=NOW)
    assert [c[1].get("tournamentIds") for c in api.calls[3:]] == ["17,8,23", "17"]
    reserve = futbol_diario.nba_reserve(NOW) + futbol_diario.football_reserve(NOW)
    tight = FakeApi(used=240 - reserve)                                 # lo que queda es de la NBA y el fútbol
    text = futbol.discover(tight, "bet365.es", "betfair-ex", RULES, log=lambda *_: None, now=NOW)
    assert tight.calls == [] and "Peticiones gastadas: 0" in text


# ------------------------------------------------------------------------------------- pago anticipado (2 goles)
def test_power_method_gives_less_to_long_odds_and_nothing_changes_without_margin():
    odds = pd.DataFrame({"H": [1.50, 2.0], "D": [4.20, 4.0], "A": [7.00, 4.0]})
    mult, power = futbol.fair(odds), futbol.fair(odds, "pot")
    assert power.sum(axis=1).tolist() == pytest.approx([1.0, 1.0])
    assert power.at[0, "A"] < mult.at[0, "A"] and power.at[0, "H"] > mult.at[0, "H"]
    assert power.loc[1].tolist() == pytest.approx([0.5, 0.25, 0.25])  # 1/2 + 1/4 + 1/4 = 1: sin margen


@pytest.mark.parametrize("seq, expected", [("HHA", (2, 0)), ("AAHHH", (1, 2)), ("", (0, 0))])
def test_leads_are_the_biggest_lead_of_each_side(seq, expected):
    assert futbol.leads(seq) == expected
    assert all(math.isnan(x) for x in futbol.leads(None))


def _event(date, home, away, score, goals, completed=True, own=()):
    details = [{"scoringPlay": True, "team": {"id": "1" if g == "H" else "2"}, "ownGoal": n in own}
               for n, g in enumerate(goals)]
    details.insert(1, {"scoringPlay": False, "yellowCard": True, "team": {"id": "1"}})
    return {"date": f"{date}T19:00Z", "competitions": [{
        "status": {"type": {"completed": completed}}, "details": details,
        "competitors": [{"homeAway": "home", "score": str(score[0]), "team": {"id": "1", "displayName": home[0],
                                                                               "shortDisplayName": home[1]}},
                        {"homeAway": "away", "score": str(score[1]), "team": {"id": "2", "displayName": away[0],
                                                                               "shortDisplayName": away[1]}}]}]}


def test_parse_goals_keeps_the_order_and_checks_it_against_the_score():
    ev = _event("2025-08-16", ("Manchester United", "Man United"), ("Fulham", "Fulham"), (2, 1), "HAH")
    r = futbol.parse_goals(ev)
    assert (r["fecha"], r["gl"], r["gv"], r["goles"], r["local_corto"]) == ("2025-08-16", 2, 1, "HAH", "Man United")
    # gol en propia apuntado al equipo del que lo marca: se le da la vuelta si así cuadra
    assert futbol.parse_goals(_event("2025-08-16", ("A", "A"), ("B", "B"), (2, 0), "HA", own={1}))["goles"] == "HH"
    assert futbol.parse_goals(_event("2025-08-16", ("A", "A"), ("B", "B"), (3, 0), "HH"))["goles"] is None
    assert futbol.parse_goals(_event("2025-08-16", ("A", "A"), ("B", "B"), (0, 0), "", completed=False)) is None


def test_espn_goals_cache_old_months_and_retry_with_a_date_range(tmp_path):
    calls = []

    class Resp:
        def __init__(self, events):
            self.events = events

        def raise_for_status(self):
            pass

        def json(self):
            return {"events": self.events}

    def get(url, params, **kw):
        calls.append((url.split("/")[-2], params["dates"]))
        if params["dates"] == "202508":
            return Resp([])  # sin partidos con AAAAMM: se prueba con el rango de fechas
        return Resp([_event("2025-08-16", ("Arsenal", "Arsenal"), ("Leeds", "Leeds"), (1, 0), "H")])

    df = pd.DataFrame({"liga": ["E0", "E0"], "fecha": pd.to_datetime(["2025-08-16", "2025-09-20"])})
    out = futbol.espn_goals(tmp_path, df, log=lambda *_: None, get=get, today=date(2025, 9, 25))
    assert sorted(calls) == [("eng.1", "202508"), ("eng.1", "20250801-20250831"), ("eng.1", "202509")]
    assert len(out) == 2 and set(out["liga"]) == {"E0"}
    calls.clear()
    futbol.espn_goals(tmp_path, df, log=lambda *_: None, get=get, today=date(2025, 12, 1))
    assert calls == []  # agosto y septiembre ya no son recientes: salen de la caché


def test_name_score_matches_short_and_long_names():
    assert futbol.name_score("Man United", "Manchester United", "Man United") > 0.9
    assert futbol.name_score("Man United", "Newcastle United", "Newcastle") < 0.7
    assert futbol.name_score("Nott'm Forest", "Nottingham Forest", "Nottm Forest") >= 0.9
    assert futbol.name_score("Ath Bilbao", "Athletic Club", "Athletic Club") >= 0.8
    assert futbol.name_score("Wolves", "Wolverhampton Wanderers", "Wolves") == 1.0


def test_attach_goals_by_league_date_score_and_names():
    df = pd.DataFrame({"liga": ["E0", "E0", "E0", "SP1"], "fecha": pd.to_datetime(["2025-08-16"] * 3 + ["2025-08-17"]),
                       "HomeTeam": ["Man United", "Newcastle", "Leeds", "Ath Madrid"],
                       "AwayTeam": ["Fulham", "Aston Villa", "Everton", "Getafe"],
                       "FTHG": [1, 1, 0, 2], "FTAG": [0, 0, 0, 0]})
    espn = pd.DataFrame([
        {"liga": "E0", "fecha": "2025-08-16", "gl": 1, "gv": 0, "local": "Manchester United", "local_corto": "Man United",
         "visitante": "Fulham", "visitante_corto": "Fulham", "goles": "H"},
        {"liga": "E0", "fecha": "2025-08-16", "gl": 1, "gv": 0, "local": "Newcastle United", "local_corto": "Newcastle",
         "visitante": "Aston Villa", "visitante_corto": "Aston Villa", "goles": "H"},
        {"liga": "SP1", "fecha": "2025-08-18", "gl": 2, "gv": 0, "local": "Atlético Madrid", "local_corto": "Atlético",
         "visitante": "Getafe", "visitante_corto": "Getafe", "goles": "HH"},  # un día después (hora UTC)
    ])
    out = futbol.attach_goals(df, espn)
    assert out[[0, 1, 3]].tolist() == ["H", "H", "HH"] and pd.isna(out[2])


def _offer_cand(n=400, seasons=("2324", "2425")):
    rows = []
    for k in range(n):
        p = 0.15 + 0.7 * (k % 10) / 10
        for season in seasons:
            rows.append({"partido": f"{season}-{k}", "temporada": season, "resultado": "H" if k % 2 else "A",
                         "con_goles": True, "p_mejor": p, "alcanza": k % 5 == 0, "gana": k % 10 == 5})
    return pd.DataFrame(rows)


def test_extra_table_counts_teams_two_goals_up_that_did_not_win():
    t = futbol.extra_table(_offer_cand())
    assert t["n"].sum() == 800
    # se ponen 2 arriba los k múltiplos de 5 (20 %); de ellos gana el k = 5 (mod 10): la mitad no gana → 10 %
    assert (t["alcanza"] * t["n"]).sum() / 800 == pytest.approx(0.2)
    assert (t["extra"] * t["n"]).sum() / 800 == pytest.approx(0.1)
    low = t.iloc[0]  # tramo del 10 al 20 %: todos se ponen 2 arriba y ninguno gana
    assert (low["alcanza"], low["extra"], low["no_gana"]) == (1.0, 1.0, 1.0)


def test_offer_fn_uses_other_seasons_and_gives_nothing_to_the_draw():
    cand = _offer_cand()
    a = cand[cand["temporada"] == "2324"].copy()
    b = cand[cand["temporada"] == "2425"].copy()
    b.loc[:, "alcanza"] = False  # en 24/25 nadie se pone 2 arriba
    extra = futbol.offer_fn(pd.concat([a, b]), min_n=1)
    rows = pd.DataFrame({"temporada": ["2324", "2425", "2425"], "resultado": ["H", "H", "D"]})
    x = extra(rows, pd.Series([0.2, 0.2, 0.3]))
    assert x.iloc[0] == 0.0  # 23/24 se mide con 24/25, donde no hubo casos
    assert x.iloc[1] > 0 and x.iloc[2] == 0.0
    assert math.isnan(extra(rows.iloc[:1], pd.Series([None]))[0])


def test_the_offer_adds_to_ev_clv_and_pays_two_goals_up():
    sig = pd.DataFrame({"partido": [1, 2], "temporada": ["2425"] * 2, "resultado": ["H", "A"], "cuota": [2.5, 3.0],
                        "gana": [False, False], "alcanza": [True, False], "pc_bolsa": [0.40, 0.30],
                        "pc_bet365": [0.38, 0.30], "beneficio": [-1.0, -1.0]})
    offer = lambda rows, p: pd.Series(0.02, index=rows.index)  # noqa: E731
    m = futbol.metrics(sig, offer=offer)
    assert m["acierto"] == 0.5
    assert m["beneficio"] == pytest.approx((1.5 - 1.0) / 2)
    assert m["clv_bolsa"] == pytest.approx(((0.42 * 2.5 - 1) + (0.32 * 3.0 - 1)) / 2)


def test_report_with_goals_has_the_offer_section(frame):
    frame = frame.assign(goles=["HH", "A", None])
    text = futbol.backtest_report(frame)
    assert "## Con el pago anticipado de bet365 (dos goles de ventaja)" in text
    assert "2 de 3 partidos (Premier League 67 %)" in text
    assert "### Cuánto vale la oferta" in text and "| bet365 sin margen (solo la oferta) |" in text
    assert "### ¿Cuánto es de la oferta y cuánto del precio? (ventaja de 3 % o más)" in text
    assert "### Comprobación: quitando el margen con el método de potencia" in text
    assert "## Qué dicen las otras casas" in text and "### ¿Qué casa acierta más?" in text


def test_accuracy_compares_the_sources_on_the_same_matches():
    # A da 50/25/25 (sin margen) y acierta con el 50 %; B da un tercio a todo. El tercer partido no tiene B: fuera.
    df = pd.DataFrame({"FTR": ["H", "A", "D"],
                       "AH": [2.0, 4.0, 3.0], "AD": [4.0, 4.0, 3.0], "AA": [4.0, 2.0, 3.0],
                       "BH": [3.0, 3.0, None], "BD": [3.0, 3.0, 3.0], "BA": [3.0, 3.0, 3.0]})
    a, b = futbol.accuracy(df, (("A", ("A",)), ("B", ("B",))))
    assert a["partidos"] == b["partidos"] == 2
    assert a["log_loss"] == pytest.approx(math.log(2)) and b["log_loss"] == pytest.approx(math.log(3))
    assert a["brier"] == pytest.approx(0.375) and b["brier"] == pytest.approx(2 / 3)
    assert b["dif"] == pytest.approx(math.log(3) - math.log(2)) and a["margen"] == pytest.approx(0)
    assert futbol.accuracy(df.assign(FTR="?"), (("A", ("A",)),)) == []


def test_other_bookmakers_groups():
    agree = futbol._agree(pd.Series([0.05, 0.01, -0.01, -0.05, float("nan")]))
    assert agree.tolist()[:4] == ["también ve 3 % o más", "ve 0–3 %", "ve −3–0 %", "no la ve (< −3 %)"]
    assert pd.isna(agree.iloc[4])
    best = futbol._best_price(pd.DataFrame({"cuota": [2.0] * 4, "cuota_max": [2.0, 2.04, 2.10, float("nan")]}))
    assert best.tolist()[:3] == ["bet365 paga lo que más paga el mercado", "otra casa paga hasta un 3 % más",
                                 "otra casa paga un 3 % más o más"]
    assert pd.isna(best.iloc[3])


def test_candidates_keep_the_market_maximum_and_average(tmp_path):
    path = tmp_path / "2526_E0.csv"
    path.write_text("Div,Date,HomeTeam,AwayTeam,FTR,B365H,B365D,B365A,MaxH,MaxD,MaxA,AvgH,AvgD,AvgA\n"
                    "E0,16/08/2025,Arsenal,Leeds,H,2.3,3.4,3.1,2.4,3.6,3.3,2.2,3.4,3.1\n")
    cand = futbol.candidates(futbol.load([path]))
    home = cand[cand["resultado"] == "H"].iloc[0]
    assert home["cuota_max"] == 2.4 and home["cuota_media"] == 2.2


def test_candidates_have_the_betfair_margin_of_the_match(frame):
    cand = futbol.candidates(frame)
    first = cand[cand["partido"] == 0]
    assert first["margen_betfair"].tolist() == pytest.approx([1 / 2.08 + 1 / 3.60 + 1 / 3.90 - 1] * 3)


def test_team_context_uses_only_earlier_league_matches():
    days = pd.to_datetime(["2025-08-10", "2025-08-10", "2025-08-17", "2025-08-17", "2025-08-24", "2025-08-24",
                           "2025-08-31", "2025-08-31"])
    df = pd.DataFrame({"liga": "E0", "temporada": "2526", "fecha": days,
                       "HomeTeam": ["A", "C", "B", "D", "A", "B", "C", "A"],
                       "AwayTeam": ["B", "D", "A", "C", "D", "C", "A", "B"],
                       "FTHG": [2, 0, 1, 1, 3, 0, 1, 0], "FTAG": [0, 0, 1, 2, 0, 1, 1, 0]})
    ctx = futbol.team_context(df)
    assert ctx.loc[0, ["jornada_H", "jornada_A"]].tolist() == [1, 1] and pd.isna(ctx.loc[0, "forma_H"])
    assert ctx.loc[2, "descanso_H"] == 7 and ctx.loc[4, "jornada_H"] == 3
    # A llega a la 4.ª jornada con 3 + 1 + 3 puntos: forma 7/3 y líder (empata con C a 7, con más diferencia de
    # goles: puesto 0); B, con 0 + 1 + 0, es tercero de cuatro por diferencia de goles con D (puesto 2/3)
    assert ctx.loc[6, "forma_A"] == pytest.approx(7 / 3) and ctx.loc[6, "puesto_A"] == 0
    assert ctx.loc[7, "forma_A"] == pytest.approx(1 / 3) and ctx.loc[7, "puesto_A"] == pytest.approx(2 / 3)
    cand = futbol.with_context(pd.DataFrame({"partido": [6, 6, 6], "resultado": ["H", "D", "A"]}), ctx)
    assert cand.loc[2, "forma_sel"] == pytest.approx(7 / 3) and cand.loc[0, "forma_rival"] == pytest.approx(7 / 3)
    assert pd.isna(cand.loc[1, "forma_sel"])
