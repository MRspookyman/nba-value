"""Registro de señales: qué se apunta, cómo se mide el CLV al cierre y el resumen «Qué funciona»."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pandas as pd
import pytest

from nbavalue import signals
from nbavalue.futbol_diario import offer_extra
from nbavalue.selection import Rules, signal_type

RULES = Rules(min_ev=0.03, max_odds=5.0, kelly_fraction=0.5, min_stake=0.10, max_picks=10, max_exposure=0.25)
NOW = pd.Timestamp("2026-12-11T17:20:00Z")
TIP = "2026-12-12T00:30:00+00:00"


def row(rid="w", kind="moneyline", period="game", cuota=2.60, p_ref=0.40, p_casa=0.37, main=False, **kw):
    """Una cuota del informe ya evaluada (grade_frame): por defecto, Ganador con +4 % según Betfair."""
    base = {"id": rid, "partido": "CHI @ ORL", "mercado": "Winner (incl. overtime)", "seleccion": "Chicago Bulls",
            "cuota": cuota, "p": p_ref, "p_modelo": p_ref, "p_ref": p_ref, "p_casa": p_casa, "p_push": 0.0,
            "p_extra": 0.0, "casa_ref": "betfair-ex", "ref_fiable": "sharp",
            "liquidacion": json.dumps({"kind": kind, "period": period}), "linea_principal": main,
            "fixture_id": "f1", "market_id": f"m-{rid}", "outcome_id": f"o-{rid}", "inicio_utc": TIP,
            "veredicto": "ganadora", "en_plan": False, "en_explorar": False}
    return {**base, **kw}


@pytest.mark.parametrize("kw, expected", [
    ({}, ("ganador", 0.04)),
    ({"p_ref": 0.392}, ("ganador", 0.0192)),                       # +1,9 %: señal (prueba del Ganador)
    ({"p_ref": 0.385}, None),                                       # +0,1 %: no llega al 1 %
    ({"kind": "total", "main": True}, ("principal", 0.04)),
    ({"kind": "spread"}, ("alternativa", 0.04)),
    ({"kind": "team_total"}, None),                                 # puntos de un equipo: no
    ({"period": "q1"}, None),                                       # cuartos: no
    ({"cuota": 6.0, "p_ref": 0.20, "p_casa": 0.16}, None),          # cuota fuera de rango
    ({"p_casa": 0.25}, None),                                       # Betfair y bet365 a 15 puntos
    ({"casa_ref": "kalshi"}, None),                                 # sin Betfair
    ({"kind": "1x2", "deporte": "futbol", "p_extra": 0.01}, ("futbol", 0.066)),  # fútbol: 1 o 2 con el pago anticipado
    ({"kind": "1x2", "deporte": "futbol", "p_ref": 0.392, "p_extra": 0.01}, ("futbol", 0.0452)),
    ({"kind": "1x2", "deporte": "futbol"}, None),                   # sin el pago anticipado (o el empate): no
    ({"kind": "1x2"}, None),                                        # 1X2 de baloncesto (sin prórroga): no
])
def test_signal_type(kw, expected):
    got = signal_type(pd.Series(row(**kw)), RULES)
    assert got == (None if expected is None else (expected[0], pytest.approx(expected[1], abs=1e-4)))


def test_record_logs_signals_of_games_not_started_and_updates_later_sightings():
    df = pd.DataFrame([
        row("w", en_plan=True),
        row("t", kind="total", main=True, seleccion="Under 215.5", veredicto="explorar"),
        row("late", inicio_utc="2026-12-11T17:00:00+00:00"),           # ya ha empezado: no
        row("none", p_ref=0.36, veredicto="sin_valor"),                 # Betfair no ve valor: no
    ])
    log = {"senales": []}
    assert signals.record(log, df, NOW, RULES) == 2
    by = {e["clave"]: e for e in log["senales"]}
    w, t = by["f1|m-w|o-w"], by["f1|m-t|o-t"]
    assert (w["tipo"], w["ev"], w["propuesta"], w["vistas"]) == ("ganador", 0.04, True, 1)
    assert (t["tipo"], t["kind"], t["propuesta"]) == ("principal", "total", False)
    assert w["visto"] == "2026-12-11T17:20:00Z" and w["inicio"] == "2026-12-12T00:30:00Z"
    assert "p_push" not in w and "p_extra" not in w                     # los ceros no se guardan
    assert (w["regla"], w["cuota_regla"], w["visto_regla"]) == (True, 2.60, "2026-12-11T17:20:00Z")
    assert t["regla"] is False and "cuota_regla" not in t
    assert "bf_margen" not in w and "bf_dinero" not in w                # sin precios de Betfair, nada
    log2 = {"senales": []}
    signals.record(log2, pd.DataFrame([row("m", cuota_ref=2.5, cuota_ref_otra=1.66, bf_dinero=412.5)]), NOW, RULES)
    assert log2["senales"][0]["bf_margen"] == round(1 / 2.5 + 1 / 1.66 - 1, 4)
    assert log2["senales"][0]["bf_dinero"] == 412.5

    later = pd.DataFrame([row("w", cuota=2.65), row("t", kind="total", main=True, cuota=2.50)])  # t: ya sin valor
    assert signals.record(log, later, NOW + pd.Timedelta(hours=5), RULES) == 0
    by = {e["clave"]: e for e in log["senales"]}
    w, t = by["f1|m-w|o-w"], by["f1|m-t|o-t"]
    assert (w["cuota"], w["cuota_ult"], w["ev_ult"], w["vistas"]) == (2.60, 2.65, 0.06, 2)   # vale la primera
    assert w["propuesta"] is True and w["visto_ult"] == "2026-12-11T22:20:00Z"
    assert t["vistas"] == 1 and "cuota_ult" not in t
    assert signals.record(log, None, NOW, RULES) == 0


def _entry(key, ev=0.04, cuota=2.60, inicio="2026-12-12T00:30:00Z", tipo="ganador", kind="moneyline", **kw):
    """Una señal apuntada; con `clv`, su probabilidad de cierre (sin empate ni oferta) y, si no se dice, vista como
    ganadora con ventaja desde el mínimo (señal de antes del campo `regla`)."""
    if "clv" in kw and "p_cierre" not in kw:
        kw["p_cierre"] = (1 + kw["clv"]) / cuota
    kw.setdefault("veredicto", "ganadora" if ev >= 0.03 else "explorar")
    return {"clave": key, "tipo": tipo, "kind": kind, "cuota": cuota, "ev": ev, "inicio": inicio,
            "visto": "2026-12-11T17:20:00Z", **kw}


def test_settle_measures_clv_against_the_closing_price_without_margin():
    log = {"senales": [
        _entry("f1|m1|a"),                                          # cierre 2,40 / 1,60
        _entry("f1|m2|o", ev=0.02, cuota=1.95, p_push=0.05, tipo="principal", kind="total"),
        _entry("f2|m1|a"),                                          # sin cierre todavía
        _entry("f3|m1|a", inicio="2026-12-05T00:30:00Z"),           # sin cierre en 5 días: se deja
        _entry("f4|m1|a", inicio="2026-07-01T00:30:00Z"),           # de hace más de 4 meses: se borra
        _entry("f5|m1|a", inicio="2026-12-12T15:00:00Z"),           # aún no ha terminado
    ]}
    cierre = {"f1|m1|a": 2.40, "f1|m1|b": 1.60, "f1|m2|o": 2.0, "f1|m2|u": 1.80, "f5|m1|a": 2.0, "f5|m1|b": 1.8}
    assert signals.settle(log, cierre, pd.Timestamp("2026-12-12T17:20:00Z")) == 2
    by = {e["clave"]: e for e in log["senales"]}
    p = (1 / 2.40) / (1 / 2.40 + 1 / 1.60)                          # 40 %
    assert by["f1|m1|a"]["p_cierre"] == pytest.approx(p, abs=1e-4)
    assert by["f1|m1|a"]["clv"] == pytest.approx(p * 2.60 - 1, abs=1e-4)          # +4 %
    q = (1 / 2.0) / (1 / 2.0 + 1 / 1.80)
    assert by["f1|m2|o"]["clv"] == pytest.approx(q * 0.95 * 1.95 + 0.05 - 1, abs=1e-4)   # con el empate exacto
    assert "clv" not in by["f2|m1|a"] and not by["f2|m1|a"].get("sin_cierre")
    assert by["f3|m1|a"]["sin_cierre"] is True
    assert "f4|m1|a" not in by and "clv" not in by["f5|m1|a"]


def _ml(team, home=10, away=20, outcome="1", **kw):
    return json.dumps({"kind": "moneyline", "period": "game", "ot": True, "line": 0.0, "outcome": outcome,
                       "home": home, "away": away, "team": team, **kw})


def test_the_app_bets_what_the_page_proposes_with_a_stake_on_100_euros():
    df = pd.DataFrame([
        row("w", en_plan=True, liquidacion=_ml(10), game_id="g1"),                  # +4 % a 2,60: medio Kelly
        row("t", kind="total", main=True, veredicto="explorar", en_explorar=True, game_id="g1",
            liquidacion=json.dumps({"kind": "total", "period": "game", "ot": True, "line": 215.5,
                                    "outcome": "Over", "home": 10, "away": 20})),     # de prueba: el mínimo
        row("n", game_id="g1", liquidacion=_ml(20, outcome="2")),                     # no la propone: nada
    ])
    log = {"senales": []}
    assert signals.record(log, df, NOW, RULES) == 3
    by = {e["clave"].split("|")[1]: e for e in log["senales"]}
    w, t = by["m-w"]["apuesta"], by["m-t"]["apuesta"]
    # Kelly completo (0,40 × 1,60 − 0,60) / 1,60 = 2,5 % de la banca; la mitad, 1,25 € de cada 100
    assert (w["categoria"], w["stake"], w["cuota"], w["ev"], w["estado"]) == ("recomendada", 1.25, 2.6, 0.04,
                                                                             "pendiente")
    assert (t["categoria"], t["stake"], t["game_id"]) == ("explorar", 0.10, "g1")
    assert w["propuesta"] == "2026-12-11T17:20:00Z" and json.loads(w["liquidacion"])["team"] == 10
    assert "apuesta" not in by["m-n"]
    # Más tarde: la de prueba pasa a recomendada (se apunta de nuevo, con su cuota) y la recomendada solo sale de
    # prueba (se queda como estaba)
    later = NOW + pd.Timedelta(hours=5)
    signals.record(log, pd.DataFrame([
        row("w", en_explorar=True, cuota=2.70, liquidacion=_ml(10), game_id="g1"),
        row("t", kind="total", main=True, en_plan=True, cuota=2.0, p_ref=0.53, p_casa=0.50, game_id="g1",
            liquidacion=by["m-t"]["apuesta"]["liquidacion"]),
    ]), later, RULES)
    w, t = by["m-w"]["apuesta"], by["m-t"]["apuesta"]
    assert (w["categoria"], w["cuota"], w["propuesta"]) == ("recomendada", 2.6, "2026-12-11T17:20:00Z")
    assert (t["categoria"], t["cuota"], t["propuesta"]) == ("recomendada", 2.0, "2026-12-11T22:20:00Z")
    assert t["stake"] == round(0.5 * (0.53 * 1.0 - 0.47) / 1.0 * 100, 2)              # 3 € de cada 100


def _bet(cat, cuota, stake, liq, game, ev=0.04, estado="pendiente"):
    return {"categoria": cat, "cuota": cuota, "stake": stake, "ev": ev, "liquidacion": liq, "game_id": game,
            "propuesta": "2026-12-10T17:20:00Z", "estado": estado}


def test_the_app_bets_are_settled_with_the_results_and_summarized():
    fut = json.dumps({"kind": "1x2", "deporte": "futbol", "period": "game", "ot": False, "line": 0.0, "outcome": "2",
                      "home": 44, "away": 34, "team": 34, "early2": True})
    over = json.dumps({"kind": "total", "period": "game", "ot": True, "line": 215.5, "outcome": "Over",
                       "home": 10, "away": 20})
    log = {"senales": [
        _entry("g1|m1|a", inicio="2026-12-10T00:00:00Z", p_cierre=0.42,
               apuesta=_bet("recomendada", 2.6, 1.25, _ml(10), "g1")),                      # gana: +2,00
        _entry("g1|m2|o", inicio="2026-12-10T00:00:01Z", apuesta=_bet("explorar", 2.0, 0.10, over, "g1", ev=0.05)),
        _entry("g2|m1|a", inicio="2026-12-10T03:00:00Z",                                     # pierde, pero +22
               apuesta=_bet("recomendada", 3.0, 0.80, _ml(30, home=30, away=40, early20=True), "g2", ev=0.03)),
        _entry("f9|m1|2", inicio="2026-12-10T20:00:00Z",                                     # 1-1, pero +2
               apuesta=_bet("recomendada", 3.8, 0.70, fut, "fut:f9", ev=0.031)),
        _entry("g3|m1|a", inicio="2026-12-12T15:00:00Z", apuesta=_bet("recomendada", 2.5, 0.50, _ml(10), "g3")),
        _entry("g4|m1|a", inicio="2026-12-01T00:00:00Z", apuesta=_bet("recomendada", 2.5, 0.50, _ml(10), "g4")),
    ]}
    partidos = {
        "g1": {"inicio_utc": "2026-12-10T00:00:00+00:00", "pts": {"10": 110, "20": 100},
               "quarters": {"10": [25, 25, 30, 30], "20": [25, 25, 25, 25]}, "overtime": {"10": 0, "20": 0},
               "max_lead": {"10": 15, "20": 3}},
        "g2": {"inicio_utc": "2026-12-10T03:00:00+00:00", "pts": {"30": 100, "40": 105},
               "quarters": {"30": [30, 30, 20, 20], "40": [20, 20, 30, 35]}, "overtime": {"30": 0, "40": 0},
               "max_lead": {"30": 22, "40": 6}},
        "fut:f9": {"inicio_utc": "2026-12-10T20:00:00+00:00", "deporte": "futbol", "pts": {"44": 1, "34": 1},
                   "max_lead": {"44": 0, "34": 2}},
    }
    signals.settle(log, {}, pd.Timestamp("2026-12-12T17:20:00Z"), partidos)
    b = [e["apuesta"] for e in log["senales"]]
    assert [x["estado"] for x in b] == ["ganada", "perdida", "ganada", "ganada", "pendiente", "sin_resultado"]
    assert [x.get("beneficio") for x in b] == [2.0, -0.10, 1.6, 1.96, None, None]
    assert "oferta +20" in b[2]["detalle"] and "pago anticipado" in b[3]["detalle"]

    bank = signals.bank(log)
    t = bank["total"]
    assert bank["banca"] == 105.46 and bank["banca_inicial"] == 100.0
    assert (t["apuestas"], t["liquidadas"], t["ganadas"], t["perdidas"], t["pendientes"]) == (6, 4, 3, 1, 1)
    assert (t["apostado"], t["beneficio"], t["en_juego"]) == (2.85, 5.46, 0.5)
    assert t["yield"] == round(5.46 / 2.85, 4) and t["acierto"] == 0.75 and t["cuota_media"] == 2.85
    assert t["clv"] == round(0.42 * 2.6 - 1, 4) and t["esperado"] == 0.1
    assert t["caida"] == round(0.10 / 102.0, 4)                         # +2,00 y luego −0,10
    assert bank["recomendada"]["liquidadas"] == 3 and bank["explorar"]["yield"] == -1.0
    assert len(bank["ultimas"]) == 6 and bank["ultimas"][0]["inicio"] == "2026-12-12T15:00:00Z"  # reciente, primero
    assert bank["desde"] == "2026-12-10T17:20:00Z"


def test_a_loss_whose_offer_cannot_be_checked_counts_as_lost_not_as_missing():
    """Sin jugada a jugada (o sin el orden de los goles) no se sabe si la oferta pagó: solo pasa con apuestas que
    han perdido. Si a los 5 días sigue sin saberse, se cuenta perdida; sacarla de los totales inflaría el yield."""
    log = {"senales": [_entry("g2|m1|a", inicio="2026-12-10T03:00:00Z",
                              apuesta=_bet("recomendada", 3.0, 0.80, _ml(30, home=30, away=40, early20=True), "g2"))]}
    partidos = {"g2": {"inicio_utc": "2026-12-10T03:00:00+00:00", "pts": {"30": 100, "40": 105},
                       "quarters": {"30": [30, 30, 20, 20], "40": [20, 20, 30, 35]}, "overtime": {"30": 0, "40": 0},
                       "max_lead_aprox": {"30": 20 - 1, "40": 6}}}         # al final de cada cuarto, +19 como mucho
    signals.settle(log, {}, pd.Timestamp("2026-12-12T17:20:00Z"), partidos)
    assert log["senales"][0]["apuesta"]["estado"] == "pendiente"              # aún puede llegar la jugada a jugada
    signals.settle(log, {}, pd.Timestamp("2026-12-10T03:00:00Z") + signals.GIVE_UP + pd.Timedelta(hours=1), partidos)
    b = log["senales"][0]["apuesta"]
    assert (b["estado"], b["beneficio"]) == ("perdida", -0.80) and "sin datos para comprobar la oferta" in b["detalle"]


def test_each_review_is_decided_once_even_if_old_signals_leave_the_window():
    done = {}
    losing = [-0.10, -0.12] * 10                                              # 20 partidos que pierden con claridad
    assert signals._state(losing, done) == "no_funciona" and done == {"20": "no_funciona"}
    # 120 días después las primeras ya no están: con otros 20 «primeros» la revisión de 20 no se vuelve a hacer
    assert signals._state([0.05, 0.06] * 10, done) == "no_funciona"
    assert signals._state([0.05, 0.06] * 10) == "midiendo"


def test_the_nba_games_waiting_for_their_close_are_asked_by_id():
    log = {"senales": [
        _entry("f1|m1|a", inicio="2026-12-12T00:30:00Z"),                     # terminado, sin cierre: se pide
        _entry("f1|m2|o", inicio="2026-12-12T00:30:00Z", tipo="principal"),   # el mismo partido
        _entry("f2|m1|a", inicio="2026-12-12T00:30:00Z", clv=0.02),           # ya tiene cierre
        _entry("f3|m1|a", inicio="2026-12-12T00:30:00Z", sin_cierre=True),    # ya no llegará
        _entry("f4|101|101", inicio="2026-12-11T20:00:00Z", tipo="futbol"),   # fútbol: por futbol_diario
        _entry("f5|m1|a", inicio="2026-12-12T09:00:00Z"),                     # aún no ha terminado
    ]}
    assert signals.closing_wanted(log, pd.Timestamp("2026-12-12T10:00:00Z")) == {"f1": "2026-12-12T00:30:00Z"}


def test_placed_bets_carry_what_the_caps_need():
    log = {"senales": [
        _entry("f1|m1|a", partido="CHI @ ORL", mercado="Winner", inicio="2026-12-12T00:30:00Z",
               apuesta=_bet("recomendada", 2.6, 1.25, _ml(10), "g1")),
        _entry("f2|101|101", partido="Elche – Sevilla", mercado="Resultado final", tipo="futbol", kind="1x2",
               inicio="2026-12-11T20:00:00Z", apuesta=_bet("explorar", 4.0, 0.10, "{}", "fut:f2")),
        _entry("f0|m1|a", inicio="2026-12-01T00:30:00Z", apuesta=_bet("explorar", 2.0, 0.10, _ml(10), "g0")),  # vieja
        _entry("f3|m1|a", inicio="2026-12-12T00:30:00Z"),                     # sin apuesta
    ]}
    got = signals.placed(log, NOW)
    assert [(p.clave, p.partido, p.familia, p.grupo, p.dia, p.categoria) for p in got] == [
        ("f1|m1|a", "CHI @ ORL", "lado", "nba", "2026-12-12", "recomendada"),   # 01:30 en España
        ("f2|101|101", "Elche – Sevilla", "lado", "futbol", "2026-12-11", "explorar")]


def test_old_signals_with_an_app_bet_are_kept_but_the_table_looks_at_the_last_months():
    old = _entry("f4|m1|a", inicio="2026-07-01T00:30:00Z", clv=0.30, p_cierre=0.5,
                 apuesta=_bet("recomendada", 2.6, 1.25, _ml(10), "g9", estado="ganada") | {"beneficio": 2.0})
    log = {"generado": "2026-12-12T17:20:00Z", "senales": [old, _entry("f5|m1|a", clv=0.02)]}
    signals.settle(log, {}, pd.Timestamp("2026-12-12T17:20:00Z"), {})
    assert [e["clave"] for e in log["senales"]] == ["f4|m1|a", "f5|m1|a"]        # la apuesta no se borra
    s = signals.summary(log, RULES)
    assert s["total"] == 1 and s["tipos"][0]["clv"] == 0.02                    # la tabla, solo lo reciente
    assert s["banca"]["banca"] == 102.0                                          # la banca, todo


def test_summary_groups_by_type_and_band_and_counts_each_game_once():
    log = {"senales": [
        # Ganador desde el 3 %: tres partidos
        _entry("g1|ml|a", clv=0.05), _entry("g2|ml|a", clv=0.03), _entry("g3|ml|a", clv=0.04),
        # Ganador de 1 a 3 %
        _entry("g4|ml|a", ev=0.02, clv=-0.01),
        # Alternativas: dos líneas del mismo partido cuentan como una (su media)
        _entry("g1|t1|o", tipo="alternativa", kind="total", clv=0.10),
        _entry("g1|t2|o", tipo="alternativa", kind="total", clv=0.00),
        _entry("g2|t1|o", tipo="alternativa", kind="total", clv=-0.02),
        _entry("g5|ml|a"),                                              # esperando al cierre
    ]}
    s = signals.summary(log, RULES)
    rows = {r["clave"]: r for r in s["tipos"]}
    assert list(rows) == ["ganador|alta", "ganador|baja", "alternativa|alta"]
    hi = rows["ganador|alta"]
    assert (hi["n"], hi["senales"], hi["clv"], hi["estado"]) == (3, 3, 0.04, "midiendo")
    assert hi["ic"][0] == pytest.approx(0.04 - 1.96 * 0.01 / 3 ** 0.5, abs=1e-4)
    assert (hi["nombre"], hi["rango"], hi["nota"]) == ("Ganador del partido",
                                                       "cumple la regla: ventaja desde 3 % y sus filtros",
                                                       "la regla de las ganadoras")
    assert rows["ganador|baja"]["ic"] is None
    assert rows["ganador|baja"]["rango"] == "ventaja desde 1 % sin cumplir la regla"
    assert rows["alternativa|alta"]["rango"] == "ventaja desde 3 %"
    assert rows["ganador|baja"]["nota"] == ""
    alt = rows["alternativa|alta"]
    assert (alt["n"], alt["senales"]) == (2, 3) and alt["clv"] == pytest.approx((0.05 - 0.02) / 2)
    assert (s["pendientes"], s["total"], s["desde"]) == (1, 8, "2026-12-11T17:20:00Z")


def test_summary_has_a_row_for_football():
    log = {"senales": [_entry("x1|101|103", tipo="futbol", kind="1x2", clv=0.05),
                       _entry("x2|101|101", tipo="futbol", kind="1x2", ev=0.02, clv=0.01)]}
    rows = {r["clave"]: r for r in signals.summary(log, RULES)["tipos"]}
    assert list(rows) == ["futbol|alta", "futbol|baja"]
    assert rows["futbol|alta"]["nombre"] == "Fútbol: resultado final con el pago anticipado"
    assert rows["futbol|alta"]["nota"] == "la regla del fútbol" and rows["futbol|baja"]["nota"] == ""


@pytest.mark.parametrize("clvs, state", [
    ([0.05, 0.03] * 25, "funciona"),           # 50 partidos, intervalo por encima de 0
    ([0.05, 0.03] * 20, "midiendo"),           # positivo pero sin la muestra
    ([-0.05, -0.03] * 10, "no_funciona"),      # 20 partidos, intervalo por debajo de 0
    ([0.10, -0.10] * 30, "midiendo"),          # el intervalo cruza el 0
    # Con los 60 el intervalo del 95 % ya queda por encima de 0, pero en la revisión de los 50 primeros no basta con
    # el reparto entre grupos y revisiones: se espera a la de 100
    ([0.10, -0.06] * 25 + [0.05] * 10, "midiendo"),
    ([0.05, 0.03] * 25 + [-0.30] * 40, "funciona"),  # decidido en la revisión de 50; los de después, a la de 100
])
def test_summary_states(clvs, state):
    log = {"senales": [_entry(f"g{i}|ml|a", clv=c) for i, c in enumerate(clvs)]}
    assert signals.summary(log, RULES)["tipos"][0]["estado"] == state


def test_the_rule_band_follows_the_rule_flag_and_its_price():
    rules_ok = _entry("g1|ml|a", ev=0.02, clv=0.0, regla=True, cuota_regla=2.86)      # cumplió más tarde, a 2,86
    thin = _entry("g2|ml|a", ev=0.05, clv=0.03, regla=False)                         # ventaja, pero poco dinero
    legacy_bet = _entry("g3|ml|a", ev=0.02, clv=0.01, apuesta=_bet("recomendada", 2.73, 1.0, _ml(10), "g3"))
    rows = {r["clave"]: r for r in signals.summary({"senales": [rules_ok, thin, legacy_bet]}, RULES)["tipos"]}
    p1, p3 = 1 / 2.60, 1.01 / 2.60
    assert rows["ganador|alta"]["n"] == 2
    assert rows["ganador|alta"]["clv"] == pytest.approx(((p1 * 2.86 - 1) + (p3 * 2.73 - 1)) / 2, abs=1e-4)
    assert (rows["ganador|baja"]["n"], rows["ganador|baja"]["clv"]) == (1, 0.03)


def test_a_signal_that_later_meets_the_rule_keeps_that_price():
    log = {"senales": []}
    signals.record(log, pd.DataFrame([row("w", p_ref=0.392, veredicto="explorar")]), NOW, RULES)
    assert log["senales"][0]["regla"] is False
    later = NOW + pd.Timedelta(hours=2)
    signals.record(log, pd.DataFrame([row("w", cuota=2.70, veredicto="ganadora")]), later, RULES)
    signals.record(log, pd.DataFrame([row("w", cuota=2.50, veredicto="explorar")]), later, RULES)
    e = log["senales"][0]
    assert (e["regla"], e["cuota_regla"], e["visto_regla"], e["cuota"]) == (True, 2.70, "2026-12-11T19:20:00Z", 2.60)


def test_football_clv_recomputes_the_early_payout_at_the_closing_probability():
    from nbavalue.futbol_diario import offer_extra
    e = _entry("x1|101|101", tipo="futbol", kind="1x2", cuota=3.0, p_extra=0.0175)
    assert signals.clv(e, 0.30) == pytest.approx((0.30 + offer_extra(0.30)) * 3.0 - 1)
    assert signals.clv({**e, "tipo": "ganador"}, 0.30) == pytest.approx((0.30 + 0.0175) * 3.0 - 1)


def test_save_writes_one_signal_per_line_and_loads_back(tmp_path):
    path = tmp_path / "senales.json"
    assert signals.load(path) == {"generado": None, "revisiones": {}, "senales": []}
    log = {"senales": [_entry("b|m|o", seleccion="Más de 220,5"), _entry("a|m|o", inicio="2026-12-11T00:30:00Z")]}
    signals.save(path, log, NOW)
    text = path.read_text(encoding="utf-8")
    assert text.count("\n") == 4 and "Más de 220,5" in text               # cabecera, 2 señales, cierre
    back = signals.load(path)
    assert back["generado"] == "2026-12-11T17:20:00Z"
    assert [e["clave"] for e in back["senales"]] == ["a|m|o", "b|m|o"]   # por hora de inicio
    empty = signals.summary(signals.load(tmp_path / "otro.json"), RULES)
    assert {k: empty[k] for k in ("desde", "tipos", "pendientes", "total")} == {"desde": None, "tipos": [],
                                                                                "pendientes": 0, "total": 0}
    assert empty["banca"]["banca"] == 100.0 and empty["banca"]["total"]["apuestas"] == 0


def test_daily_run_measures_last_night_before_the_report_and_logs_today(tmp_path, monkeypatch):
    """`daily`: resultados → CLV de lo de anoche → informe (con el resumen al día) → señales de hoy → docs/."""
    from dataclasses import replace

    from nbavalue import __main__ as cli
    from nbavalue.config import load_config

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("REPORTS_DIR", str(tmp_path / "reports"))
    cfg = replace(load_config(), min_ev=0.03, max_odds=5.0)
    (tmp_path / "docs").mkdir()
    last_night = (pd.Timestamp.now(tz="UTC") - pd.Timedelta(hours=20)).strftime("%Y-%m-%dT%H:%M:%SZ")
    signals.save(tmp_path / "docs" / signals.FILE, {"senales": [_entry("f0|m1|a", inicio=last_night)]}, NOW)
    seen = {}

    def update(cfg, path, wanted=None):
        seen["wanted"] = wanted
        return {"cierre": {"f0|m1|a": 2.40, "f0|m1|b": 1.60}}

    monkeypatch.setattr(cli.cloud, "update", update)

    def report(cfg, args, signals_summary=None, estado=None, forced=False, prior=()):
        seen["summary"] = signals_summary
        (cfg.reports_dir / "index.html").write_text("<html></html>", encoding="utf-8")
        tomorrow = (pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=1)).isoformat()
        return pd.DataFrame([row("w", inicio_utc=tomorrow, en_plan=True)])

    monkeypatch.setattr(cli, "cmd_report", report)
    checked = []
    monkeypatch.setattr(cli, "_pinnacle", lambda cfg, log: checked.append([e.get("clv") for e in log["senales"]]))
    cli.cmd_daily(cfg, SimpleNamespace(forzar=False))
    assert seen["wanted"] == {"f0": last_night}                               # el cierre que espera la señal
    assert checked == [[pytest.approx(0.04)]]                                 # Pinnacle, después del cierre
    assert seen["summary"]["tipos"][0]["clv"] == pytest.approx(0.04)          # el cierre, antes del informe
    log = signals.load(tmp_path / "docs" / signals.FILE)
    assert [e["clave"] for e in log["senales"]] == ["f0|m1|a", "f1|m-w|o-w"]
    assert (tmp_path / "docs" / "index.html").exists() and (tmp_path / "docs" / "apuestas.html").exists()


# ---------------------------------------------------------------- Pinnacle a posteriori
def _h(price, ts, active=True):
    return {"createdAt": ts, "price": price, "active": active}


class PinApi:
    """Historial de Pinnacle de mentira: f1 tiene el ganador (m1) y el 1X2 (m3), pero no la línea alternativa m2."""
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def price_history(self, fid, book, outcome_id=None):
        self.calls.append((fid, book))
        if self.fail:
            raise signals.requests.ConnectionError("sin red")
        if fid != "f1":
            return {}
        two = {"a": {"players": {"0": [_h(2.30, "2026-12-11T12:00:00Z"), _h(2.50, "2026-12-11T20:00:00Z"),
                                      _h(2.40, "2026-12-12T00:20:00Z"), _h(2.10, "2026-12-12T00:29:00Z", False)]}},
               "b": {"players": {"0": [_h(1.65, "2026-12-11T12:00:00Z"), _h(1.55, "2026-12-11T20:00:00Z"),
                                      _h(1.60, "2026-12-12T00:20:00Z")]}}}
        three = {"1": {"players": {"0": [_h(3.0, "2026-12-11T09:00:00Z"), _h(3.6, "2026-12-11T12:00:00Z")]}},
                 "X": {"players": {"0": [_h(3.4, "2026-12-11T09:00:00Z")]}},
                 "2": {"players": {"0": [_h(2.5, "2026-12-11T09:00:00Z")]}}}
        late = {**three, "2": {"players": {"0": [_h(2.5, "2026-12-12T03:00:00Z")]}}}   # el 2, solo tras el inicio
        return {"m1": {"outcomes": two}, "m3": {"outcomes": three}, "m4": {"outcomes": late}}


def test_pinnacle_checks_each_finished_signal_when_it_was_seen_and_at_the_close():
    after = pd.Timestamp("2026-12-12T17:20:00Z")
    log = {"senales": [
        _entry("f1|m1|a"),                                          # vista a las 17:20 del 11
        _entry("f1|m2|o", tipo="alternativa", kind="total"),        # Pinnacle no da esa línea
        _entry("f1|m3|1", tipo="futbol", kind="1x2", cuota=3.2, p_extra=0.02, cuotas_de="2026-12-11T09:30:00Z"),
        _entry("f1|m4|1", tipo="futbol", kind="1x2", cuota=3.2),     # sin uno de los tres: no se puede quitar el margen
        _entry("f2|m1|a"),                                          # sin historial todavía: se reintenta
        _entry("f3|m1|a", inicio="2026-12-12T15:00:00Z"),           # aún no ha terminado: ni se pide
    ]}
    api = PinApi()
    assert signals.pinnacle(log, api, after, out=lambda _: None) == 2
    assert api.calls == [("f1", "pinnacle"), ("f2", "pinnacle")]
    by = {e["clave"]: e for e in log["senales"]}
    seen = (1 / 2.30) / (1 / 2.30 + 1 / 1.65)                       # la última antes de las 17:20 del 11
    close = (1 / 2.40) / (1 / 2.40 + 1 / 1.60)                      # la última activa antes del inicio
    assert by["f1|m1|a"]["p_pin"] == pytest.approx(seen, abs=1e-4)
    assert by["f1|m1|a"]["ev_pin"] == pytest.approx(seen * 2.60 - 1, abs=1e-4)
    assert by["f1|m1|a"]["clv_pin"] == pytest.approx(close * 2.60 - 1, abs=1e-4)
    assert by["f1|m2|o"]["sin_pin"] is True
    p1 = (1 / 3.0) / (1 / 3.0 + 1 / 3.4 + 1 / 2.5)                  # a la hora de sus cuotas (9:30), no a la de la señal
    # con el pago anticipado recalculado con la probabilidad de Pinnacle
    assert by["f1|m3|1"]["ev_pin"] == pytest.approx((p1 + offer_extra(p1)) * 3.2 - 1, abs=1e-4)
    assert by["f1|m4|1"]["sin_pin"] is True
    assert "p_pin" not in by["f2|m1|a"] and not by["f2|m1|a"].get("sin_pin")
    assert "p_pin" not in by["f3|m1|a"]

    api.calls.clear()
    assert signals.pinnacle(log, api, after, out=lambda _: None) == 0
    assert api.calls == [("f2", "pinnacle")]                        # lo ya comprobado no se vuelve a pedir
    signals.pinnacle(log, api, after + signals.GIVE_UP, out=lambda _: None)
    assert by["f2|m1|a"]["sin_pin"] is True                         # sin historial en 5 días: ya no llegará


def test_pinnacle_stops_on_network_errors_and_tries_again_later():
    log = {"senales": [_entry("f1|m1|a"), _entry("f2|m1|a")]}
    msgs: list[str] = []
    api = PinApi(fail=True)
    assert signals.pinnacle(log, api, pd.Timestamp("2026-12-12T17:20:00Z"), out=msgs.append) == 0
    assert len(api.calls) == 1 and "se reintentará" in msgs[0]
    assert not any("p_pin" in e or e.get("sin_pin") for e in log["senales"])


def test_pinnacle_summary_splits_the_clv_by_what_pinnacle_said():
    log = {"senales": [
        _entry("f1|m1|a", clv=0.05, ev_pin=0.04, clv_pin=0.06, p_pin=0.4),
        _entry("f2|m1|a", clv=-0.01, ev_pin=-0.02, clv_pin=-0.03, p_pin=0.4),
        _entry("f3|m1|a", clv=0.02, ev_pin=0.01, clv_pin=0.00, p_pin=0.4),
        _entry("f4|m1|a", sin_pin=True),
        _entry("f5|m1|a"),                                          # por comprobar
    ]}
    ps = signals.pinnacle_summary(log, RULES)
    assert ps["comprobadas"] == 3 and ps["sin_pin"] == 1 and ps["pendientes"] == 1
    (row,) = ps["tipos"]
    assert row["clave"] == "ganador|alta" and row["n"] == 3 and row["clv_pin"] == pytest.approx(0.01)
    assert row["confirma"] == {"n": 2, "clv_pin": pytest.approx(0.03), "clv": pytest.approx(0.035)}
    assert row["no_confirma"] == {"n": 1, "clv_pin": pytest.approx(-0.03), "clv": pytest.approx(-0.01)}
    assert signals.summary(log, RULES)["pinnacle"] == ps


def test_record_keeps_when_the_football_odds_were_taken_and_does_not_bet_old_odds():
    tomorrow = (NOW + pd.Timedelta(days=1)).isoformat()
    bet = {"en_plan": True, "game_id": "g1", "liquidacion": _ml(10), "inicio_utc": tomorrow}
    old, fresh = {"senales": []}, {"senales": []}
    signals.record(old, pd.DataFrame([row("w", cuotas_de="2026-12-11T09:30:00Z", **bet)]), NOW, RULES)
    signals.record(fresh, pd.DataFrame([row("w", cuotas_de="2026-12-11T15:30:00Z", **bet)]), NOW, RULES)
    (o,), (f,) = old["senales"], fresh["senales"]
    assert o["cuotas_de"] == "2026-12-11T09:30:00Z" and "apuesta" not in o and o["propuesta"] is False  # 8 h: no
    assert f["apuesta"]["categoria"] == "recomendada" and f["propuesta"] is True                        # 2 h: sí
    # Con las mismas cuotas viejas, una señal ya apuntada no se toca
    signals.record(old, pd.DataFrame([row("w", cuotas_de="2026-12-11T09:30:00Z", **bet)]), NOW, RULES)
    assert old["senales"][0]["vistas"] == 1
