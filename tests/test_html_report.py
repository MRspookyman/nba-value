"""Páginas estáticas: datos que lleva el informe y liquidación en el navegador (JS ejecutado con node/bun)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pandas as pd
import pytest

from nbavalue.__main__ import RUN_TIMES_UTC
from nbavalue.bets import grade
from nbavalue.html_report import (
    _LEDGER_JS,
    candidates,
    write_bets_page,
    write_html,
    write_signals,
)

STATE = {"banca_nominal": 100.0, "kelly": 0.25, "min_stake": 1.0, "max_exposure": 0.25, "validation_bets": 50,
         "peso_modelo": 0.35, "min_ev": 0.02, "max_odds": 5.0, "min_odds": 1.3, "max_gap": 0.12,
         "generado": "2026-12-10T16:30:00+00:00", "revisiones_utc": ["17:17", "22:17"], "actualizar": None}
C4_FIELDS = {"id", "inicio", "inicio_utc", "partido", "mercado", "seleccion", "cuota", "cuota_otra", "cuota_ref",
             "cuota_ref_otra", "p", "p_ref", "p_casa", "p_push", "p_extra", "EV", "ev_mercado", "veredicto", "categoria",
             "en_plan", "nota", "score", "fuente", "casa_ref", "ref_fiable", "stake_plan", "liquidacion",
             "fixture_id", "market_id", "outcome_id", "game_id"}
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


def _line(pid, sel, market_id, p_casa, veredicto="sin_valor", kind="total", period="game", **kw):
    """Una cuota de hándicap o total: cada línea es un mercado de OddsPapi con sus dos lados."""
    r = _pick(pid, "X", float("nan"), kind=kind, outcome=sel.split()[0])
    info = {**json.loads(r["liquidacion"]), "period": period}
    return {**r, "seleccion": sel, "mercado": "Over Under (incl. overtime)", "market_id": market_id,
            "outcome_id": pid, "p_casa": p_casa, "cuota": round(0.95 / p_casa, 2), "veredicto": veredicto,
            "p_extra": 0.0, "liquidacion": json.dumps(info), **kw}


def test_report_embeds_every_main_line_with_its_verdict_and_state(tmp_path):
    df = pd.DataFrame([
        {**_pick("aaa111", "A", 3.5), "veredicto": "ganadora", "en_plan": True, "p_casa": 0.53},
        {**_pick("bbb222", "X", float("nan")), "seleccion": "Celtics", "outcome_id": "113", "veredicto": "sin_valor",
         "p_casa": 0.47},
        _line("ccc333", "Over 230.5", "200", 0.30),                 # línea alternativa sin valor: no sale
        _line("ddd444", "Over 220.5", "201", 0.49),                 # línea principal: salen los dos lados
        _line("ddd445", "Under 220.5", "201", 0.51),
    ])
    html = write_html(df, tmp_path / "index.html", "10/12/2026 16:30 | bet365", "bet365.es", [], STATE).read_text(
        encoding="utf-8")
    rows = {r["id"]: r for r in _embedded(html, "data")}
    assert set(rows) == {"aaa111", "bbb222", "ddd444", "ddd445"}
    assert C4_FIELDS <= set(rows["aaa111"])
    assert rows["aaa111"]["categoria"] == "recomendada" and rows["aaa111"]["en_plan"] is True
    assert rows["aaa111"]["stake_plan"] == 3.5
    assert {rows[i]["categoria"] for i in ("bbb222", "ddd444", "ddd445")} == {"sin_valor"}
    assert _embedded(html, "planinfo") == STATE
    assert "nbavalue.v1" in html and "'10/12 16:30'" in html


def test_candidates_keep_main_lines_and_only_the_valuable_alternatives():
    df = pd.DataFrame([
        _line("main_o", "Over 224.5", "300", 0.50),                               # principal (dos lados)
        _line("main_u", "Under 224.5", "300", 0.50),
        _line("alt1", "Under 230.5", "301", 0.40, "sin_validar", ev_mercado=0.05),  # Betfair ve valor
        _line("alt2", "Under 232.5", "302", 0.38, "sin_validar", ev_mercado=0.04),  # mismo lado: se queda alt1
        _line("alt3", "Over 216.5", "303", 0.62, "poca_ventaja", ev_mercado=0.01),
        _line("mod", "Over 112.5", "304", 0.60, "solo_modelo", p_modelo=0.66, p_ref=0.58,
              mercado="Over Under Team 1 (incl. overtime)"),                    # otro mercado: también sale
        _line("mod2", "Over 218.5", "308", 0.60, "solo_modelo", p_modelo=0.66, p_ref=0.58),  # lado de alt3: fuera
        _line("far", "Over 212.5", "305", 0.66, "solo_modelo", p_modelo=0.90, p_ref=0.66),  # modelo a 24 puntos
        _line("bad", "Under 212.5", "305", 0.34),                                  # alternativa sin valor
        _line("q1", "Over 55.5", "306", 0.45, "sin_validar", period="q1", ev_mercado=0.06),  # cuarto: fuera
        _line("long", "Under 240.5", "307", 0.12, "sin_validar", ev_mercado=0.08),  # cuota 7,9: fuera de rango
    ])
    got = candidates(df).set_index("id")["categoria"].to_dict()
    assert got == {"main_o": "sin_valor", "main_u": "sin_valor", "alt1": "mercado", "alt3": "mercado", "mod": "modelo"}


def test_candidates_keep_the_explore_picks_and_put_explore_lines_first():
    df = pd.DataFrame([
        _line("main_o", "Over 224.5", "300", 0.50, "explorar", ev_mercado=0.04, en_explorar=True,
              explorar_tipo="principal"),
        _line("main_u", "Under 224.5", "300", 0.50),
        _line("pick", "Under 236.5", "309", 0.30, "explorar", ev_mercado=0.035, en_explorar=True,
              explorar_tipo="alternativa"),                                  # prueba del día: siempre sale
        _line("alt1", "Under 230.5", "301", 0.40, "sin_validar", ev_mercado=0.09),
        _line("alt2", "Under 232.5", "302", 0.38, "explorar", ev_mercado=0.04,
              explorar_tipo="alternativa"),                                   # mismo lado que alt1: gana la prueba
    ])
    got = candidates(df).set_index("id")
    assert got["categoria"].to_dict() == {"main_o": "explorar", "main_u": "sin_valor", "pick": "explorar",
                                          "alt2": "explorar"}
    assert got["en_explorar"].to_dict() == {"main_o": True, "main_u": False, "pick": True, "alt2": False}
    assert got["linea_principal"].to_dict() == {"main_o": True, "main_u": True, "pick": False, "alt2": False}


def test_candidates_without_verdicts_or_rows():
    assert candidates(pd.DataFrame({"stake_plan": []})).empty
    df = pd.DataFrame([_pick("aaa111", "A", 3.5)])            # sin grade_frame: «sin_valor» y sin plan
    row = candidates(df).iloc[0]
    assert row["veredicto"] == "sin_valor" and row["categoria"] == "sin_valor" and not row["en_plan"]


def test_run_times_match_the_workflow_schedule():
    yml = (Path(__file__).parents[1] / ".github" / "workflows" / "daily.yml").read_text(encoding="utf-8")
    crons = re.findall(r'cron: "(\d+) (\d+) \* \* \*"', yml)
    assert sorted(f"{int(h):02d}:{int(m):02d}" for m, h in crons) == sorted(RUN_TIMES_UTC)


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


DRAW = {"pts": {"11": 2, "12": 2}, "max_lead": {"11": 2, "12": 0}}


def foot(outcome, **extra):
    info = {"kind": "1x2", "deporte": "futbol", "period": "game", "ot": False, "line": 0.0, "outcome": outcome,
            "home": 11, "away": 12, **extra}
    return info if outcome == "X" else {**info, "team": 11 if outcome == "1" else 12}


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
    # Fútbol: goles por id de participante; 2-2 tras ir 2-0 (el local llegó a ir dos goles arriba)
    (foot("1"), DRAW, "perdida"),
    (foot("1", early2=True), DRAW, "ganada"),                           # pago anticipado
    (foot("2", early2=True), DRAW, "perdida"),
    (foot("X"), DRAW, "ganada"),
    (foot("1", early2=True), {"pts": DRAW["pts"]}, None),               # sin el orden de los goles: a mano
    (foot("2"), {"pts": {"11": 1, "12": 3}}, "ganada"),
    (foot("1"), {"pts": {}}, None),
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


@pytest.mark.parametrize("n", [i for i, (info, _, _) in enumerate(CASES) if info.get("deporte") == "futbol"])
def test_python_grades_football_like_the_page(n):
    info, game, expected = CASES[n]
    got = grade(info, game)
    assert (got and got[0]) == expected


def test_js_settles_pending_bets_and_fills_closing_odds(js_results):
    won, manual = js_results["bets"]
    assert js_results["changed"] == 1
    assert won["estado"] == "ganada" and won["beneficio"] == 10 and won["cuota_cierre"] == 1.8
    assert manual["estado"] == "pendiente" and manual.get("beneficio") is None and manual["cuota_cierre"] is None


def _run_js(tmp_path, code: str):
    if _RUNTIME is None:
        pytest.skip("ni node ni bun en el PATH")
    script = tmp_path / "t.js"
    script.write_text(_LEDGER_JS + code, encoding="utf-8")
    out = subprocess.run([_RUNTIME, str(script)], capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(out.stdout)


def test_js_clv_uses_the_closing_probability_without_margin(tmp_path):
    # Cierre 1,80 / 2,10: sin margen, 53,85 %. A cuota 2,00 el CLV es +7,7 %, no el +11,1 % de 2,00 / 1,80 − 1.
    bet = {"uid": "u1", "cuota": 2.0, "stake": 10, "estado": "pendiente", "game_id": "g1", "fixture_id": "f1",
           "market_id": "m1", "outcome_id": "o1", "liquidacion": json.dumps(team("moneyline")), "cuota_cierre": None,
           "p_extra": 0.0}
    old = {**bet, "uid": "u2", "cuota_cierre": 1.8, "estado": "ganada", "beneficio": 10}   # guardada antes del cambio
    offer = {**bet, "uid": "u3", "p_extra": 0.01}
    res = {"partidos": {"g1": GAME}, "cierre": {"f1|m1|o1": 1.8, "f1|m1|o2": 2.1, "f1|m9|o1": 1.5}}
    got = _run_js(tmp_path, f"""
const store = {{banca_inicial: 100, apuestas: {json.dumps([bet, old, offer])}}};
applyResults(store, {json.dumps(res)});
console.log(JSON.stringify({{p: store.apuestas.map(b => b.p_cierre), clv: store.apuestas.map(clvOf),
                            mean: summarize(store.apuestas).clv}}));
""")
    p = (1 / 1.8) / (1 / 1.8 + 1 / 2.1)
    assert got["p"] == [pytest.approx(p, abs=1e-4)] * 3
    assert got["clv"][:2] == [pytest.approx(2 * p - 1, abs=1e-3)] * 2
    assert got["clv"][2] == pytest.approx(2 * (p + 0.01) - 1, abs=1e-3)   # la oferta +20 también cuenta


def test_js_clv_is_unknown_without_the_other_side(tmp_path):
    bet = {"uid": "u1", "cuota": 2.0, "stake": 10, "estado": "ganada", "beneficio": 10, "fixture_id": "f1",
           "market_id": "m1", "outcome_id": "o1", "cuota_cierre": None}
    got = _run_js(tmp_path, f"""
const store = {{banca_inicial: 100, apuestas: [{json.dumps(bet)}]}};
applyResults(store, {{partidos: {{}}, cierre: {{"f1|m1|o1": 1.8}}}});
console.log(JSON.stringify({{b: store.apuestas[0], clv: summarize(store.apuestas).clv}}));
""")
    assert got["b"]["cuota_cierre"] == 1.8 and got["b"].get("p_cierre") is None and got["clv"] is None


def test_js_plan_phase_counts_only_the_apps_bets(tmp_path):
    """La validación y la pausa por CLV miran solo las ganadoras: 60 pruebas con CLV negativo no paran el plan."""
    def bet(i, cat, clv_sign):
        return {"uid": f"u{i}", "cuota": 2.0, "stake": 0.1, "estado": "perdida", "beneficio": -0.1,
                "p_cierre": 0.5 + 0.05 * clv_sign, "p_extra": 0, "categoria": cat, "inicio_utc": "2026-12-01"}
    tests_ = [bet(i, "explorar", -1) for i in range(60)]
    wins = [bet(100 + i, "recomendada", -1) for i in range(50)]
    got = _run_js(tmp_path, f"""
const ph = bets => phaseOf(bets, {{actual: 100, inicial: 100, caida: 0, maximo: 100}}, {{validation_bets: 50}});
const a = ph({json.dumps(tests_)}), b = ph({json.dumps(tests_ + wins)});
console.log(JSON.stringify({{a: [a.pausa, a.liquidadas, a.validacion], b: [b.pausa, b.liquidadas]}}));
""")
    assert got["a"] == [False, 0, [0, 50]]
    assert got["b"] == [True, 50]


def test_the_daily_run_puts_the_signals_of_this_report_in_the_page(tmp_path):
    """La ejecución diaria apunta las señales después de escribir la página y luego le pone el resumen nuevo (con «La
    app con 100 €»): solo cambia ese bloque, aunque un texto lleve «</script>»."""
    df = pd.DataFrame([{**_pick("aaa111", "A", 3.5), "veredicto": "ganadora", "en_plan": True}])
    page = write_html(df, tmp_path / "index.html", "10/12/2026 16:30 | bet365", "bet365.es", [], STATE, {"total": 1})
    before = page.read_text(encoding="utf-8")
    assert '<section id="appbank"' in before and "function appBank()" in before
    summary = {"total": 2, "banca": {"banca": 101.5, "ultimas": [{"partido": "A </script><b>B"}]}}
    after = write_signals(page, summary).read_text(encoding="utf-8")
    assert _embedded(after, "signals") == summary
    block = r'<script id="signals" type="application/json">.*?</script>'
    assert re.sub(block, "", after, flags=re.DOTALL) == re.sub(block, "", before, flags=re.DOTALL)


def test_page_scripts_parse(tmp_path):
    """Todo el JS de las dos páginas compila (node --check): un error de sintaxis dejaría la página en blanco."""
    if shutil.which("node") is None:
        pytest.skip("node no está en el PATH")
    df = pd.DataFrame([{**_pick("aaa111", "A", 3.5), "veredicto": "ganadora", "en_plan": True},
                       _line("bbb222", "Under 220.5", "201", 0.49, "explorar", ev_mercado=0.04, en_explorar=True,
                             explorar_tipo="principal")])
    summary = {"desde": "2026-12-11T17:20:00Z", "pendientes": 3, "total": 9,
               "tipos": [{"clave": "ganador|alta", "nombre": "Ganador", "n": 4, "senales": 4, "clv": 0.03,
                          "ic": [-0.01, 0.07], "estado": "midiendo"}]}
    pages = [write_html(df, tmp_path / "index.html", "10/12/2026 16:30 | bet365", "bet365.es", [], STATE, summary),
             write_bets_page(tmp_path / "apuestas.html")]
    assert _embedded(pages[0].read_text(encoding="utf-8"), "signals") == summary
    for page in pages:
        scripts = re.findall(r"<script>(.*?)</script>", page.read_text(encoding="utf-8"), re.S)
        assert scripts
        for i, code in enumerate(scripts):
            js = tmp_path / f"{page.stem}{i}.js"
            js.write_text(code, encoding="utf-8")
            subprocess.run(["node", "--check", str(js)], check=True, capture_output=True)
