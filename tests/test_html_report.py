"""Página «Qué apostar»: datos que lleva el informe, las apuestas que enseña por días y en palabras (su JS, ejecutado
con node en hora de Madrid), el botón «Actualizar» (con GitHub de mentira), solo el token guardado del usuario y JS
que compila."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pandas as pd
import pytest

from nbavalue.bets import grade
from nbavalue.html_report import candidates, write_app_files, write_html, write_signals

STATE = {"banca_nominal": 100.0, "banca": 100.0, "kelly": 0.25, "min_stake": 1.0, "max_exposure": 0.25,
         "min_ev": 0.02, "max_odds": 5.0, "min_odds": 1.3, "futbol_min_odds": 2.5, "max_gap": 0.12,
         "generado": "2026-12-10T16:30:00+00:00", "hasta_utc": "2026-12-12T04:30:00+00:00",
         "consulta_antes_h": [1, 3], "repo": "o/r", "workflow": "daily.yml",
         "actualizar": "https://github.com/o/r/actions/workflows/daily.yml"}
C4_FIELDS = {"id", "inicio", "inicio_utc", "partido", "mercado", "seleccion", "cuota", "cuota_otra", "cuota_ref",
             "cuota_ref_otra", "p", "p_ref", "p_casa", "p_push", "p_extra", "EV", "ev_mercado", "veredicto", "categoria",
             "en_plan", "nota", "score", "casa_ref", "ref_fiable", "stake_plan", "liquidacion",
             "fixture_id", "market_id", "outcome_id", "game_id"}
HOME, AWAY = 1, 2


def _pick(pid, nota, stake_plan, kind="moneyline", outcome="1", team=HOME):
    info = {"kind": kind, "period": "game", "ot": True, "line": 0.0, "outcome": outcome, "home": HOME, "away": AWAY,
            "team": team}
    return {"id": pid, "inicio": "10/12 01:30", "inicio_utc": "2026-12-10T00:30:00+00:00", "partido": "BOS @ NYK",
            "mercado": "Winner (incl. overtime)", "seleccion": "Knicks", "cuota": 1.9, "cuota_justa": 1.7,
            "p": 0.55, "p_ref": 0.55, "p_push": 0.0, "p_extra": 0.01, "EV": 0.064, "stake": 2.1,
            "stake_plan": stake_plan, "casa_ref": "pinnacle", "aviso": "",
            "link": "", "nota": nota, "score": 70, "a_favor": "EV alto", "en_contra": "",
            "liquidacion": json.dumps(info), "fixture_id": "id100", "market_id": "111", "outcome_id": "112",
            "game_id": "401700001"}


def _embedded(html: str, script_id: str):
    return json.loads(re.search(rf'<script id="{script_id}" type="application/json">(.*?)</script>', html, re.S)[1])


def _line(pid, sel, market_id, p_casa, veredicto="sin_valor", kind="total", period="game", **kw):
    """Una cuota de hándicap o total: cada línea es un mercado de OddsPapi con sus dos lados."""
    r = _pick(pid, "X", float("nan"), kind=kind, outcome=sel.split()[0])
    info = {**json.loads(r["liquidacion"]), "period": period, "line": float(sel.split()[-1])}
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
    html = write_html(df, tmp_path / "index.html", "10/12/2026 16:30 | bet365", "bet365.es", STATE).read_text(
        encoding="utf-8")
    rows = {r["id"]: r for r in _embedded(html, "data")}
    assert set(rows) == {"aaa111", "bbb222", "ddd444", "ddd445"}
    assert C4_FIELDS <= set(rows["aaa111"])
    assert rows["aaa111"]["categoria"] == "recomendada" and rows["aaa111"]["en_plan"] is True
    assert rows["aaa111"]["stake_plan"] == 3.5
    assert {rows[i]["categoria"] for i in ("bbb222", "ddd444", "ddd445")} == {"sin_valor"}
    assert _embedded(html, "planinfo") == STATE
    assert '"10/12 16:30"' in html and 'BOOK = "bet365"' in html


def test_candidates_keep_main_lines_and_only_the_valuable_alternatives():
    df = pd.DataFrame([
        _line("main_o", "Over 224.5", "300", 0.50),                               # principal (dos lados)
        _line("main_u", "Under 224.5", "300", 0.50),
        _line("alt1", "Under 230.5", "301", 0.40, "sin_validar", ev_mercado=0.05),  # Betfair ve valor
        _line("alt2", "Under 232.5", "302", 0.38, "sin_validar", ev_mercado=0.04),  # mismo lado: se queda alt1
        _line("alt3", "Over 216.5", "303", 0.62, "poca_ventaja", ev_mercado=0.01),
        _line("tt", "Over 112.5", "304", 0.60, "sin_validar", ev_mercado=0.03,
              mercado="Over Under Team 1 (incl. overtime)"),                    # otro mercado: también sale
        _line("alt4", "Over 218.5", "308", 0.60, "poca_ventaja", ev_mercado=0.005),  # lado de alt3, menos: fuera
        _line("bad", "Under 212.5", "305", 0.34),                                  # alternativa sin valor
        _line("q1", "Over 55.5", "306", 0.45, "sin_validar", period="q1", ev_mercado=0.06),  # cuarto: fuera
        _line("long", "Under 240.5", "307", 0.12, "sin_validar", ev_mercado=0.08),  # cuota 7,9: fuera de rango
    ])
    got = candidates(df).set_index("id")["categoria"].to_dict()
    assert got == {"main_o": "sin_valor", "main_u": "sin_valor", "alt1": "mercado", "alt3": "mercado", "tt": "mercado"}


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


# ---------------------------------------------------------------- liquidación del fútbol (bets.grade)
# Goles por id de participante; 2-2 tras ir 2-0 (el local llegó a ir dos goles arriba)
DRAW = {"pts": {"11": 2, "12": 2}, "max_lead": {"11": 2, "12": 0}}


def foot(outcome, **extra):
    info = {"kind": "1x2", "deporte": "futbol", "period": "game", "ot": False, "line": 0.0, "outcome": outcome,
            "home": 11, "away": 12, **extra}
    return info if outcome == "X" else {**info, "team": 11 if outcome == "1" else 12}


@pytest.mark.parametrize("info, game, expected", [
    (foot("1"), DRAW, "perdida"),
    (foot("1", early2=True), DRAW, "ganada"),                           # pago anticipado
    (foot("2", early2=True), DRAW, "perdida"),
    (foot("X"), DRAW, "ganada"),
    (foot("1", early2=True), {"pts": DRAW["pts"]}, None),               # sin el orden de los goles: a mano
    (foot("2"), {"pts": {"11": 1, "12": 3}}, "ganada"),
    (foot("1"), {"pts": {}}, None),
])
def test_python_grades_football(info, game, expected):
    got = grade(info, game)
    assert (got and got[0]) == expected


def test_the_daily_run_puts_the_signals_of_this_report_in_the_page(tmp_path):
    """La ejecución diaria apunta las señales después de escribir la página y luego le pone el resumen nuevo: solo
    cambia ese bloque, aunque un texto lleve «</script>»."""
    df = pd.DataFrame([{**_pick("aaa111", "A", 3.5), "veredicto": "ganadora", "en_plan": True}])
    page = write_html(df, tmp_path / "index.html", "10/12/2026 16:30 | bet365", "bet365.es", STATE, {"total": 1})
    before = page.read_text(encoding="utf-8")
    assert _embedded(before, "signals") == {"total": 1}
    summary = {"total": 2, "banca": {"banca": 101.5, "ultimas": [{"partido": "A </script><b>B"}]}}
    after = write_signals(page, summary).read_text(encoding="utf-8")
    assert _embedded(after, "signals") == summary
    block = r'<script id="signals" type="application/json">.*?</script>'
    assert re.sub(block, "", after, flags=re.DOTALL) == re.sub(block, "", before, flags=re.DOTALL)


# DOM mínimo para ejecutar la página con node: cada elemento guarda lo que se le escribe, y la hora es fija
_DOM = """
const blocks = __BLOCKS__, els = {};
globalThis.document = {getElementById: id => els[id] ??= {textContent: blocks[id] ?? '', innerHTML: '', setAttribute() {},
                                                          focus() {}},
                       addEventListener() {}, querySelectorAll: () => [], hidden: false};
globalThis.addEventListener = () => {};
globalThis.matchMedia = () => ({matches: false});
const T = Date.parse(__NOW__), RealDate = Date;
globalThis.Date = class extends RealDate {
  constructor(...a) { super(...(a.length ? a : [T])); }
  static now() { return T; }
};
"""
_SHOW = ("console.log(JSON.stringify(Object.fromEntries(Object.entries(els).filter(([k]) => !(k in blocks))"
         ".map(([k, e]) => [k, e.innerHTML || e.textContent]))));")
NOW = "2026-12-10T17:00:00Z"               # jueves 10, 18:00 en Madrid: media hora después del informe (STATE)
LATER = "2026-12-11T00:30:00+00:00"        # un partido que a esa hora aún no ha empezado: viernes 11, 1:30


def _render(html: str, now: str, tmp_path: Path, before: str = "", after: str = _SHOW) -> dict[str, str]:
    """Ejecuta el JS de la página con node a la hora `now`, en hora de Madrid: lo que escribe en cada elemento (list,
    notice, rules…). `before` va antes de la página (otros dobles) y `after` después (lo que se enseña)."""
    if shutil.which("node") is None:
        pytest.skip("node no está en el PATH")
    blocks = dict(re.findall(r'<script id="(\w+)" type="application/json">(.*?)</script>', html, re.DOTALL))
    code = "\n".join(re.findall(r"<script>(.*?)</script>", html, re.DOTALL))
    js = tmp_path / "render.js"
    js.write_text(_DOM.replace("__BLOCKS__", json.dumps(blocks)).replace("__NOW__", json.dumps(now)) + before + code
                  + "\n" + after, encoding="utf-8")
    run = subprocess.run(["node", str(js)], capture_output=True, text=True, check=True,
                         env={**os.environ, "TZ": "Europe/Madrid"})
    return json.loads(run.stdout)


def _page(df: pd.DataFrame, tmp_path: Path, state: dict = STATE) -> str:
    return write_html(df, tmp_path / "index.html", "10/12/2026 16:30 | bet365", "bet365.es", state).read_text(
        encoding="utf-8")


def _settle(row: dict, **info) -> dict:
    """La misma apuesta con otra liquidación (`liquidacion`), que es lo que decide cómo se dice en la página."""
    return {**row, "liquidacion": json.dumps({**json.loads(row["liquidacion"]), **info})}


def test_the_page_shows_only_what_the_app_proposes(tmp_path):
    """Solo lo que propone la app (el plan y las pruebas) de partidos sin empezar, por día y hora y la recomendada
    primero: importe con Kelly fraccionado sobre 100 € (las pruebas, el mínimo) y cuota mínima."""
    fut = _settle({**_pick("fff666", "A", 1.0), "deporte": "futbol", "liga": "Bundesliga",
                   "partido": "Hoffenheim – Bayern", "seleccion": "TSG Hoffenheim", "mercado": "Resultado final",
                   "cuota": 3.9, "p": 0.25, "p_ref": 0.25, "p_extra": 0.02, "veredicto": "ganadora", "en_plan": True,
                   "inicio_utc": "2026-12-12T14:30:00+00:00", "cuotas_de": "2026-12-10T01:34:00Z",
                   "fixture_id": "id200", "market_id": "900",
                   "outcome_id": "901", "game_id": "fut:1"},
                  kind="1x2", deporte="futbol", ot=False, early2=True)
    spread = _settle({**_pick("ggg777", "X", float("nan")), "seleccion": "Celtics +4", "mercado": "Handicap",
                      "market_id": "301", "outcome_id": "302", "p_extra": 0.0, "veredicto": "explorar",
                      "en_explorar": True, "explorar_tipo": "alternativa", "ev_mercado": 0.03,
                      "inicio_utc": "2026-12-10T19:30:00+00:00"},
                     kind="spread", outcome="2", team=AWAY, line=4.0)
    df = pd.DataFrame([
        _settle({**_pick("aaa111", "A", 3.5), "veredicto": "ganadora", "en_plan": True, "inicio_utc": LATER,
                 "link": "https://www.bet365.es/#/AC/B18/"}, early20=True),
        {**_pick("ccc333", "B", float("nan")), "seleccion": "Celtics", "outcome_id": "113", "veredicto": "ganadora",
         "inicio_utc": LATER},                                                    # recomendada que no entra en el plan
        _line("bbb222", "Under 220.5", "201", 0.49, "explorar", ev_mercado=0.04, en_explorar=True,
              explorar_tipo="principal", inicio_utc=LATER),
        _line("ddd444", "Over 220.5", "201", 0.51, inicio_utc=LATER),             # sin valor
        {**_pick("eee555", "A", 2.0), "seleccion": "Lakers", "outcome_id": "114", "veredicto": "ganadora",
         "en_plan": True},                                                        # ya ha empezado
        fut,
        spread,
    ])
    page = _render(_page(df, tmp_path), NOW, tmp_path)
    shown = page["list"]
    # Por días (en hora de Madrid), cada uno con cuántas apuestas son y cuánto suman
    assert re.findall(r"<h2>(.*?)</h2><p>(.*?)</p>", shown) == [
        ("Hoy", "jueves, 10 de diciembre · 1 apuesta · 1,00\u00a0€"),
        ("Mañana", "viernes, 11 de diciembre · 2 apuestas · 2,78\u00a0€"),
        ("Sábado", "12 de diciembre · 1 apuesta · 1,00\u00a0€")]
    # Qué se apuesta y qué tiene que pasar para cobrar, como lo liquida bets.grade
    assert re.findall(r'<p class="sel">(.*?)</p>', shown) == ["Celtics +4", "Gana Knicks", "Menos de 220,5 puntos",
                                                              "Gana TSG Hoffenheim"]
    assert re.findall(r'<p class="how">(.*?)</p>', shown) == [
        "Ganas si Celtics gana o pierde por 3 o menos, prórroga incluida; si pierde por 4, se devuelve.",
        "Ganas si gana Knicks, prórroga incluida, o si llega a ir 20 puntos por delante (oferta +20).",
        "Ganas si entre los dos equipos anotan 220 puntos o menos, prórroga incluida.",
        "Ganas si gana TSG Hoffenheim o, con el pago anticipado, si llega a ir 2 goles por delante."]
    assert re.findall(r'<article class="bet (\w+)">', shown) == ["test", "win", "test", "win"]
    assert "20:30 · NBA · en 3 h" in shown and "15:30 · Bundesliga</span>" in shown     # hora, liga y cuánto falta
    # Knicks: cobra con 0,55 + 0,01 de la oferta; Kelly completo 7,1 % × 0,25 × 100 € = 1,78 €; mínima (1 + 2 %) / 0,56
    stakes = re.findall(r'<p class="stake">Apuesta <b>(.*?)</b></p>', shown)
    assert stakes == ["1,00\u00a0€", "1,78\u00a0€", "1,00\u00a0€", "1,00\u00a0€"]        # el € no se separa del número
    assert re.findall(r'<p class="meta cond">(.*?)</p>', shown) == [
        "Solo si bet365 paga 1,86 o más.", "Solo si bet365 paga 1,83 o más.", "Solo si bet365 paga 1,86 o más.",
        "Solo si bet365 paga 3,78 o más y el partido muestra «Pago anticipado»."]       # Kelly < mínimo: el mínimo
    assert 'href="https://www.bet365.es/#/AC/B18/"' in shown
    # Las cuotas del fútbol son de una vez al día: la apuesta dice de cuándo son si tienen más de 3 h (las de la NBA,
    # las de la página, las avisa el aviso general)
    assert re.findall(r'<p class="warn">.*?<span>(.*?)</span></p>', shown) == [
        "Cuota vista hace 15 h (jue 10, 02:34): puede haber cambiado."]
    assert page["reach"] == "Alcance: partidos hasta el sábado 12 a las 05:30."
    assert "Kelly fraccionado (×0,25)" in page["rules"] and page["notice"] == ""


def test_the_minimum_odds_keep_the_rules_floors(tmp_path):
    """La cuota mínima no baja de la mínima de las reglas (1,30) ni, en las recomendadas del fútbol, de la suya (2,50:
    por debajo solo serían de prueba); los importes van con la banca de planInfo."""
    fut = {**_pick("fff666", "A", 1.0), "deporte": "futbol", "partido": "Hoffenheim – Bayern", "mercado": "Resultado final",
           "seleccion": "TSG Hoffenheim", "cuota": 2.6, "p": 0.40, "p_extra": 0.02, "veredicto": "ganadora",
           "en_plan": True, "inicio_utc": "2026-12-11T14:30:00+00:00", "fixture_id": "id200", "market_id": "900",
           "outcome_id": "901", "game_id": "fut:1"}
    df = pd.DataFrame([
        {**_pick("aaa111", "A", 3.5), "cuota": 1.32, "p": 0.80, "p_extra": 0.0, "veredicto": "ganadora",
         "en_plan": True, "inicio_utc": LATER},                         # por EV bastaría 1,28
        fut,                                                             # por EV bastaría 2,43
        {**fut, "id": "fff667", "outcome_id": "902", "seleccion": "Bayern", "cuota": 2.3, "p": 0.47, "p_extra": 0.0,
         "veredicto": "explorar", "en_plan": False, "en_explorar": True},  # de prueba: solo la del EV
    ])
    page = _render(_page(df, tmp_path, {**STATE, "banca": 200.0}), NOW, tmp_path)
    assert re.findall(r'<p class="meta cond">(.*?)</p>', page["list"]) == [
        "Solo si bet365 paga 1,30 o más.", "Solo si bet365 paga 2,50 o más y el partido muestra «Pago anticipado».",
        "Solo si bet365 paga 2,18 o más."]
    # Kelly completo (0,8 × 0,32 − 0,2) / 0,32 = 17,5 % × 0,25 × 200 €
    assert re.findall(r'<p class="stake">Apuesta <b>(.*?)</b></p>', page["list"])[0] == "8,75\u00a0€"
    assert page["rules"].startswith("Importes para una banca de 200 €")


def _score(home: int, away: int, regulation: tuple[int, int] | None = None) -> dict:
    """Un marcador para bets.grade: final y, si hubo prórroga, cómo acabó el tiempo reglamentario."""
    rh, ra = regulation or (home, away)
    return {"pts": {HOME: home, AWAY: away}, "quarters": {HOME: [rh, 0, 0, 0], AWAY: [ra, 0, 0, 0]},
            "overtime": {HOME: home - rh, AWAY: away - ra}}


# (selección, liquidación, frase de la página, marcadores con lo que dice bets.grade de cada uno)
HOW = [
    ("Knicks -9.5", {"kind": "spread", "line": -9.5}, "Ganas si Knicks gana por 10 o más, prórroga incluida.",
     [(_score(110, 100), "ganada"), (_score(109, 100), "perdida")]),
    ("Knicks -9", {"kind": "spread", "line": -9.0},
     "Ganas si Knicks gana por 10 o más, prórroga incluida; si gana por 9, se devuelve.",
     [(_score(110, 100), "ganada"), (_score(109, 100), "devuelta")]),
    ("Knicks +0.5", {"kind": "spread", "line": 0.5, "ot": False}, "Ganas si Knicks gana o empata, sin contar la prórroga.",
     [(_score(100, 108, regulation=(100, 100)), "ganada"), (_score(99, 100), "perdida")]),
    ("Knicks +1", {"kind": "spread", "line": 1.0}, "Ganas si Knicks gana, prórroga incluida; si pierde por 1, se devuelve.",
     [(_score(101, 100), "ganada"), (_score(99, 100), "devuelta")]),
    ("Knicks +6.5", {"kind": "spread", "line": 6.5}, "Ganas si Knicks gana o pierde por 6 o menos, prórroga incluida.",
     [(_score(94, 100), "ganada"), (_score(93, 100), "perdida")]),
    ("Over 215", {"kind": "total", "line": 215.0, "outcome": "Over"},
     "Ganas si entre los dos equipos anotan 216 puntos o más, prórroga incluida; con 215, se devuelve.",
     [(_score(109, 107), "ganada"), (_score(108, 107), "devuelta")]),
    ("Knicks Under 116.5", {"kind": "team_total", "line": 116.5, "outcome": "Under", "ot": False},
     "Ganas si Knicks anota 116 puntos o menos, sin contar la prórroga.",
     [(_score(125, 120, regulation=(116, 116)), "ganada"), (_score(117, 100), "perdida")]),
    ("Knicks", {"kind": "moneyline", "ot": False}, "Ganas si gana Knicks, sin contar la prórroga; si empatan, se devuelve.",
     [(_score(105, 100, regulation=(100, 100)), "devuelta")]),
    ("Empate", {"kind": "1x2", "deporte": "futbol", "outcome": "X", "ot": False}, "Ganas si el partido acaba en empate.",
     [({"pts": {HOME: 1, AWAY: 1}}, "ganada")]),
]


def test_the_page_says_how_each_line_is_won(tmp_path):
    """Las frases «Ganas si…» dicen lo mismo que bets.grade al liquidar: líneas enteras con devolución y medias sin
    ella, si cuenta la prórroga, los puntos de un equipo y el empate del fútbol. De la 1.ª parte (que la app no
    propone) no hay frase antes que una equivocada."""
    rows = []
    for k, (sel, info, _, scores) in enumerate(HOW):
        row = _settle({**_pick(f"h{k:05d}", "X", float("nan")), "seleccion": sel, "market_id": f"m{k}",
                       "outcome_id": f"o{k}", "veredicto": "explorar", "en_explorar": True,
                       "inicio_utc": f"2026-12-11T00:{k:02d}:00+00:00"}, **{"outcome": "1", "ot": True, **info})
        for game, state in scores:
            assert grade(json.loads(row["liquidacion"]), game)[0] == state, (sel, game)
        rows.append(row)
    rows.append(_settle({**_pick("h1half", "X", float("nan")), "seleccion": "Knicks", "market_id": "mh",
                         "outcome_id": "oh", "veredicto": "explorar", "en_explorar": True,
                         "inicio_utc": "2026-12-11T00:59:00+00:00"}, period="h1"))
    shown = _render(_page(pd.DataFrame(rows), tmp_path), NOW, tmp_path)["list"]
    assert re.findall(r'<p class="how">(.*?)</p>', shown) == [how for _, _, how, _ in HOW]
    assert len(re.findall(r"<article ", shown)) == len(HOW) + 1


def test_the_page_says_why_there_is_nothing_to_bet(tmp_path):
    gone = pd.DataFrame([{**_pick("aaa111", "A", 3.5), "veredicto": "ganadora", "en_plan": True}])  # empezó a las 0:30
    page = _render(_page(gone, tmp_path), NOW, tmp_path)
    assert "Ahora no hay ninguna apuesta" in page["list"] and "La única de este informe ya ha empezado." in page["list"]
    assert "Las cuotas se vuelven a mirar entre 1 y 3 h antes de cada partido." in page["list"]
    assert page["when"] == "Actualizado 10/12 16:30 · las cuotas se miran entre 1 y 3 h antes de cada partido"
    none = pd.DataFrame([{**_pick("bbb222", "X", float("nan")), "veredicto": "sin_valor", "inicio_utc": LATER}])
    assert "Ninguna cuota cumple las reglas ahora mismo." in _render(_page(none, tmp_path), NOW, tmp_path)["list"]


def test_the_page_warns_when_the_odds_are_old(tmp_path):
    """Pasadas 3 h avisa y ofrece actualizar, haya apuestas o no; «ahora mismo» solo con la página reciente."""
    df = pd.DataFrame([{**_pick("aaa111", "A", 3.5), "veredicto": "ganadora", "en_plan": True, "inicio_utc": LATER}])
    html = _page(df, tmp_path)
    assert _render(html, "2026-12-10T18:00:00Z", tmp_path)["notice"] == ""         # hora y media: aún valen
    old = _render(html, "2026-12-10T20:45:00Z", tmp_path)["notice"]
    assert "Las cuotas son de hace 4 h y pueden haber cambiado: antes de apostar" in old
    assert "data-upd>Actualizar ahora</button>" in old
    none = pd.DataFrame([{**_pick("bbb222", "X", float("nan")), "veredicto": "sin_valor", "inicio_utc": LATER}])
    page = _render(_page(none, tmp_path), "2026-12-11T16:30:00Z", tmp_path)       # un día después, sin apuestas
    assert "Las cuotas son de hace 24 h y pueden haber cambiado." in page["notice"] and "data-upd" in page["notice"]
    assert "ahora mismo" not in page["list"] and "Ninguna cuota de este informe cumple las reglas." in page["list"]


# GitHub de mentira para el botón «Actualizar»: almacenamiento en memoria, fetch que contesta por orden y apunta cada
# llamada (status 0: sin conexión), esperas sin espera y recarga apuntada; al acabar, lo que ha pasado
_GITHUB = """
const calls = [], replies = __REPLIES__, mem = __MEM__;
for (const [area, m] of Object.entries(mem))
  globalThis[area] = {getItem: k => m[k] ?? null, setItem: (k, v) => { m[k] = String(v); }, removeItem: k => { delete m[k]; }};
globalThis.fetch = async (url, opt = {}) => {
  calls.push({method: opt.method || 'GET', url, auth: opt.headers?.Authorization ?? null, body: opt.body ?? null});
  const [status, body] = replies.shift();
  if (!status) throw new TypeError('Failed to fetch');
  return {status, ok: status >= 200 && status < 300, json: async () => body, text: async () => body};
};
globalThis.setTimeout = f => f();
let reloaded = false;
globalThis.location = {reload() { reloaded = true; }};
process.on('exit', () => console.log(JSON.stringify({calls, mem, reloaded, left: replies.length,
  status: $("updstatus").innerHTML, form: $("updform").innerHTML, busy: Boolean($("upd").disabled)})));
"""
API = "https://api.github.com/repos/o/r/actions/workflows/daily.yml"
RUNS = API + "/runs?event=workflow_dispatch&per_page=1"
TOKEN = {"localStorage": {"nbavalue.gh": "github_pat_x"}, "sessionStorage": {}}


def _github(tmp_path: Path, replies: list, mem: dict, click: bool = True) -> dict:
    html = _page(pd.DataFrame([_pick("aaa111", "A", 3.5)]), tmp_path)
    fake = _GITHUB.replace("__REPLIES__", json.dumps(replies)).replace("__MEM__", json.dumps(mem))
    return _render(html, NOW, tmp_path, fake, "els.upd.onclick();" if click else "")


def _published(generado: str) -> str:
    return f'<html><script id="planinfo" type="application/json">{{"generado": "{generado}"}}</script></html>'


def test_the_update_button_runs_the_workflow_and_reloads_the_new_page(tmp_path):
    """Lanza daily.yml con el token del navegador, espera a su ejecución (no a la manual de antes) y a que GitHub
    Pages publique una página más nueva, y recarga."""
    old_run = {"id": 5, "status": "completed", "conclusion": "success"}
    got = _github(tmp_path, [
        [200, {"workflow_runs": [old_run]}], [204, None],
        [200, {"workflow_runs": [old_run]}],                                  # la nueva aún no aparece
        [200, {"workflow_runs": [{"id": 6, "status": "in_progress"}]}],
        [200, {"workflow_runs": [{"id": 6, "status": "completed", "conclusion": "success"}]}],
        [200, _published(STATE["generado"])],                                 # Pages aún no la ha publicado
        [200, _published("2026-12-10T17:04:00+00:00")]], TOKEN)
    assert [(c["method"], c["url"]) for c in got["calls"]] == [
        ("GET", RUNS), ("POST", API + "/dispatches"), ("GET", RUNS), ("GET", RUNS), ("GET", RUNS),
        ("GET", "index.html"), ("GET", "index.html")]
    assert {c["auth"] for c in got["calls"][:5]} == {"Bearer github_pat_x"}
    assert json.loads(got["calls"][1]["body"]) == {"ref": "main"}
    assert got["reloaded"] and got["left"] == 0 and got["mem"]["sessionStorage"] == {}


def test_the_update_resumes_after_leaving_the_page(tmp_path):
    """La actualización en curso sigue al volver (sessionStorage), aunque se haya olvidado el token."""
    desde = int(pd.Timestamp(NOW).timestamp() * 1000) - 2 * 60_000            # lanzada hace 2 min
    running = {"fase": "run", "prev": 5, "desde": desde, "gen": STATE["generado"]}
    got = _github(tmp_path, [[200, {"workflow_runs": [{"id": 6, "status": "completed", "conclusion": "success"}]}],
                             [200, _published("2026-12-10T17:04:00+00:00")]],
                  {"localStorage": {}, "sessionStorage": {"nbavalue.upd": json.dumps(running)}}, click=False)
    assert [c["auth"] for c in got["calls"]] == [None, None] and got["reloaded"] and got["left"] == 0


@pytest.mark.parametrize("replies, says, token_kept", [
    ([[401, {"message": "Bad credentials"}]], "GitHub no acepta el token (error 401)", False),
    ([[200, {"workflow_runs": []}], [403, {"message": "Resource not accessible"}]],
     "GitHub no acepta el token (error 403)", False),
    ([[200, {"workflow_runs": []}], [422, {"message": "No ref found"}]],
     'GitHub no ha lanzado la actualización (error 422). <a href="https://github.com/o/r/actions/workflows/daily.yml"',
     True),
    ([[0, None]], "No se ha podido contactar con GitHub", True),
    ([[200, {"workflow_runs": []}], [204, None],
      [200, {"workflow_runs": [{"id": 7, "status": "completed", "conclusion": "failure",
                                "html_url": "https://github.com/o/r/actions/runs/7"}]}]],
     'La actualización ha fallado en GitHub. <a href="https://github.com/o/r/actions/runs/7"', True),
])
def test_the_update_button_explains_what_went_wrong(tmp_path, replies, says, token_kept):
    """Token rechazado (se borra), error de GitHub o sin conexión (con el enlace a Actions) y ejecución fallida (con
    su enlace): el botón vuelve a estar disponible y no queda nada en curso."""
    got = _github(tmp_path, replies, TOKEN)
    assert says in got["status"] and not got["busy"] and got["left"] == 0 and got["mem"]["sessionStorage"] == {}
    assert ("nbavalue.gh" in got["mem"]["localStorage"]) == token_kept


def test_the_update_button_asks_for_the_token_first(tmp_path):
    got = _github(tmp_path, [], {"localStorage": {}, "sessionStorage": {}})
    assert got["calls"] == [] and 'id="tokenform"' in got["form"] and 'type="password"' in got["form"]
    assert 'href="https://github.com/settings/personal-access-tokens/new"' in got["form"]


def test_the_page_starts_simple_and_keeps_nothing_of_the_user_but_the_token(tmp_path):
    """Lo más sencillo: ni registro de apuestas en el navegador ni filtros, análisis o resumen de la app; del usuario
    solo se guarda el token de GitHub del botón «Actualizar». Los datos del informe siguen en la página."""
    html = _page(pd.DataFrame([{**_pick("aaa111", "A", 3.5), "veredicto": "ganadora", "en_plan": True}]), tmp_path)
    ui = re.sub(r'<script id="\w+" type="application/json">.*?</script>', "", html, flags=re.DOTALL)
    for gone in ("localStorage.", "Ya la he apostado", "Mis apuestas", "apuestas.html", 'id="filters"', "Aceptable",
                 "Por qué", "appbank", "Cómo va la app"):
        assert gone not in ui
    assert {key for area, key in re.findall(r"kept\('(\w+)', (\w+)", ui) if area == "localStorage"} == {"GH_KEY"}
    assert "GH_KEY = 'nbavalue.gh'" in ui
    assert {"data", "planinfo", "signals"} <= set(re.findall(r'<script id="(\w+)"', html)) and 'id="cards"' not in html


def test_app_files_send_the_old_bets_page_to_the_main_page(tmp_path):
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
    pages = [write_html(df, tmp_path / "index.html", "10/12/2026 16:30 | bet365", "bet365.es", STATE, summary)]
    assert _embedded(pages[0].read_text(encoding="utf-8"), "signals") == summary
    for page in pages:
        scripts = re.findall(r"<script>(.*?)</script>", page.read_text(encoding="utf-8"), re.S)
        assert scripts
        for i, code in enumerate(scripts):
            js = tmp_path / f"{page.stem}{i}.js"
            js.write_text(code, encoding="utf-8")
            subprocess.run(["node", "--check", str(js)], check=True, capture_output=True)
