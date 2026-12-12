"""Página «Hoy»: datos que lleva el informe, filtros, sin registro de apuestas en el navegador y JS que compila."""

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
from nbavalue.html_report import candidates, write_app_files, write_html, write_signals

STATE = {"banca_nominal": 100.0, "kelly": 0.25, "min_stake": 1.0, "max_exposure": 0.25,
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
    assert "'10/12 16:30'" in html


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


# ---------------------------------------------------------------- liquidación (bets.grade)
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

@pytest.mark.parametrize("n", [i for i, (info, _, _) in enumerate(CASES) if info.get("deporte") == "futbol"])
def test_python_grades_football(n):
    info, game, expected = CASES[n]
    got = grade(info, game)
    assert (got and got[0]) == expected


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


def test_the_page_filters_by_type_and_sport_and_keeps_nothing_of_the_user(tmp_path):
    """Filtros por tipo (recomendadas, de prueba, aceptables, todas) y deporte; sin «Ya la he apostado» ni registro
    en el navegador: los resultados del usuario se cuentan por el chat."""
    df = pd.DataFrame([{**_pick("aaa111", "A", 3.5), "veredicto": "ganadora", "en_plan": True}])
    html = write_html(df, tmp_path / "index.html", "10/12/2026 16:30 | bet365", "bet365.es", [], STATE).read_text(
        encoding="utf-8")
    assert '<nav class="filters" id="filters"' in html
    for key in ("recomendadas", "prueba", "aceptables", "todas", "nba", "futbol"):
        assert f"{key}:" in html or f"'{key}'" in html
    for gone in ("localStorage", "Ya la he apostado", "Mis apuestas", "apuestas.html", "data-save"):
        assert gone not in html


def test_app_files_send_the_old_bets_page_to_today(tmp_path):
    write_app_files(tmp_path)
    old = (tmp_path / "apuestas.html").read_text(encoding="utf-8")
    assert 'url=index.html' in old and "location.replace('index.html')" in old
    sw = (tmp_path / "sw.js").read_text(encoding="utf-8")
    assert "apuestas.html" not in sw and "valor-nba-v2" in sw  # caché nueva: la vieja guardaba «Mis apuestas»
    assert json.loads((tmp_path / "manifest.webmanifest").read_text(encoding="utf-8"))["start_url"] == "./index.html"


def test_page_scripts_parse(tmp_path):
    """Todo el JS de la página compila (node --check): un error de sintaxis la dejaría en blanco."""
    if shutil.which("node") is None:
        pytest.skip("node no está en el PATH")
    df = pd.DataFrame([{**_pick("aaa111", "A", 3.5), "veredicto": "ganadora", "en_plan": True},
                       _line("bbb222", "Under 220.5", "201", 0.49, "explorar", ev_mercado=0.04, en_explorar=True,
                             explorar_tipo="principal")])
    summary = {"desde": "2026-12-11T17:20:00Z", "pendientes": 3, "total": 9,
               "tipos": [{"clave": "ganador|alta", "nombre": "Ganador", "n": 4, "senales": 4, "clv": 0.03,
                          "ic": [-0.01, 0.07], "estado": "midiendo"}]}
    pages = [write_html(df, tmp_path / "index.html", "10/12/2026 16:30 | bet365", "bet365.es", [], STATE, summary)]
    assert _embedded(pages[0].read_text(encoding="utf-8"), "signals") == summary
    for page in pages:
        scripts = re.findall(r"<script>(.*?)</script>", page.read_text(encoding="utf-8"), re.S)
        assert scripts
        for i, code in enumerate(scripts):
            js = tmp_path / f"{page.stem}{i}.js"
            js.write_text(code, encoding="utf-8")
            subprocess.run(["node", "--check", str(js)], check=True, capture_output=True)
