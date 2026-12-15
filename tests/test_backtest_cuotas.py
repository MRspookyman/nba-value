import json
import re

import numpy as np
import pandas as pd
import pytest

from nbavalue import backtest_cuotas as bc
from nbavalue.oddspapi import OddsPapi
from nbavalue.store import Store


def _e(price, ts="2026-12-01T00:00:00Z"):
    return {"createdAt": ts, "price": price, "active": True}


class FakeApi:
    def __init__(self):
        self.calls = []

    def price_histories(self, fid, books):
        self.calls.append(("casas", fid, books))
        mk = {"101": {"outcomes": {"1": {"players": {"0": [_e(1.9)]}}, "2": {"players": {"0": [_e(2.0)]}}}},
              "999": {"outcomes": {"1": {"players": {"0": [_e(3.0)]}}}}}
        return {b: mk for b in books}

    def price_history(self, fid, book, oid=None):
        self.calls.append(("bolsa", fid, book, oid))
        return {"101": {"outcomes": {oid: {"players": {"0": [_e(1.95 if oid == "1" else 2.1)]}}}}}


FIX = {"fixtureId": "f1", "startTime": "2026-12-02T01:00:00Z", "participant1Name": "A", "participant2Name": "B"}


def test_fetch_gets_both_betfair_sides_and_completes_old_files(tmp_path, monkeypatch):
    monkeypatch.setattr(bc, "_game_markets", lambda markets: {"101"})
    monkeypatch.setattr(bc, "_winner_outcomes", lambda markets: ("1", "2"))
    api = FakeApi()
    assert bc.fetch(api, {}, [FIX], tmp_path, log=lambda *a: None) == 1
    assert api.calls == [("casas", "f1", ("bet365.es", "pinnacle")), ("bolsa", "f1", "betfair-ex", "1"),
                         ("bolsa", "f1", "betfair-ex", "2")]
    books = json.loads((tmp_path / "f1.json").read_text())["books"]
    assert set(books["pinnacle"]) == {"101"}
    assert books["betfair-ex"]["1"][0][1] == 1.95 and books["betfair-ex"]["2"][0][1] == 2.1
    # Ya descargado y completo: nada. Fichero antiguo (sin Pinnacle y Betfair de un solo lado, en lista): solo lo que
    # falta, y conserva el resto.
    api.calls.clear()
    assert bc.fetch(api, {}, [FIX], tmp_path, log=lambda *a: None) == 0 and api.calls == []
    old = {"fixture": FIX, "books": {"bet365.es": {"101": {}}, "betfair-ex": [[1.0, 2.0, True]]}}
    (tmp_path / "f1.json").write_text(json.dumps(old))
    assert bc.fetch(api, {}, [FIX], tmp_path, log=lambda *a: None) == 1
    assert api.calls == [("casas", "f1", ("pinnacle",)), ("bolsa", "f1", "betfair-ex", "2")]
    books = json.loads((tmp_path / "f1.json").read_text())["books"]
    assert books["bet365.es"] == {"101": {}} and "101" in books["pinnacle"]
    assert books["betfair-ex"]["1"] == [[1.0, 2.0, True]] and books["betfair-ex"]["2"][0][1] == 2.1


def test_cached_finished_reads_every_window_without_repeating(tmp_path):
    store = Store(tmp_path / "s.sqlite")
    store.cache_put("oddspapi:finished:132:2026-11-20", [{"fixtureId": "a"}, {"fixtureId": "b"}])
    store.cache_put("oddspapi:finished:132:2026-11-21", [{"fixtureId": "b"}, {"fixtureId": "c"}, {"x": 1}])
    store.cache_put("oddspapi:markets", [{"fixtureId": "z"}])
    api = OddsPapi("k", store, 240)
    assert sorted(f["fixtureId"] for f in api.cached_finished()) == ["a", "b", "c"]


def _rows(n=40, seed=1):
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        p = rng.uniform(0.3, 0.7)
        won = rng.random() < p
        start = pd.Timestamp("2026-11-20T01:00:00Z") + pd.Timedelta(days=i)  # desde i = 21, tras elegir la regla
        for outcome, q, w in (("1", p, won), ("2", 1 - p, not won)):
            price = 1 / q * (1.06 if i % 4 == 0 else 0.97)  # uno de cada cuatro, bet365 paga un 6 % de más
            out.append({"fixture": f"f{i}", "start": start, "kind": "moneyline", "line": 0.0, "outcome": outcome,
                        "price": price, "p_book": q, "p_close": q, "won": w, "p_ex": q, "p_ex_close": q,
                        "bf_margin": 0.01, "price_pin": 1 / q, "p_pin": q if i % 8 == 0 else q - 0.05,
                        "p_pin_close": q})
    return pd.DataFrame(out)


def test_others_report_splits_the_betfair_rule_by_what_pinnacle_says():
    text = bc.others_report(_rows(), 7)
    assert "## NBA: qué dicen las otras casas" in text and "40 partidos terminados; 40 con cuotas de Pinnacle" in text
    assert "| moneyline | decisión | 80 |" in text and "| moneyline | cierre | 80 |" in text
    assert "| Pinnacle − bet365 | Betfair − bet365 |" in text
    # al cierre las tres fuentes dan la misma probabilidad: diferencia cero, con su intervalo
    assert "| +0,0000 (+0,0000 a +0,0000) | +0,0000 (+0,0000 a +0,0000) |" in text
    assert "| Todas | 20 | 10 |" in text  # las 10 apuestas con ventaja tienen dos lados: 20 selecciones, 10 partidos
    assert "| Pinnacle también ve 3 % o más | 10 | 5 |" in text and "| Pinnacle no ve ventaja | 10 | 5 |" in text
    assert "### Pinnacle de referencia" in text
    empty = bc.others_report(_rows().assign(p_pin=None, p_pin_close=None), 7)
    assert "Sin cuotas de Pinnacle" in empty


def test_the_interval_resamples_whole_games_and_needs_ten_of_them():
    text = lambda x, g: bc._Cell(bc.estimate(x, g)).text(False)
    assert text([0.05, 0.07], ["a", "a"]) == "+6,0 % (–)"                # un solo partido: sin intervalo
    assert text([0.1] * 9 + [-0.02] * 9, list("abcdefghi") * 2) == "+4,0 % (–)"  # 9 partidos, todavía sin intervalo
    # 10 partidos con tres líneas iguales cada uno: el mismo intervalo que con una línea por partido
    x = np.linspace(-0.2, 0.3, 10)
    games = [f"g{i}" for i in range(10)]
    one = bc.estimate(x, games)
    three = bc.estimate(np.repeat(x, 3), np.repeat(games, 3))
    assert (three.lo, three.hi) == pytest.approx((one.lo, one.hi)) and one.lo < one.mean < one.hi
    # rentabilidad con cuotas largas: el intervalo no baja de −100 %
    roi = bc.estimate(np.where(np.arange(12) == 0, 9.0, -1.0), [f"g{i}" for i in range(12)])
    assert roi.lo >= -1 and roi.mean == pytest.approx(-1 / 6)
    assert bc.holm([0.01, 0.04, 0.03]) == [True, False, False]          # 0,03 no pasa 0,05/2
    assert bc.estimate([np.nan], ["a"]) is None


def test_hours_report_measures_the_betfair_rule_at_each_decision_time_and_after_the_rule_was_chosen():
    rows = _rows()
    early = rows.assign(p_ex=rows["p_ex"] * 0.9)       # 12 h antes Betfair aún no ve que bet365 paga de más
    thin = rows.assign(bf_margin=0.05)                 # poco dinero en Betfair: la app no apuesta
    text = bc.hours_report({12: early, 7: rows, 4: thin, 0.5: pd.DataFrame()})
    assert "### Regla de Betfair en el ganador según la hora de decisión" in text
    explore, confirm = text.split("#### Confirmación: partidos desde el 10/12/2026 09:02 UTC")
    assert "| 12 | > 0 % | 40 | 0 | 0 |" in explore
    assert "| 7 | > 0 % | 40 | 20 | 10 |" in explore and "| 7 | ≥ 3 % | 40 | 20 | 10 |" in explore
    assert "| 4 | > 0 % | 0 | 0 | 0 |" in explore and "| 0,5 | > 0 % | 0 | 0 | 0 |" in explore
    assert "| 7 | > 0 % | 19 | 8 | 4 |" in confirm  # partidos 21–39: los de 24, 28, 32 y 36 pagan de más
    assert "Partidos usados (40, ids de OddsPapi)" in confirm
    lines = [ln for ln in text.splitlines() if ln.startswith("| ")]
    assert len({ln.count("|") for ln in lines}) == 1                               # todas las filas, 11 columnas


def test_devig_report_compares_the_midpoint_with_the_proportional_split_on_the_apps_rule():
    """Punto medio (la app desde el 15/12/2026) frente al proporcional: mismas selecciones, con la oferta +20 en la
    regla y en el CLV, solo a las horas a las que la app pide las cuotas y con su rango de cuotas."""
    rows = _rows()
    q = rows["p_ex"]
    # Betfair con un 2 % de margen: el proporcional deja al no favorito por encima del punto medio
    back = 1 / (q + 0.01)
    rows = rows.assign(p_ex_prop=(1 / back) / 1.02, p_ex_close_prop=(1 / back) / 1.02)
    text = bc.devig_report({7: rows, 2: rows, 0.5: rows})
    assert "### Betfair sin margen: punto medio o reparto proporcional" in text
    assert "| 2 h antes | 80 |" in text and "| 0,5 h antes | 80 |" in text and "| cierre | 80 |" in text
    assert "| 7 h antes" not in text                                   # 7 h: la app ya no pide las cuotas tan pronto
    mid = re.search(r"\| 2 h antes \| punto medio \| (\d+) \|", text)[1]
    prop = re.search(r"\| 2 h antes \| proporcional \| (\d+) \|", text)[1]
    assert int(mid) <= int(prop)                                       # el punto medio no da más no favoritos
    lines = [ln for ln in text.splitlines() if ln.startswith("| ") and "h antes |" in ln and "medio |" in ln]
    assert lines and all(ln.count("|") == 10 for ln in lines)          # 9 columnas en la tabla de la regla
    assert "h antes |" not in bc.devig_report({12: rows})                # sin horas de la app, tablas vacías


def test_band_report_splits_the_winner_with_the_offer_by_edge():
    """Ganador con la oferta +20 por tramos de ventaja (0–1 %, 1–3 % de las pruebas, ≥ 3 % de las recomendadas), con
    el punto medio y solo a las horas a las que la app pide las cuotas."""
    rows = _rows()
    text = bc.band_report({7: rows, 2: rows, 0.5: rows})
    assert "### Ganador con la oferta +20 por tramos de ventaja" in text and "| 7 h antes" not in text
    ml = bc.betfair_pool(rows)
    ml = ml[ml["price"].between(*bc.APP_ODDS)]
    ev = (ml["p_ex"] + ml["price"].map(bc.early_payout_prob)) * ml["price"] - 1
    for name, a, b in (("0 a 1 %", 0, 0.01), ("1 a 3 %", 0.01, 0.03), ("≥ 3 %", 0.03, 9)):
        n = int(((ev >= a) & (ev < b)).sum())
        assert f"| 2 h antes | {name} | {n} |" in text and f"| 0,5 h antes | {name} | {n} |" in text
    assert int(((ev >= 0.01) & (ev < 0.03)).sum()) > 0                 # hay pruebas en los datos de ejemplo
    lines = [ln for ln in text.splitlines() if ln.startswith("| ") and "h antes |" in ln]
    assert len(lines) == 6 and all(ln.count("|") == 10 for ln in lines)


def _market(mid, mtype, handicap, outcomes):
    return {"marketId": mid, "marketName": mtype, "marketType": mtype, "period": "result", "handicap": handicap,
            "playerProp": False, "outcomes": [{"outcomeId": o, "outcomeName": n} for o, n in outcomes]}


MARKETS = {str(m["marketId"]): m for m in [
    _market(111, "moneyline", 0, [(111, "1"), (112, "2")]),
    _market(500, "spreads", -5.5, [(500, "1"), (501, "2")]),
    _market(600, "totals", 225, [(600, "Over"), (601, "Under")]),
    _market(700, "oddeven", 0, [(700, "Odd"), (701, "Even")]),
]}


def test_build_rows_settles_every_side_with_the_result_and_reads_each_book_at_the_decision_and_the_close(tmp_path):
    start = pd.Timestamp("2026-12-02T00:30:00Z").timestamp()
    early, late = start - 10 * 3600, start - 1800      # antes de la decisión (7 h) y después: solo cuenta al cierre

    def two(a, b, a_close=None, b_close=None):
        return {"o1": [[early, a, True]] + ([[late, a_close, True]] if a_close else []),
                "o2": [[early, b, True]] + ([[late, b_close, True]] if b_close else [])}

    def ids(mid, quotes):
        o1, o2 = (str(o["outcomeId"]) for o in MARKETS[mid]["outcomes"])
        return {o1: quotes["o1"], o2: quotes["o2"]}

    bet = {"111": ids("111", two(1.45, 3.0, 1.40, 3.2)), "500": ids("500", two(1.9, 1.9)),
           "600": ids("600", two(1.91, 1.91)), "700": ids("700", two(1.9, 1.9))}
    pin = {"111": ids("111", two(1.42, 3.1))}
    fixture = {"fixtureId": "f1", "startTime": "2026-12-02T00:30:00Z", "participant1Name": "Boston Celtics",
               "participant2Name": "Los Angeles Lakers"}
    betfair = {"1": [[early, 1.37, True], [late, 1.36, True]], "2": [[early, 3.6, True], [late, 3.8, True]]}
    (tmp_path / "f1.json").write_text(json.dumps({"fixture": fixture, "books": {
        "bet365.es": bet, "pinnacle": pin, "betfair-ex": betfair}}))
    other = {**fixture, "fixtureId": "f2", "participant1Name": "Denver Nuggets"}  # sin resultado: fuera
    (tmp_path / "f2.json").write_text(json.dumps({"fixture": other, "books": {"bet365.es": bet}}))
    logs = pd.DataFrame([
        {"GAME_ID": "g1", "GAME_DATE": pd.Timestamp("2026-12-01"), "TEAM_ID": 1, "MATCHUP": "BOS vs. LAL", "PTS": 110},
        {"GAME_ID": "g1", "GAME_DATE": pd.Timestamp("2026-12-01"), "TEAM_ID": 2, "MATCHUP": "LAL @ BOS", "PTS": 104}])
    teams = pd.DataFrame([{"team_id": 1, "tri": "BOS", "nick": "Celtics"},
                          {"team_id": 2, "tri": "LAL", "nick": "Lakers"},
                          {"team_id": 3, "tri": "DEN", "nick": "Nuggets"}])

    rows = bc.build_rows(tmp_path, logs, teams, MARKETS, 7).set_index(["kind", "outcome"])
    # Par o impar no se mide; BOS gana 110-104: cubre el -5,5 y el partido se queda en 214 (Under 225)
    assert sorted(rows.index) == [("moneyline", "1"), ("moneyline", "2"), ("spread", "1"), ("spread", "2"),
                                  ("total", "Over"), ("total", "Under")]
    assert rows["won"].to_dict() == {("moneyline", "1"): True, ("moneyline", "2"): False, ("spread", "1"): True,
                                     ("spread", "2"): False, ("total", "Over"): False, ("total", "Under"): True}
    win = rows.loc[("moneyline", "1")]
    assert win["price"] == 1.45 and win["p_book"] == pytest.approx(bc.devig([1.45, 3.0])[0])
    assert win["p_close"] == pytest.approx(bc.devig([1.40, 3.2])[0])
    # Betfair sin margen con sus dos lados, como en la app (no 1/cuota de un lado): el punto medio entre comprar y
    # vender cada lado, (1/1,37 + 1 − 1/3,6) / 2; el reparto proporcional de antes, al lado para comparar
    assert win["p_ex"] == pytest.approx((1 / 1.37 + 1 - 1 / 3.6) / 2) and win["p_ex_close"] == pytest.approx(
        bc.devig_mid([1.36, 3.8])[0])
    assert rows.loc[("moneyline", "2"), "p_ex"] == pytest.approx(bc.devig_mid([1.37, 3.6])[1])
    assert win["p_ex_prop"] == pytest.approx(bc.devig([1.37, 3.6])[0])
    assert win["p_ex_prop"] < win["p_ex"]                                     # el favorito, por debajo
    assert rows.loc[("moneyline", "2"), "p_ex_prop"] > rows.loc[("moneyline", "2"), "p_ex"]  # y el no favorito, encima
    assert win["p_ex_close_prop"] == pytest.approx(bc.devig([1.36, 3.8])[0])
    assert win["bf_margin"] == pytest.approx(1 / 1.37 + 1 / 3.6 - 1)
    assert win["p_pin"] == pytest.approx(bc.devig([1.42, 3.1])[0]) and pd.isna(rows.loc[("total", "Over"), "p_pin"])
    assert "p_model" not in rows

    acc = bc.accuracy(rows.reset_index())
    assert list(acc.columns) == ["n", "bet365", "bet365 cierre", "betfair"] and list(acc["n"]) == [2, 2, 2]
    strat = bc.strategies(rows.reset_index())
    assert list(strat.columns) == ["mercado", "referencia", "EV mín", "n", "EV al cierre", "ROI"]
    assert set(strat["referencia"]) == {"—", "betfair"} and len(strat[strat["referencia"] == "—"]) == 3
    bf = strat[strat["referencia"] == "betfair"]
    # Betfair 72,6 % frente a 1,45 de bet365: +5,3 %, por encima de los dos umbrales; el Lakers, no
    assert list(bf["EV mín"]) == [0.0, 0.03] and list(bf["n"]) == [1, 1]
    assert bf["ROI"].iloc[0] == pytest.approx(0.45)

    # Fichero de antes del 14/12/2026: Betfair de un solo lado, sin probabilidad de Betfair ni regla
    (tmp_path / "f1.json").write_text(json.dumps({"fixture": fixture, "books": {
        "bet365.es": bet, "pinnacle": pin, "betfair-ex": betfair["1"]}}))
    old = bc.build_rows(tmp_path, logs, teams, MARKETS, 7)
    assert old.loc[old["kind"] == "moneyline", "p_ex"].isna().all()
    assert set(bc.strategies(old)["referencia"]) == {"—"}


def test_rate_limited_historical_calls_back_off_until_the_other_workflow_lets_go(monkeypatch, tmp_path):
    class Resp:
        def __init__(self, status, body):
            self.status_code, self._body = status, body

        def json(self):
            return self._body

    answers = [Resp(429, {"error": {"code": "RATE_LIMITED", "retryMs": 500}})] * 3 + [Resp(200, {"ok": 1})]
    clock, sleeps = [1000.0], []

    def sleep(s):
        sleeps.append(s)
        clock[0] += s

    monkeypatch.setattr("nbavalue.oddspapi.requests.get", lambda *a, **k: answers.pop(0))
    monkeypatch.setattr("nbavalue.oddspapi.time.sleep", sleep)
    monkeypatch.setattr("nbavalue.oddspapi.time.monotonic", lambda: clock[0])
    monkeypatch.setattr("nbavalue.oddspapi.random.uniform", lambda a, b: 0.0)
    api = OddsPapi("k", Store(tmp_path / "s.sqlite"), 240)
    assert api._get("historical-odds", billable=False, fixtureId="f") == {"ok": 1}
    assert sleeps == pytest.approx([5.1, 10.2, 20.4])  # una llamada cada 5 s por clave, y luego el doble
