"""Páginas estáticas: datos que lleva el informe y liquidación en el navegador (JS ejecutado con node/bun)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess

import pandas as pd
import pytest

from nbavalue.html_report import candidates, write_bets_page, write_html

STATE = {"banca_nominal": 100.0, "kelly": 0.25, "min_stake": 1.0, "max_exposure": 0.25, "validation_bets": 50,
         "peso_modelo": 0.35, "min_ev": 0.02}
C4_FIELDS = {"id", "inicio", "inicio_utc", "partido", "mercado", "seleccion", "cuota", "p", "p_push", "p_extra", "EV",
             "nota", "score", "a_favor", "en_contra", "fuente", "casa_ref", "stake_plan", "liquidacion", "fixture_id",
             "market_id", "outcome_id", "game_id"}
HOME, AWAY = 1, 2


def _pick(pid, nota, stake_plan, kind="moneyline", outcome="1", team=HOME):
    info = {"kind": kind, "period": "game", "ot": True, "line": 0.0, "outcome": outcome, "home": HOME, "away": AWAY,
            "team": team}
    return {"id": pid, "inicio": "10/12 01:30", "inicio_utc": "2026-12-10T00:30:00+00:00", "partido": "BOS @ NYK",
            "mercado": "Winner (incl. overtime)", "seleccion": "Knicks", "cuota": 1.9, "cuota_justa": 1.7,
            "p": 0.55, "p_modelo": 0.56, "p_ref": 0.54, "p_push": 0.0, "p_extra": 0.01, "EV": 0.064, "stake": 2.1,
            "stake_plan": stake_plan, "fuente": "modelo+ref", "casa_ref": "pinnacle", "aviso": "", "contexto": "",
            "link": "", "nota": nota, "score": 70, "a_favor": "EV alto", "en_contra": "",
            "liquidacion": json.dumps(info), "fixture_id": "id100", "market_id": "111", "outcome_id": "112",
            "game_id": "401700001"}


def _embedded(html: str, script_id: str):
    return json.loads(re.search(rf'<script id="{script_id}" type="application/json">(.*?)</script>', html, re.S)[1])


def test_report_embeds_candidates_and_state(tmp_path):
    df = pd.DataFrame([_pick("aaa111", "A", 3.5), _pick("bbb222", "B", float("nan")),
                       {**_pick("ccc333", "X", float("nan")), "EV": -0.05}])
    html = write_html(df, tmp_path / "index.html", "10/12/2026 16:30 | bet365", "bet365.es", [], STATE).read_text(
        encoding="utf-8")
    rows = {r["id"]: r for r in _embedded(html, "data")}
    assert set(rows) == {"aaa111"}  # las tres son la misma selección: se queda la del plan
    assert C4_FIELDS <= set(rows["aaa111"]) and rows["aaa111"]["categoria"] == "recomendada"
    assert rows["aaa111"]["stake_plan"] == 3.5
    assert _embedded(html, "planinfo") == STATE
    assert "nbavalue.v1" in html and "'10/12 16:30'" in html


def test_candidates_classify_and_drop_noise():
    def row(pid, sel, cuota, p_ref, p_modelo, mercado="Over Under (incl. overtime)", fuente="modelo+ref", stake=None,
            kind="total", period="game"):
        r = _pick(pid, "X", stake, kind=kind, outcome=sel.split()[0])
        info = {**json.loads(r["liquidacion"]), "period": period}
        return {**r, "seleccion": sel, "mercado": mercado, "cuota": cuota, "p_ref": p_ref, "p_modelo": p_modelo,
                "p_extra": 0.0, "fuente": fuente, "score": 40, "liquidacion": json.dumps(info)}
    df = pd.DataFrame([
        row("plan", "Under 215.5", 2.04, 0.505, 0.37, stake=0.15),
        row("mkt", "Over 220.5", 2.10, 0.48, 0.50, mercado="Handicap (incl. overtime)"),      # Betfair ve +0,8 %
        row("mod", "Over 111.5", 2.00, 0.47, 0.56, mercado="Over Under Team 1 (incl. overtime)"),  # solo el modelo: +12 %
        row("mod2", "Over 112.5", 2.10, 0.44, 0.53, mercado="Over Under Team 1 (incl. overtime)"),  # misma idea, otra línea
        row("far", "Over 230.5", 3.00, 0.30, 0.50, mercado="Winner (incl. overtime)"),        # modelo a 20 puntos del mercado
        row("q1", "Over 55.5", 2.00, 0.45, 0.60, mercado="Over Under First Quarter", period="q1"),  # cuarto: fuera
        row("bad", "Under 230.5", 1.80, 0.40, 0.45, mercado="Over Under Team 2 (incl. overtime)"),  # nadie ve valor
    ])
    got = candidates(df).set_index("id")["categoria"].to_dict()
    assert got == {"plan": "recomendada", "mkt": "mercado", "mod": "modelo"}


def test_bets_page_has_no_python_data(tmp_path):
    a = write_bets_page(tmp_path / "a.html").read_text(encoding="utf-8")
    b = write_bets_page(tmp_path / "b.html").read_text(encoding="utf-8")
    assert a == b  # página fija: no depende de nada del lado de Python
    assert 'type="application/json"' not in a and "__" not in a
    assert "localStorage" in a and "fetch('resultados.json', {cache: 'no-store'})" in a


# ---------------------------------------------------------------- liquidación en JS
# Mismo partido que tests/test_bets.py: local 110 (28+27+25+25 +5 en la prórroga), visitante 108 (30+25+25+25 +3)
GAME = {"pts": {"1": 110, "2": 108}, "quarters": {"1": [28, 27, 25, 25], "2": [30, 25, 25, 25]},
        "overtime": {"1": 5, "2": 3}, "max_lead": {"1": 9, "2": 6}}
LOSS = {"pts": {"1": 100, "2": 112}, "quarters": {"1": [25] * 4, "2": [28] * 4}, "overtime": {"1": 0, "2": 0}}


def team(kind, outcome="1", line=0.0, period="game", ot=True, team_id=HOME, **extra):
    return {"kind": kind, "outcome": outcome, "line": line, "period": period, "ot": ot, "home": HOME, "away": AWAY,
            "team": team_id, **extra}


CASES = [
    (team("moneyline"), GAME, "ganada"),                                # gana el local en la prórroga
    (team("moneyline", ot=False), GAME, "devuelta"),                    # empate 105-105 a tiempo reglamentario
    (team("spread", line=-2.0), GAME, "devuelta"),                      # gana por 2 exactos con -2
    (team("spread", "2", line=1.5, team_id=AWAY), GAME, "perdida"),     # visitante +1.5 pierde por 2
    (team("total", "Over", 218.0), GAME, "devuelta"),
    (team("total", "Under", 217.5, ot=False), GAME, "ganada"),          # 210 a tiempo reglamentario
    (team("team_total", "Under", 108.5, team_id=AWAY), GAME, "ganada"),
    (team("total", "Over", 57.5, period="q1", ot=False), GAME, None),   # por periodos: a mano
    (team("total", "Under", 217.5, ot=False), {**GAME, "quarters": None}, None),  # sin cuartos: a mano
    (team("moneyline", early20=True), {**LOSS, "max_lead": {"1": 22, "2": 3}}, "ganada"),  # oferta +20
    (team("moneyline", early20=True), {**LOSS, "max_lead": {"1": 19, "2": 15}}, "perdida"),
    (team("moneyline", early20=True), LOSS, None),                      # sin jugada a jugada: a mano
    (team("moneyline"), LOSS, "perdida"),
]

_RUNTIME = shutil.which("node") or shutil.which("bun")


@pytest.fixture(scope="module")
def js_results(tmp_path_factory):
    if _RUNTIME is None:
        pytest.skip("ni node ni bun en el PATH")
    tmp = tmp_path_factory.mktemp("js")
    page = write_bets_page(tmp / "apuestas.html").read_text(encoding="utf-8")
    grading = re.search(r"/\* grading:start \*/(.*?)/\* grading:end \*/", page, re.S)[1]
    bets = [{"uid": "u1", "cuota": 2.0, "stake": 10, "estado": "pendiente", "game_id": "g1", "fixture_id": "f1",
             "market_id": "m1", "outcome_id": "o1", "liquidacion": json.dumps(team("moneyline")), "cuota_cierre": None},
            {"uid": "u2", "cuota": 3.0, "stake": 5, "estado": "pendiente", "game_id": "g1", "fixture_id": "f1",
             "market_id": "m2", "outcome_id": "o2", "liquidacion": json.dumps({"kind": "manual"}),
             "cuota_cierre": None}]
    results = {"generado": "2026-12-10T17:00:00Z", "partidos": {"g1": GAME}, "cierre": {"f1|m1|o1": 1.8}}
    script = tmp / "grading.js"
    script.write_text(grading + f"""
const cases = {json.dumps([[i, g] for i, g, _ in CASES])};
const store = {{banca_inicial: 100, apuestas: {json.dumps(bets)}}};
const changed = applyResults(store, {json.dumps(results)});
console.log(JSON.stringify({{grades: cases.map(([i, g]) => {{ const r = gradeBet(i, g); return r && r[0]; }}),
                            changed, bets: store.apuestas}}));
""", encoding="utf-8")
    out = subprocess.run([_RUNTIME, str(script)], capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(out.stdout)


@pytest.mark.parametrize("n", range(len(CASES)))
def test_js_grading_matches_python_rules(js_results, n):
    assert js_results["grades"][n] == CASES[n][2]


def test_js_settles_pending_bets_and_fills_closing_odds(js_results):
    won, manual = js_results["bets"]
    assert js_results["changed"] == 1
    assert won["estado"] == "ganada" and won["beneficio"] == 10 and won["cuota_cierre"] == 1.8
    assert manual["estado"] == "pendiente" and manual.get("beneficio") is None and manual["cuota_cierre"] is None
