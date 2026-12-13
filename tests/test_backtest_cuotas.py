import json

import numpy as np
import pandas as pd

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
        return {"101": {"outcomes": {"1": {"players": {"0": [_e(1.95)]}}}}}


FIX = {"fixtureId": "f1", "startTime": "2026-12-02T01:00:00Z", "participant1Name": "A", "participant2Name": "B"}


def test_fetch_gets_bet365_and_pinnacle_in_one_call_and_completes_old_files(tmp_path, monkeypatch):
    monkeypatch.setattr(bc, "_game_markets", lambda markets: {"101"})
    monkeypatch.setattr(bc, "_winner_outcome", lambda markets: "1")
    api = FakeApi()
    assert bc.fetch(api, {}, [FIX], tmp_path, log=lambda *a: None) == 1
    assert api.calls == [("casas", "f1", ("bet365.es", "pinnacle")), ("bolsa", "f1", "betfair-ex", "1")]
    books = json.loads((tmp_path / "f1.json").read_text())["books"]
    assert set(books["pinnacle"]) == {"101"} and books["betfair-ex"][0][1] == 1.95
    # Ya descargado y completo: nada. Descargado sin Pinnacle: solo Pinnacle, y conserva el resto.
    api.calls.clear()
    assert bc.fetch(api, {}, [FIX], tmp_path, log=lambda *a: None) == 0 and api.calls == []
    old = {"fixture": FIX, "books": {"bet365.es": {"101": {}}, "betfair-ex": [[1.0, 2.0, True]]}}
    (tmp_path / "f1.json").write_text(json.dumps(old))
    assert bc.fetch(api, {}, [FIX], tmp_path, log=lambda *a: None) == 1
    assert api.calls == [("casas", "f1", ("pinnacle",))]
    books = json.loads((tmp_path / "f1.json").read_text())["books"]
    assert books["bet365.es"] == {"101": {}} and books["betfair-ex"] == [[1.0, 2.0, True]] and "101" in books["pinnacle"]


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
        for outcome, q, w in (("1", p, won), ("2", 1 - p, not won)):
            price = 1 / q * (1.06 if i % 4 == 0 else 0.97)  # uno de cada cuatro, bet365 paga un 6 % de más
            out.append({"fixture": f"f{i}", "kind": "moneyline", "line": 0.0, "outcome": outcome, "price": price,
                        "p_book": q, "p_close": q, "p_model": q, "won": w, "p_ex": q, "p_ex_close": q,
                        "price_pin": 1 / q, "p_pin": q if i % 8 == 0 else q - 0.05, "p_pin_close": q})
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


def test_the_confidence_interval_counts_lines_of_the_same_game_once():
    one_game = bc._ci([0.10, 0.10, 0.10, -0.02], groups=["a", "a", "a", "b"])
    independent = bc._ci([0.10, 0.10, 0.10, -0.02])
    width = lambda s: float(s.split("(")[1].split(" a ")[1].rstrip(" %)").replace(",", ".").replace("−", "-")) \
        - float(s.split("(")[1].split(" a ")[0].rstrip(" %").replace(",", ".").replace("−", "-"))
    assert one_game.startswith("+7,0 %") and independent.startswith("+7,0 %")
    assert width(one_game) > width(independent)  # dos partidos, no cuatro apuestas independientes
    assert bc._ci([0.05, 0.07], groups=["a", "a"]) == "+6,0 %"  # un solo partido: sin intervalo


def test_hours_report_measures_the_betfair_rule_at_each_decision_time():
    rows = _rows()
    early = rows.assign(p_ex=rows["p_ex"] * 0.9)       # 12 h antes Betfair aún no ve que bet365 paga de más
    text = bc.hours_report({12: early, 7: rows, 0.5: pd.DataFrame()})
    assert "### Regla de Betfair en el ganador según la hora de decisión" in text and "40 partidos." in text
    assert "| 12 | > 0 % | 0 | 0 |" in text
    assert "| 7 | > 0 % | 20 | 10 |" in text and "| 7 | ≥ 3 % | 20 | 10 |" in text   # 1 de cada 4 paga un 6 % de más
    assert "| 0,5 | > 0 % | 0 | 0 |" in text                                       # hora sin historial
    lines = [ln for ln in text.splitlines() if ln.startswith("| ")]
    assert len({ln.count("|") for ln in lines}) == 1                               # todas las filas, 10 columnas
