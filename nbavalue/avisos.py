"""Avisos al móvil con ntfy (ntfy.sh): las apuestas nuevas que propone la app, en cuanto salen.

Las apuestas salen entre 2 h y 15 min antes del partido; sin aviso, si no se mira la página en ese rato, se pierden o
la cuota ya ha cambiado. ntfy es gratis y sin cuenta: la app del móvil se suscribe a un canal (NTFY_TOPIC) y recibe lo
que se publica en él. El nombre del canal es la única llave (quien lo sepa puede leerlo), así que va en un secreto y es
largo y aleatorio. Sin NTFY_TOPIC no se avisa de nada. Los fallos de la actualización los avisa el workflow
(.github/workflows/daily.yml), que es quien se entera.
"""

from __future__ import annotations

import math

import pandas as pd
import requests

from .selection import FOOTBALL
from .value import LOCAL_TZ

PRIORITY_HIGH, PRIORITY_LOW = 4, 2  # recomendadas: suena y vibra; solo de prueba: sin sonido


def _num(x: float) -> str:
    return f"{x:.2f}".replace(".", ",")


def min_odds(e: dict, min_ev: float) -> float | None:
    """La cuota más baja a la que la recomendada aún tiene la ventaja mínima (con la probabilidad de la referencia
    y la oferta del momento), redondeada hacia arriba: por debajo, ya no se apuesta."""
    p = float(e.get("p_ref") or 0) + float(e.get("p_extra") or 0)
    return math.ceil((1 + min_ev) / p * 100) / 100 if p > 0 else None


def line(e: dict, bank: float, min_ev: float, now: pd.Timestamp) -> str:
    """Una apuesta en dos líneas: qué, a qué cuota (y desde cuál vale) y cuánto; el partido y la hora."""
    b = e["apuesta"]
    sport = "⚽" if e.get("tipo") == FOOTBALL else "🏀"
    what = e["seleccion"] if e.get("kind") == "moneyline" or e.get("tipo") == FOOTBALL else \
        f"{e['seleccion']} ({e.get('mercado')})"
    if b["categoria"] == "recomendada":
        low = min_odds(e, min_ev)
        price = f"cuota {_num(b['cuota'])}" + (f" (vale desde {_num(low)})" if low else "")
        stake = f"{b['stake'] / bank * 100:.1f} % de la banca".replace(".", ",")
    else:
        price, stake = f"cuota {_num(b['cuota'])}", f"de prueba: {_num(b['stake'])} €"
    start = pd.Timestamp(e["inicio"]).tz_convert(LOCAL_TZ)
    when = f"{start:%H:%M}" if start - now < pd.Timedelta(hours=12) else f"{start:%d/%m %H:%M}"  # esta noche: la hora
    return f"{sport} {what} · {price}\n{e.get('partido')}, {when} · {stake}"


def message(bets: list[dict], bank: float, min_ev: float, now: pd.Timestamp) -> tuple[str, str, int]:
    """(título, texto, prioridad) del aviso de `bets` (las recomendadas primero)."""
    bets = sorted(bets, key=lambda e: (e["apuesta"]["categoria"] != "recomendada", e["inicio"]))
    rec = sum(e["apuesta"]["categoria"] == "recomendada" for e in bets)
    test = len(bets) - rec
    parts = ([f"{rec} recomendada{'s' if rec > 1 else ''}"] if rec else []) + ([f"{test} de prueba"] if test else [])
    title = ("Apuesta" if len(bets) == 1 else "Apuestas") + " nueva" + ("s" if len(bets) > 1 else "") + ": " + \
        " y ".join(parts)
    body = "\n\n".join(line(e, bank, min_ev, now) for e in bets)
    return title, body, PRIORITY_HIGH if rec else PRIORITY_LOW


def send(server: str, topic: str, title: str, body: str, priority: int, click: str, tags: tuple[str, ...] = (),
         post=None) -> bool:
    """Publica el aviso en el canal (JSON: admite tildes y emojis, que las cabeceras no). True si ntfy lo acepta."""
    post = post or requests.post
    try:
        resp = post(server.rstrip("/"), timeout=15, json={"topic": topic, "title": title, "message": body,
                                                          "priority": priority, "tags": list(tags), "click": click})
    except requests.RequestException as exc:
        print(f"[aviso] ntfy: {exc}")
        return False
    if resp.status_code != 200:
        print(f"[aviso] ntfy: HTTP {resp.status_code}: {resp.text[:200]}")
        return False
    return True


def notify(server: str, topic: str, bets: list[dict], now: pd.Timestamp, bank: float, min_ev: float,
           click: str) -> int:
    """Avisa de `bets` (las apuestas nuevas de esta ejecución, `signals.new_bets`) si hay canal y alguna. Devuelve
    cuántas se avisaron."""
    if not topic or not bets:
        return 0
    title, body, priority = message(bets, bank, min_ev, now)
    tags = ("moneybag",) if priority == PRIORITY_HIGH else ("test_tube",)
    return len(bets) if send(server, topic, title, body, priority, click, tags) else 0
