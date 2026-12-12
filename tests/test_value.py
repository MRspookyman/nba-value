"""Pruebas offline: datos NBA sintéticos + respuestas de OddsPapi con el esquema documentado."""

from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd
import pytest

from nbavalue.context import TeamContext
from nbavalue.injuries import build_injuries
from nbavalue.matchup import MatchupStats
from nbavalue.nba_data import match_team
from nbavalue.player_model import PlayerModel, normalize_name
from nbavalue.probability import CountDist, devig, kelly, over_integer_normal
from nbavalue.team_model import TeamModel
from nbavalue.value import RunStats, ValueSettings, build_contexts, check_spread_sign, evaluate, game_cards

TEAMS = {1: ("BOS", "Celtics", 8.0), 2: ("LAL", "Lakers", 0.0), 3: ("DEN", "Nuggets", 4.0), 4: ("POR", "Trail Blazers", -6.0)}
ASOF = pd.Timestamp("2026-12-09")


def _synthetic_logs():
    rng = np.random.default_rng(7)
    team_rows, player_rows, gid = [], [], 0
    day = pd.Timestamp("2026-10-20")
    for rnd in range(30):
        for h, a in ((1, 2), (3, 4), (2, 3), (4, 1), (1, 3), (2, 4)):
            if rnd % 2:
                h, a = a, h
            gid += 1
            date = day + pd.Timedelta(days=rnd)
            m = TEAMS[h][2] - TEAMS[a][2] + 2.5
            tot = rng.normal(225, 18)
            hp = int(round((tot + m + rng.normal(0, 11)) / 2))
            ap = int(round((tot - m + rng.normal(0, 11)) / 2))
            for t, o, pts, opp_pts, home in ((h, a, hp, ap, True), (a, h, ap, hp, False)):
                sep = " vs. " if home else " @ "
                # POR concede más rebotes que nadie: sirve para probar el ajuste por defensa rival
                team_rows.append({"TEAM_ID": t, "GAME_ID": f"g{gid}", "GAME_DATE": date,
                                  "MATCHUP": f"{TEAMS[t][0]}{sep}{TEAMS[o][0]}", "PTS": pts,
                                  "WL": "W" if pts > opp_pts else "L", "REB": 52 if o == 4 else 44, "AST": 25,
                                  "FG3M": 12, "STL": 7, "BLK": 5, "FGA": 88, "FTA": 22, "OREB": 10, "TOV": 13})
            box = {"FGM": 10, "FGA": 20, "FTM": 4, "FTA": 5, "OREB": 3, "DREB": 9, "PF": 2}
            if 1 in (h, a):
                player_rows.append({"PLAYER_ID": 99, "PLAYER_NAME": "Nikola Jokić", "TEAM_ID": 1, "GAME_ID": f"g{gid}",
                                    "GAME_DATE": date, "MIN": 34, "PTS": int(rng.poisson(26)),
                                    "REB": int(rng.poisson(12)), "AST": int(rng.poisson(9)),
                                    "FG3M": int(rng.poisson(1.5)), "STL": 1, "BLK": 1, "TOV": 3, **box})
                if rnd < 15:  # suplente que dejó de jugar hace semanas: su baja ya está en las medias
                    player_rows.append({"PLAYER_ID": 98, "PLAYER_NAME": "Old Bench", "TEAM_ID": 1,
                                        "GAME_ID": f"g{gid}", "GAME_DATE": date, "MIN": 30, "PTS": 20, "REB": 6,
                                        "AST": 4, "FG3M": 2, "STL": 1, "BLK": 1, "TOV": 2, **box})
    return pd.DataFrame(team_rows), pd.DataFrame(player_rows)


def _schedule():
    return pd.DataFrame([{
        "game_id": "x1", "start_utc": pd.Timestamp("2026-12-10T00:30:00Z"), "date_et": pd.Timestamp("2026-12-09"),
        "home_id": 1, "away_id": 2, "home_tri": "BOS", "away_tri": "LAL", "home_nick": "Celtics", "away_nick": "Lakers",
    }])


def _teams():
    return pd.DataFrame([{"team_id": k, "tri": v[0], "nick": v[1]} for k, v in TEAMS.items()])


def _market(mid, name, mtype, period, handicap, outcomes, prop=False):
    return {"marketId": mid, "marketName": name, "marketType": mtype, "period": period, "handicap": handicap,
            "playerProp": prop, "sportId": 11, "outcomes": [{"outcomeId": o, "outcomeName": n} for o, n in outcomes]}


MARKETS = {str(m["marketId"]): m for m in [
    _market(111, "Winner (incl. overtime)", "moneyline", "result", 0, [(111, "1"), (112, "2")]),
    _market(500, "Handicap (incl. overtime)", "spreads", "result", -5.5, [(500, "1"), (501, "2")]),
    _market(600, "Over Under (incl. overtime)", "totals", "result", 225, [(600, "Over"), (601, "Under")]),
    _market(700, "Over Under First Quarter", "totals", "p1", 56.5, [(700, "Over"), (701, "Under")]),
    _market(800, "Team1 Total (incl. overtime)", "teamtotals-team1", "result", 116.5, [(800, "Over"), (801, "Under")]),
    _market(900, "Player Points", "playertotals-points", "result", 25.5, [(900, "Over"), (901, "Under")], prop=True),
    _market(910, "Player Points Milestones", "players-points", "result", 0, [(910, "20+"), (911, "30+")], prop=True),
    _market(920, "First Point", "players-firstpoint", "result", 0, [(920, "Yes"), (921, "No")], prop=True),
    _market(930, "Player Points", "playertotals-points", "result", 29.5, [(930, "Over"), (931, "Under")], prop=True),
    _market(940, "Player Points", "playertotals-points", "result", 34.5, [(940, "Over"), (941, "Under")], prop=True),
]}


def _odds(slug, prices, main_spread=True):
    """prices: {marketId: {outcomeId: price}}; las claves de jugador '7' simulan props."""
    markets = {}
    for mid, outs in prices.items():
        prop = MARKETS[mid]["playerProp"]
        markets[mid] = {"marketActive": True, "outcomes": {
            oid: {"players": {("7" if prop else "0"): {
                "active": True, "price": p, "playerName": "Jokic, Nikola" if prop else None,
                "mainLine": main_spread}}} for oid, p in outs.items()}}
    return [{"fixtureId": "id1", "participant1Id": 10, "participant2Id": 20, "statusId": 0,
             "startTime": "2026-12-10T00:30:00.000Z",
             "bookmakerOdds": {slug: {"bookmakerIsActive": True, "suspended": False, "fixturePath": "https://x",
                                      "markets": markets}}}]


BET_PRICES = {"111": {"111": 1.45, "112": 3.10}, "500": {"500": 2.05, "501": 1.80}, "600": {"600": 1.91, "601": 1.91},
              "700": {"700": 1.87, "701": 1.95}, "800": {"800": 1.90, "801": 1.90},
              "900": {"900": 1.85, "901": 1.95}, "910": {"910": 1.30, "911": 2.60}, "920": {"920": 9.0, "921": 1.05},
              "940": {"940": 6.0}}
REF_PRICES = {"111": {"111": 1.40, "112": 3.20}, "500": {"500": 1.95, "501": 1.95}, "600": {"600": 1.95, "601": 1.95},
              "910": {"910": 1.25, "911": 2.40}, "920": {"920": 8.0, "921": 1.08}, "930": {"930": 3.0, "931": 1.40}}
PARTICIPANTS = {"10": "Boston Celtics", "20": "Los Angeles Lakers"}


@pytest.fixture(scope="module")
def data():
    tlogs, plogs = _synthetic_logs()
    return tlogs, plogs, TeamModel(tlogs, ASOF), PlayerModel(plogs, ASOF), MatchupStats(tlogs, ASOF)


def _evaluate(data, injuries=None):
    tlogs, plogs, tm, pm, mu = data
    stats = RunStats()
    ctxs = build_contexts(_odds("bet365", BET_PRICES), PARTICIPANTS, _schedule(), _teams(), tm,
                          pd.Timestamp("2026-12-09T12:00:00Z"), 36, stats, injuries)
    settings = ValueSettings(model_weight=0.35, kelly_fraction=0.25, bankroll=100)
    # Primera referencia: una bolsa sin liquidez (1.01 en ambos lados) que debe ignorarse a favor de la segunda.
    junk = _odds("bfx", {"111": {"111": 1.01, "112": 1.01}, "600": {"600": 1.01, "601": 1.01}})
    df = evaluate(_odds("bet365", BET_PRICES), "bet365", [("bfx", junk), ("pinnacle", _odds("pinnacle", REF_PRICES))],
                  MARKETS, ctxs, pm, mu, settings, stats)
    return ctxs, df, stats


@pytest.fixture(scope="module")
def run(data):
    ctxs, df, stats = _evaluate(data)
    return data[2], ctxs, df, stats


def _row(df, market, sel_contains):
    r = df[(df["mercado"] == market) & df["seleccion"].str.contains(sel_contains, regex=False)]
    assert len(r) == 1, (market, sel_contains, df[["mercado", "seleccion"]])
    return r.iloc[0]


def test_model_recovers_team_strength(run):
    tm, ctxs, _, _ = run
    pred = ctxs["id1"].pred
    # BOS (+8) en casa contra LAL (0) con ventaja local 2.5: margen esperado ≈ 10.5
    assert 6 < pred.home_pts - pred.away_pts < 15
    assert ctxs["id1"].home_slot == 1


def test_moneyline_blends_model_and_devigged_reference(run):
    _, _, df, _ = run
    r = _row(df, "Winner (incl. overtime)", "Boston")
    fair = devig([1.40, 3.20])[0]
    assert r["p_ref"] == pytest.approx(fair)
    assert r["p"] == pytest.approx(0.35 * r["p_modelo"] + 0.65 * fair)
    assert r["EV"] == pytest.approx(r["p"] * 1.45 - 1)


def test_spread_sides_are_complementary(run):
    _, _, df, _ = run
    fav = _row(df, "Handicap (incl. overtime)", "Boston Celtics -5.5")
    dog = _row(df, "Handicap (incl. overtime)", "Los Angeles Lakers +5.5")
    assert fav["p_modelo"] + dog["p_modelo"] == pytest.approx(1.0)


def test_integer_total_has_push(run):
    _, _, df, _ = run
    over = _row(df, "Over Under (incl. overtime)", "Over 225")
    under = _row(df, "Over Under (incl. overtime)", "Under 225")
    assert over["p_push"] > 0.01
    assert over["p_modelo"] + under["p_modelo"] + over["p_push"] == pytest.approx(1.0)
    assert over["EV"] == pytest.approx(over["p"] * 1.91 + over["p_push"] - 1)


def test_quarter_total_uses_quarter_scale(run):
    _, ctxs, df, _ = run
    r = _row(df, "Over Under First Quarter", "Over 56.5")
    assert r["fuente"] == "modelo+casa"  # sin referencia: se modera con bet365 sin margen
    pred = ctxs["id1"].pred
    assert abs((pred.home_pts + pred.away_pts) / 4 - 56.5) < 5 and 0.2 < r["p_modelo"] < 0.8


def test_player_props_match_accented_name_and_skip_ladder_devig(run):
    _, _, df, _ = run
    over = _row(df, "Player Points", "Over 25.5")
    assert over["fuente"] == "modelo+casa" and 0.3 < over["p_modelo"] < 0.75  # media ~26
    assert over["p_ref"] == pytest.approx(devig([1.85, 1.95])[0])
    top = _row(df, "Player Points Milestones", "30+")
    # "30+" equivale al Over 29.5 de la referencia, que sí se puede quitar de margen
    assert top["fuente"] == "modelo+ref" and top["p_ref"] == pytest.approx(devig([3.0, 1.40])[0])
    # "20+" no tiene over 19.5 en ninguna casa: se deriva de la línea principal de la referencia (29.5)
    ladder = _row(df, "Player Points Milestones", "20+")
    assert ladder["fuente"] == "modelo+ref" and ladder["p_ref"] > top["p_ref"] + 0.3
    assert ladder["p_modelo"] > top["p_modelo"]


def test_single_sided_alt_line_uses_market_implied_mean(run):
    _, _, df, _ = run
    alt = _row(df, "Player Points", "Over 34.5")  # bet365 solo cotiza el Over: no se le puede quitar el margen
    top = _row(df, "Player Points Milestones", "30+")
    assert alt["fuente"] == "modelo+ref" and 0.02 < alt["p_ref"] < top["p_ref"]


def test_unsupported_market_falls_back_to_reference(run):
    _, _, df, _ = run
    r = _row(df, "First Point", "Yes")
    assert r["fuente"] == "ref" and r["p"] == pytest.approx(devig([8.0, 1.08])[0])


def test_spread_sign_detection():
    fixtures = []
    for i in range(4):
        f = _odds("pin", {"111": {"111": 1.40, "112": 3.20}, "500": {"500": 1.95, "501": 1.95}})[0]
        f["fixtureId"] = f"id{i}"
        fixtures.append(f)
    assert check_spread_sign(fixtures, "pin", MARKETS)[0] == 1  # favorito "1" con -5.5: convención normal
    inverted = dict(MARKETS)
    inverted["500"] = {**MARKETS["500"], "handicap": 5.5}
    assert check_spread_sign(fixtures, "pin", inverted)[0] == -1


def test_kelly_with_push_maximizes_log_growth():
    p_win, push, price = 0.5, 0.1, 2.2
    f = kelly(p_win, push, price)
    grid = np.linspace(0, 0.99, 9901)
    growth = p_win * np.log1p(grid * (price - 1)) + (1 - p_win - push) * np.log1p(-grid)
    assert f == pytest.approx(grid[np.argmax(growth)], abs=2e-4)


def test_count_dist_and_integer_line_edges():
    d = CountDist(mean=4.0, var=9.0)
    assert sum(d.pmf(k) for k in range(200)) == pytest.approx(1.0)
    over, push = d.over(4)
    assert over == pytest.approx(d.p_at_least(5)) and push == pytest.approx(d.pmf(4))
    o, p = over_integer_normal(220, 18, 220.5)
    assert p == 0 and o == pytest.approx(1 - 0.5 - (0.5 * math.erf(0.5 / 18 / math.sqrt(2))), abs=1e-9)


def test_match_team_requires_whole_nickname():
    teams = pd.DataFrame([{"team_id": 1, "tri": "CHA", "nick": "Hornets"}, {"team_id": 2, "tri": "BKN", "nick": "Nets"},
                          {"team_id": 3, "tri": "POR", "nick": "Trail Blazers"}])
    assert match_team("Charlotte Hornets", teams) == 1
    assert match_team("Brooklyn Nets", teams) == 2
    assert match_team("Portland Trail Blazers", teams) == 3


def test_normalize_name_variants():
    assert normalize_name("Jokic, Nikola") == normalize_name("Nikola Jokić") == "nikola jokic"
    assert normalize_name("Jaren Jackson Jr.") == "jaren jackson"


def _espn(team, *players):
    return [{"displayName": team, "injuries": [
        {"status": status, "shortComment": "", "athlete": {"displayName": name}} for name, status in players]}]


def test_out_star_lowers_team_and_drops_his_props(data, run):
    tlogs, plogs, tm, pm, mu = data
    injuries = build_injuries(_espn("Boston Celtics", ("Nikola Jokic", "Out"), ("Old Bench", "Out")),
                              _teams(), plogs, pm, ASOF)
    by_name = {i.player: i for i in injuries[1]}
    assert by_name["Nikola Jokic"].impact > 2 and by_name["Nikola Jokic"].active_recently
    assert by_name["Old Bench"].impact == 0 and not by_name["Old Bench"].active_recently  # ya fuera de las medias
    ctxs, df, stats = _evaluate(data, injuries)
    healthy, hurt = run[1]["id1"].pred, ctxs["id1"].pred
    assert hurt.home_pts - hurt.away_pts == pytest.approx(
        healthy.home_pts - healthy.away_pts - by_name["Nikola Jokic"].impact)
    assert not df["seleccion"].str.contains("Jokic").any()
    assert stats.counts["descartado: jugador de baja"] > 0


def test_doubtful_player_props_are_flagged(data):
    _, plogs, _, pm, _ = data
    injuries = build_injuries(_espn("Boston Celtics", ("Nikola Jokic", "Day-To-Day")), _teams(), plogs, pm, ASOF)
    _, df, _ = _evaluate(data, injuries)
    prop = _row(df, "Player Points", "Over 25.5")
    assert "Day-To-Day" in prop["aviso"]
    assert "Duda: Nikola Jokic" in _row(df, "Winner (incl. overtime)", "Boston")["aviso"]


def test_injury_matches_player_and_team_by_espn_id(data):
    _, plogs, _, pm, _ = data
    raw = [{"id": "1", "displayName": "Somewhere Else", "injuries": [{"status": "Out", "athlete": {
        "displayName": "N. Jokic Jr", "links": [{"href": "https://www.espn.com/nba/player/_/id/99/nikola-jokic"}]}}]}]
    inj = build_injuries(raw, _teams(), plogs, pm, ASOF)[1][0]
    assert inj.player_id == 99 and inj.impact > 2


def test_opponent_defense_scales_player_projection(data):
    _, _, _, pm, mu = data
    reb = ["REB"]
    assert mu.allowed_factor(4, reb) > 1.05 > mu.allowed_factor(2, reb)  # POR concede muchos rebotes
    assert mu.allowed_rank(4, reb) == 4
    weak, normal = pm.dist(99, "rebounds", mu.allowed_factor(4, reb)), pm.dist(99, "rebounds", mu.allowed_factor(2, reb))
    assert weak.over(11.5)[0] > normal.over(11.5)[0]


def _evaluate_refs(data, refs, early_payout=False):
    tlogs, plogs, tm, pm, mu = data
    stats = RunStats()
    ctxs = build_contexts(_odds("bet365", BET_PRICES), PARTICIPANTS, _schedule(), _teams(), tm,
                          pd.Timestamp("2026-12-09T12:00:00Z"), 36, stats)
    settings = ValueSettings(model_weight=0.35, kelly_fraction=0.25, bankroll=100, early_payout=early_payout)
    return evaluate(_odds("bet365", BET_PRICES), "bet365", refs, MARKETS, ctxs, pm, mu, settings, stats), stats


def test_early_payout_only_adds_value_to_the_winner_market(data):
    refs = [("betfair-ex", _odds("betfair-ex", REF_PRICES))]
    plain, _ = _evaluate_refs(data, refs)
    offer, _ = _evaluate_refs(data, refs, early_payout=True)
    w0, w1 = _row(plain, "Winner (incl. overtime)", "Lakers"), _row(offer, "Winner (incl. overtime)", "Lakers")
    # 3.10 está en el tramo 2.5-3.5: 1.65 % de ir +20 y perder
    assert w1["p_extra"] == pytest.approx(0.0165) and w1["p"] == pytest.approx(w0["p"])
    assert w1["EV"] == pytest.approx(w0["EV"] + 0.0165 * 3.10)
    assert json.loads(w1["liquidacion"]).get("early20") and not json.loads(w0["liquidacion"]).get("early20")
    total = _row(offer, "Over Under (incl. overtime)", "Over")
    assert total["p_extra"] == 0 and "early20" not in json.loads(total["liquidacion"])
    assert w1["p_casa"] == pytest.approx(devig([1.45, 3.10])[1])


def test_thin_reference_far_from_book_is_ignored(data):
    # bet365 1.91/1.91 -> 50 %; Kalshi 1.80/2.25 -> 55.6 %: se aleja más de 3 puntos y no se usa.
    kalshi = _odds("kalshi", {"600": {"600": 1.80, "601": 2.25}})
    df, stats = _evaluate_refs(data, [("kalshi", kalshi)])
    over = _row(df, "Over Under (incl. overtime)", "Over")
    assert over["fuente"] == "modelo+casa" and over["p_ref"] == pytest.approx(0.5)
    assert any("kalshi se aleja" in k for k in stats.counts)


def test_thin_reference_close_to_book_is_confirmed_and_sharp_is_preferred(data):
    kalshi = _odds("kalshi", {"600": {"600": 1.93, "601": 1.97}})
    df, _ = _evaluate_refs(data, [("kalshi", kalshi)])
    over = _row(df, "Over Under (incl. overtime)", "Over")
    assert over["fuente"] == "modelo+ref" and over["casa_ref"] == "kalshi" and over["ref_fiable"] == "confirmada"
    df, _ = _evaluate_refs(data, [("betfair-ex", _odds("betfair-ex", REF_PRICES)), ("kalshi", kalshi)])
    over = _row(df, "Over Under (incl. overtime)", "Over")
    assert over["casa_ref"] == "betfair-ex" and over["ref_fiable"] == "sharp"


def test_overtime_is_not_counted_twice(run):
    from nbavalue.markets import MarketSpec
    from nbavalue.value import _slot_dist
    _, ctxs, _, _ = run
    ctx = next(iter(ctxs.values()))
    full, _, _ = _slot_dist(ctx, MarketSpec("total", "game", True, 225))
    reg, _, _ = _slot_dist(ctx, MarketSpec("total", "game", False, 225))
    assert sum(full.values()) == pytest.approx(ctx.pred.home_pts + ctx.pred.away_pts)
    assert sum(reg.values()) < sum(full.values())


def test_filler_tail_quote_cannot_anchor_player_mean():
    # Caso real (Polymarket, rebotes de Jalen Suggs): 9.5 a 14.7 con relleno 1.01 en el Under suma 1.058 y pasaba
    # por mercado líquido; anclar la media en esa cola daba P(5+) = 67 % frente al ~43 % de bet365.
    from nbavalue.value import REF_MAX_OVERROUND, market_anchor

    def cat(line):
        return {"playerProp": True, "marketType": "playertotals-rebounds", "period": "result", "handicap": line,
                "marketName": "Over Under Player Rebounds (incl. overtime)",
                "outcomes": [{"outcomeId": 1, "outcomeName": "Over"}, {"outcomeId": 2, "outcomeName": "Under"}]}

    def quote(over, under):
        return {"outcomes": {"1": {"players": {"7": {"price": over, "active": True}}},
                             "2": {"players": {"7": {"price": under, "active": True}}}}}

    catalog = {"95": cat(9.5), "75": cat(7.5), "45": cat(4.5)}
    tail_only = {"95": quote(14.706, 1.01), "75": quote(5.2, 1.22)}  # 7.5: margen 1.01 pero P(over) 19 %
    assert market_anchor(tail_only, catalog, "7", "rebounds", REF_MAX_OVERROUND) is None
    with_main = {**tail_only, "45": quote(1.95, 2.00)}
    line, p = market_anchor(with_main, catalog, "7", "rebounds", REF_MAX_OVERROUND)
    assert line == 4.5 and p == pytest.approx(devig([1.95, 2.00])[0])


def test_rows_carry_both_sides_of_the_reference_and_book_prices(run):
    _, _, df, _ = run
    r = _row(df, "Winner (incl. overtime)", "Celtics")
    # Lo que la página enseña en «El cálculo»: las dos cuotas de la referencia reproducen su probabilidad sin margen
    s = 1 / r["cuota_ref"] + 1 / r["cuota_ref_otra"]
    assert r["casa_ref"] == "pinnacle" and (1 / r["cuota_ref"]) / s == pytest.approx(r["p_ref"], abs=1e-9)
    assert r["cuota_otra"] > 1


def test_game_cards_add_team_context(data, run):
    tlogs, plogs, tm, _, mu = data
    _, ctxs, _, _ = run
    tri = {k: v[0] for k, v in TEAMS.items()}
    cards = game_cards(ctxs, _teams(), tm, mu, TeamContext(tlogs, plogs, None, tri, ASOF))
    away, home = cards[0]["equipos"]
    for t in (away, home):
        c = t["contexto"]
        assert set(c) >= {"en_casa", "fuera", "rol_split", "descanso", "ultimos", "h2h", "fichajes", "salidas"}
        assert len(c["ultimos"]) == 5 and c["descanso"]["dias"] is not None
    assert home["contexto"]["rol_split"] == home["contexto"]["en_casa"]
    assert away["contexto"]["rol_split"] == away["contexto"]["fuera"]
    assert "contexto" not in game_cards(ctxs, _teams(), tm, mu)[0]["equipos"][0]


def test_report_pipeline_from_evaluate_to_page(data, run, tmp_path):
    """Lo que hace `report` después de evaluar: nota y veredicto, plan, en_plan y página (sin red)."""
    import re

    from nbavalue.html_report import write_html
    from nbavalue.selection import Rules, daily_plan, grade_frame, plan_candidates

    tlogs, plogs, tm, _, mu = data
    _, ctxs, df, _ = run
    rules = Rules(min_ev=0.03, max_odds=5.0, kelly_fraction=0.5, min_stake=0.10, max_picks=5, max_exposure=1.0)
    df = grade_frame(df.sort_values("EV", ascending=False), rules)
    plan = daily_plan(df, rules, {"actual": 10.0, "en_juego": 0.0}, ("A", "B"))
    df["en_plan"] = df.index.isin(plan_candidates(df, rules, ("A", "B")))
    df["stake_plan"] = plan["stake"].reindex(df.index)
    df["redondeada"] = plan["redondeada"].reindex(df.index)
    tri = {k: v[0] for k, v in TEAMS.items()}
    cards = game_cards(ctxs, _teams(), tm, mu, TeamContext(tlogs, plogs, None, tri, ASOF))
    state = {"banca_nominal": 10.0, "kelly": 0.5, "min_stake": 0.1, "max_exposure": 1.0, "min_ev": 0.03,
             "max_odds": 5.0, "min_odds": 1.3, "max_gap": 0.12}
    html = write_html(df, tmp_path / "index.html", "09/12/2026 18:17 | bet365", "bet365.es", cards, state).read_text(
        encoding="utf-8")
    rows = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S)[1])
    assert rows and all(r["veredicto"] in ("ganadora", "sin_validar", "descartada", "poca_ventaja", "solo_modelo",
                                           "sin_valor") for r in rows)
    # Toda ganadora es del Ganador del partido; las del plan son ganadoras
    for r in rows:
        if r["veredicto"] == "ganadora":
            assert json.loads(r["liquidacion"])["kind"] == "moneyline"
        if r["en_plan"]:
            assert r["veredicto"] == "ganadora"
    winner = [r for r in rows if r["mercado"] == "Winner (incl. overtime)"]
    assert len(winner) == 2   # los dos lados del Ganador salen siempre


def test_exchange_depth_reads_the_best_back_and_lay_and_skips_filler_orders():
    from nbavalue.value import exchange_depth
    pl = {"price": 27.0, "limit": 12.99, "exchangeMeta": {
        "availableToBack": [{"price": 1.01, "size": 203.62}, {"price": 27.0, "size": 12.99}],
        "availableToLay": [{"price": 1000, "size": 5}, {"price": 30.0, "size": 4.5}, {"price": 32.0, "size": 50}]}}
    assert exchange_depth(pl) == {"bf_dinero": 12.99, "bf_venta": 30.0, "bf_dinero_venta": 4.5}
    assert exchange_depth({"price": 2.0}) == {} and exchange_depth(None) == {}
    assert exchange_depth({"exchangeMeta": {"availableToBack": [{"price": 2.1, "size": None}]}}) == {"bf_dinero": 0.0}
