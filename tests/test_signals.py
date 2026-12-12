"""Registro de señales: qué se apunta, cómo se mide el CLV al cierre y el resumen «Qué funciona»."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from nbavalue import signals
from nbavalue.selection import Rules, signal_type

RULES = Rules(min_ev=0.03, max_odds=5.0, kelly_fraction=0.5, min_stake=0.10, max_picks=10, max_exposure=0.25)
NOW = pd.Timestamp("2026-12-11T17:20:00Z")
TIP = "2026-12-12T00:30:00+00:00"


def row(rid="w", kind="moneyline", period="game", cuota=2.60, p_ref=0.40, p_casa=0.37, main=False, **kw):
    """Una cuota del informe ya evaluada (grade_frame): por defecto, Ganador con +4 % según Betfair."""
    base = {"id": rid, "partido": "CHI @ ORL", "mercado": "Winner (incl. overtime)", "seleccion": "Chicago Bulls",
            "cuota": cuota, "p": p_ref, "p_modelo": p_ref, "p_ref": p_ref, "p_casa": p_casa, "p_push": 0.0,
            "p_extra": 0.0, "fuente": "ref", "casa_ref": "betfair-ex", "ref_fiable": "sharp",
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
    ({"kind": "1x2", "deporte": "futbol"}, ("futbol", 0.04)),       # fútbol: resultado final
    ({"kind": "1x2", "deporte": "futbol", "p_ref": 0.392}, ("futbol", 0.0192)),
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
    assert (hi["nombre"], hi["rango"], hi["nota"]) == ("Ganador del partido", "ventaja desde 3 %",
                                                       "la regla de las ganadoras")
    assert rows["ganador|baja"]["ic"] is None and rows["ganador|baja"]["rango"] == "ventaja de 1 % a 3 %"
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
])
def test_summary_states(clvs, state):
    log = {"senales": [_entry(f"g{i}|ml|a", clv=c) for i, c in enumerate(clvs)]}
    assert signals.summary(log, RULES)["tipos"][0]["estado"] == state


def test_save_writes_one_signal_per_line_and_loads_back(tmp_path):
    path = tmp_path / "senales.json"
    assert signals.load(path) == {"generado": None, "senales": []}
    log = {"senales": [_entry("b|m|o", seleccion="Más de 220,5"), _entry("a|m|o", inicio="2026-12-11T00:30:00Z")]}
    signals.save(path, log, NOW)
    text = path.read_text(encoding="utf-8")
    assert text.count("\n") == 4 and "Más de 220,5" in text               # cabecera, 2 señales, cierre
    back = signals.load(path)
    assert back["generado"] == "2026-12-11T17:20:00Z"
    assert [e["clave"] for e in back["senales"]] == ["a|m|o", "b|m|o"]   # por hora de inicio
    assert signals.summary(signals.load(tmp_path / "otro.json"), RULES) == {"desde": None, "tipos": [],
                                                                             "pendientes": 0, "total": 0}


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
    monkeypatch.setattr(cli.cloud, "update", lambda cfg, path: {"cierre": {"f0|m1|a": 2.40, "f0|m1|b": 1.60}})
    seen = {}

    def report(cfg, args, signals_summary=None):
        seen["summary"] = signals_summary
        (cfg.reports_dir / "index.html").write_text("<html></html>", encoding="utf-8")
        tomorrow = (pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=1)).isoformat()
        return pd.DataFrame([row("w", inicio_utc=tomorrow, en_plan=True)])

    monkeypatch.setattr(cli, "cmd_report", report)
    cli.cmd_daily(cfg, None)
    assert seen["summary"]["tipos"][0]["clv"] == pytest.approx(0.04)          # el cierre, antes del informe
    log = signals.load(tmp_path / "docs" / signals.FILE)
    assert [e["clave"] for e in log["senales"]] == ["f0|m1|a", "f1|m-w|o-w"]
    assert (tmp_path / "docs" / "index.html").exists() and (tmp_path / "docs" / "apuestas.html").exists()
