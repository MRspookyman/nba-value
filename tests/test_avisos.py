"""Avisos al móvil (ntfy) de las apuestas nuevas, sin red."""
from __future__ import annotations

import pandas as pd

from nbavalue import avisos, signals

NOW = pd.Timestamp("2026-12-14T22:47:00Z")


def _entry(sel, categoria, cuota, stake, propuesta, tipo="ganador", inicio="2026-12-15T00:30:00Z"):
    return {"seleccion": sel, "partido": "WSH @ BOS", "kind": "moneyline", "mercado": "Winner (incl. overtime)",
            "tipo": tipo, "inicio": inicio, "p_ref": 0.2188, "p_extra": 0.0163,
            "apuesta": {"categoria": categoria, "cuota": cuota, "stake": stake, "propuesta": propuesta}}


def test_only_bets_proposed_in_this_run_are_announced_recommended_first_and_loud():
    stamp = "2026-12-14T22:47:00Z"
    log = {"senales": [_entry("New Orleans Pelicans", "explorar", 3.2, 0.10, stamp, inicio="2026-12-15T03:00:00Z"),
                       _entry("Washington Wizards", "recomendada", 4.5, 0.82, stamp),
                       _entry("Chicago Bulls", "recomendada", 4.4, 0.70, "2026-12-14T21:47:00Z"),  # de antes
                       {"seleccion": "sin apuesta", "inicio": "2026-12-15T00:30:00Z"}]}
    bets = signals.new_bets(log, NOW)
    assert {e["seleccion"] for e in bets} == {"New Orleans Pelicans", "Washington Wizards"}

    title, body, priority = avisos.message(bets, signals.BANK, 0.03, NOW)
    assert title == "Apuestas nuevas: 1 recomendada y 1 de prueba" and priority == avisos.PRIORITY_HIGH
    first, second = body.split("\n\n")
    # la recomendada: desde qué cuota aún vale ((1 + 3 %) / (21,88 % + 1,63 %) = 4,381, hacia arriba) y el % de la banca
    assert first == "🏀 Washington Wizards · cuota 4,50 (vale desde 4,39)\nWSH @ BOS, 01:30 · 0,8 % de la banca"
    assert second.endswith("WSH @ BOS, 04:00 · de prueba: 0,10 €")
    assert avisos.message(bets[:1], signals.BANK, 0.03, NOW)[2] == avisos.PRIORITY_LOW   # solo de prueba: sin sonido


def test_the_notice_is_posted_as_json_to_the_topic_and_a_failure_does_not_raise():
    sent = []

    class Resp:
        status_code, text = 200, ""

    def post(url, json, timeout):
        sent.append((url, json))
        return Resp()

    assert avisos.send("https://ntfy.sh/", "canal-secreto", "Título con tilde", "⚽ texto", 4, "https://x/", ("a",),
                       post=post)
    url, payload = sent[0]
    assert url == "https://ntfy.sh" and payload["topic"] == "canal-secreto" and payload["click"] == "https://x/"
    assert payload["title"] == "Título con tilde" and payload["priority"] == 4

    def down(url, json, timeout):
        import requests
        raise requests.ConnectionError("sin red")

    assert not avisos.send("https://ntfy.sh", "c", "t", "b", 2, "u", post=down)
    assert avisos.notify("https://ntfy.sh", "", [_entry("x", "recomendada", 4.0, 1.0, "")], NOW, 100, 0.03, "u") == 0
