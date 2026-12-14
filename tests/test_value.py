"""Pruebas offline: respuestas de OddsPapi con el esquema documentado y game logs sintéticos (para las lesiones)."""

from __future__ import annotations

import json
from datetime import date

import numpy as np
import pandas as pd
import pytest

from nbavalue.injuries import build_injuries, normalize_name
from nbavalue.nba_data import match_team
from nbavalue.probability import devig, kelly
from nbavalue.value import RunStats, ValueSettings, build_contexts, check_spread_sign, evaluate

TEAMS = {1: ("BOS", "Celtics"), 2: ("LAL", "Lakers"), 3: ("DEN", "Nuggets"), 4: ("POR", "Trail Blazers")}
ASOF = pd.Timestamp("2026-12-09")
NOW = pd.Timestamp("2026-12-09T12:00:00Z")


def _player_logs():
    """Game logs de dos jugadores de BOS: Jokić, que juega todos los partidos, y un suplente que dejó de jugar hace
    semanas (su baja ya no cuenta)."""
    rng = np.random.default_rng(7)
    box = {"FGM": 10, "FGA": 20, "FTM": 4, "FTA": 5, "OREB": 3, "DREB": 9, "PF": 2, "STL": 1, "BLK": 1, "FG3M": 1}
    rows = []
    for rnd in range(30):
        game = {"TEAM_ID": 1, "GAME_ID": f"g{rnd}", "GAME_DATE": pd.Timestamp("2026-10-20") + pd.Timedelta(days=rnd)}
        rows.append({"PLAYER_ID": 99, "PLAYER_NAME": "Nikola Jokić", **game, "MIN": 34, "PTS": int(rng.poisson(26)),
                     "REB": int(rng.poisson(12)), "AST": int(rng.poisson(9)), "TOV": 3, **box})
        if rnd < 15:
            rows.append({"PLAYER_ID": 98, "PLAYER_NAME": "Old Bench", **game, "MIN": 30, "PTS": 20, "REB": 6,
                         "AST": 4, "TOV": 2, **box})
    return pd.DataFrame(rows)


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
              "900": {"900": 1.85, "901": 1.95}, "910": {"910": 1.30, "911": 2.60}}
REF_PRICES = {"111": {"111": 1.40, "112": 3.20}, "500": {"500": 1.95, "501": 1.95}, "600": {"600": 1.95, "601": 1.95},
              "900": {"900": 1.90, "901": 1.90}}
PARTICIPANTS = {"10": "Boston Celtics", "20": "Los Angeles Lakers"}


def _evaluate(refs, injuries=None, early_payout_until=None):
    stats = RunStats()
    ctxs = build_contexts(_odds("bet365", BET_PRICES), PARTICIPANTS, _schedule(), _teams(), NOW, 36, stats, injuries)
    settings = ValueSettings(kelly_fraction=0.25, bankroll=100, early_payout_until=early_payout_until)
    df = evaluate(_odds("bet365", BET_PRICES), "bet365", refs, MARKETS, ctxs, settings, stats)
    return ctxs, df, stats


def _refs():
    # Primera referencia: una bolsa sin liquidez (1.01 en ambos lados) que debe ignorarse a favor de la segunda.
    junk = _odds("bfx", {"111": {"111": 1.01, "112": 1.01}, "600": {"600": 1.01, "601": 1.01}})
    return [("bfx", junk), ("pinnacle", _odds("pinnacle", REF_PRICES))]


@pytest.fixture(scope="module")
def run():
    return _evaluate(_refs())


def _row(df, market, sel_contains):
    r = df[(df["mercado"] == market) & df["seleccion"].str.contains(sel_contains, regex=False)]
    assert len(r) == 1, (market, sel_contains, df[["mercado", "seleccion"]])
    return r.iloc[0]


def test_contexts_pair_bookmaker_game_with_the_schedule(run):
    ctxs, _, _ = run
    ctx = ctxs["id1"]
    assert ctx.home_slot == 1 and ctx.label == "LAL @ BOS" and ctx.game_id == "x1"
    assert ctx.team == {1: 1, 2: 2}


def test_moneyline_uses_the_devigged_reference(run):
    _, df, _ = run
    r = _row(df, "Winner (incl. overtime)", "Boston")
    fair = devig([1.40, 3.20])[0]
    assert r["casa_ref"] == "pinnacle" and r["ref_fiable"] == "sharp"
    assert r["p_ref"] == pytest.approx(fair) and r["p"] == pytest.approx(fair)
    assert r["EV"] == pytest.approx(fair * 1.45 - 1) and r["cuota_justa"] == pytest.approx(1 / fair)
    assert r["stake"] == pytest.approx(round(100 * 0.25 * kelly(fair, 0.0, 1.45), 2))
    assert "p_modelo" not in df


def test_spread_sides_are_complementary(run):
    _, df, _ = run
    fav = _row(df, "Handicap (incl. overtime)", "Boston Celtics -5.5")
    dog = _row(df, "Handicap (incl. overtime)", "Los Angeles Lakers +5.5")
    assert fav["p"] + dog["p"] == pytest.approx(1.0)
    assert json.loads(fav["liquidacion"])["line"] == -5.5 and json.loads(dog["liquidacion"])["line"] == 5.5


def test_integer_total_uses_the_reference_without_push(run):
    _, df, _ = run
    over = _row(df, "Over Under (incl. overtime)", "Over 225")
    # Sin modelo no hay probabilidad de empate: la de la referencia es la de ganar si no hay empate
    assert over["p"] == pytest.approx(0.5) and over["p_push"] == 0
    assert over["EV"] == pytest.approx(0.5 * 1.91 - 1)


def test_markets_without_reference_are_not_valued(run):
    _, df, stats = run
    # El cuarto y el total de equipo no tienen precio en la referencia; las props de jugador no se valoran nunca
    # (Betfair no las cotiza), aunque una referencia tenga precio
    assert set(df["mercado"]) == {"Winner (incl. overtime)", "Handicap (incl. overtime)",
                                  "Over Under (incl. overtime)"}
    assert stats.counts["sin referencia"] == 4 and stats.counts["prop de jugador (sin referencia)"] == 2
    assert stats.counts["valorado"] == len(df) == 6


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


def test_injury_impact_counts_only_players_who_were_playing():
    injuries = build_injuries(_espn("Boston Celtics", ("Nikola Jokic", "Out"), ("Old Bench", "Out")),
                              _teams(), _player_logs(), ASOF)
    by_name = {i.player: i for i in injuries[1]}
    star, bench = by_name["Nikola Jokic"], by_name["Old Bench"]
    # El nombre sin tilde del parte encuentra al jugador en los game logs de su equipo
    assert star.player_id == 99 and star.impact > 2 and star.active_recently and star.is_out
    assert bench.player_id == 98 and bench.impact == 0 and not bench.active_recently  # ya fuera de las medias
    assert [i.player for i in injuries[1]] == ["Nikola Jokic", "Old Bench"]  # de más a menos impacto
    # En otro equipo no se busca: no hay ningún Jokić en los Lakers
    other = build_injuries(_espn("Los Angeles Lakers", ("Nikola Jokic", "Out")), _teams(), _player_logs(), ASOF)
    assert other[2][0].player_id is None and other[2][0].impact == 0


def test_injury_matches_player_and_team_by_espn_id():
    raw = [{"id": "1", "displayName": "Somewhere Else", "injuries": [{"status": "Out", "athlete": {
        "displayName": "N. Jokic Jr", "links": [{"href": "https://www.espn.com/nba/player/_/id/99/nikola-jokic"}]}}]}]
    inj = build_injuries(raw, _teams(), _player_logs(), ASOF)[1][0]
    assert inj.player_id == 99 and inj.impact > 2


def test_doubtful_star_is_flagged_and_an_out_one_is_not():
    doubt = build_injuries(_espn("Boston Celtics", ("Nikola Jokic", "Day-To-Day")), _teams(), _player_logs(), ASOF)
    _, df, _ = _evaluate(_refs(), doubt)
    assert set(df["aviso"]) == {"Duda: Nikola Jokic (Day-To-Day)"}  # en todas las cuotas del partido
    out = build_injuries(_espn("Boston Celtics", ("Nikola Jokic", "Out")), _teams(), _player_logs(), ASOF)
    _, df, _ = _evaluate(_refs(), out)
    assert set(df["aviso"]) == {""}  # una baja segura ya está en las cuotas


def test_early_payout_only_adds_value_to_the_winner_market():
    refs = [("betfair-ex", _odds("betfair-ex", REF_PRICES))]
    _, plain, _ = _evaluate(refs)
    _, offer, _ = _evaluate(refs, early_payout_until=date(2026, 12, 10))   # el partido empieza el 10 (en España)
    w0, w1 = _row(plain, "Winner (incl. overtime)", "Lakers"), _row(offer, "Winner (incl. overtime)", "Lakers")
    # 3.10 está en el tramo 2.5-3.5: 1.65 % de ir +20 y perder
    assert w1["p_extra"] == pytest.approx(0.0165) and w1["p"] == pytest.approx(w0["p"])
    assert w1["EV"] == pytest.approx(w0["EV"] + 0.0165 * 3.10)
    assert w1["cuota_justa"] == pytest.approx(1 / (w0["p"] + 0.0165))
    assert json.loads(w1["liquidacion"]).get("early20") and not json.loads(w0["liquidacion"]).get("early20")
    total = _row(offer, "Over Under (incl. overtime)", "Over")
    assert total["p_extra"] == 0 and "early20" not in json.loads(total["liquidacion"])
    assert w1["p_casa"] == pytest.approx(devig([1.45, 3.10])[1])


def test_early_payout_follows_the_game_date_not_the_run_date():
    # La ejecución es del 9 y la oferta acaba el 9, pero el partido empieza el 10 a la 1:30 en España: sin oferta
    _, ended, _ = _evaluate([("betfair-ex", _odds("betfair-ex", REF_PRICES))], early_payout_until=date(2026, 12, 9))
    assert (ended["p_extra"] == 0).all() and not any("early20" in s for s in ended["liquidacion"])


def test_thin_reference_far_from_book_is_ignored():
    # bet365 1.91/1.91 -> 50 %; Kalshi 1.80/2.25 -> 55.6 %: se aleja más de 3 puntos y no se usa.
    kalshi = _odds("kalshi", {"600": {"600": 1.80, "601": 2.25}})
    _, df, stats = _evaluate([("kalshi", kalshi)])
    assert df.empty  # sin otra referencia, el total se queda sin valorar
    assert any("kalshi se aleja" in k for k in stats.counts)


def test_thin_reference_close_to_book_is_confirmed_and_sharp_is_preferred():
    kalshi = _odds("kalshi", {"600": {"600": 1.93, "601": 1.97}})
    _, df, _ = _evaluate([("kalshi", kalshi)])
    over = _row(df, "Over Under (incl. overtime)", "Over")
    assert over["casa_ref"] == "kalshi" and over["ref_fiable"] == "confirmada"
    _, df, _ = _evaluate([("betfair-ex", _odds("betfair-ex", REF_PRICES)), ("kalshi", kalshi)])
    over = _row(df, "Over Under (incl. overtime)", "Over")
    assert over["casa_ref"] == "betfair-ex" and over["ref_fiable"] == "sharp"


def test_rows_carry_both_sides_of_the_reference_and_book_prices(run):
    _, df, _ = run
    r = _row(df, "Winner (incl. overtime)", "Celtics")
    # Lo que la página enseña en «El cálculo»: las dos cuotas de la referencia reproducen su probabilidad sin margen
    s = 1 / r["cuota_ref"] + 1 / r["cuota_ref_otra"]
    assert r["casa_ref"] == "pinnacle" and (1 / r["cuota_ref"]) / s == pytest.approx(r["p_ref"], abs=1e-9)
    assert r["cuota_otra"] > 1


def test_report_pipeline_from_evaluate_to_page(run, tmp_path):
    """Lo que hace `report` después de evaluar: nota y veredicto, plan, en_plan y página (sin red)."""
    import re

    from nbavalue.html_report import write_html
    from nbavalue.selection import Rules, daily_plan, grade_frame, plan_candidates

    _, df, _ = run
    rules = Rules(min_ev=0.03, max_odds=5.0, kelly_fraction=0.5, min_stake=0.10, max_picks=5, max_exposure=1.0)
    df = grade_frame(df.sort_values("EV", ascending=False), rules)
    plan = daily_plan(df, rules, {"actual": 10.0, "en_juego": 0.0}, ("A", "B"))
    df["en_plan"] = df.index.isin(plan_candidates(df, rules, ("A", "B")))
    df["stake_plan"] = plan["stake"].reindex(df.index)
    df["redondeada"] = plan["redondeada"].reindex(df.index)
    state = {"banca_nominal": 10.0, "kelly": 0.5, "min_stake": 0.1, "max_exposure": 1.0, "min_ev": 0.03,
             "max_odds": 5.0, "min_odds": 1.3, "max_gap": 0.12}
    html = write_html(df, tmp_path / "index.html", "09/12/2026 18:17 | bet365", "bet365.es", state).read_text(
        encoding="utf-8")
    assert "__CARDS__" not in html and 'id="cards"' not in html
    rows = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S)[1])
    assert rows and all(r["veredicto"] in ("ganadora", "sin_validar", "descartada", "poca_ventaja", "sin_valor")
                        for r in rows)
    assert all("p_modelo" not in r and "ev_modelo" not in r for r in rows)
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
