"""Sondeo de OddsPapi que no gasta peticiones: qué casas da el plan, qué campos traen las cuotas que ya están en la
caché (¿hay volumen, liquidez o límites de Betfair?) y qué casas tienen historial en partidos terminados
(/v4/historical-odds es gratis, solo de partidos terminados en el plan gratuito y con 3 casas por llamada como mucho).

Sirve para decidir qué se puede usar para valorar una apuesta, además de bet365 y Betfair: el consenso de otras casas,
el movimiento de la cuota y el dinero que hay detrás del precio de Betfair."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pandas as pd
import requests

from .oddspapi import OddsPapi, OddsPapiError

# Casas que interesa probar en el historial, por orden: las de referencia (sharp) primero y luego las grandes
WANTED = ("pinnacle", "circa", "bookmaker", "betonline", "sbobet", "singbet", "ps3838", "1xbet", "draftkings",
          "fanduel", "williamhill", "unibet", "bwin", "codere", "sportium", "winamax", "betway", "888sport")


def _walk(feed: list[dict], counts: dict[str, Counter], examples: dict[str, dict]) -> None:
    """Cuenta los nombres de campo de cada nivel de /odds-by-tournaments y guarda un ejemplo de precio por casa."""
    for f in feed:
        if not isinstance(f, dict):
            continue
        counts["partido"].update(f.keys())
        for slug, book in (f.get("bookmakerOdds") or {}).items():
            if not isinstance(book, dict):
                continue
            counts["casa"].update(book.keys())
            for market in (book.get("markets") or {}).values():
                if not isinstance(market, dict):
                    continue
                counts["mercado"].update(market.keys())
                for outcome in (market.get("outcomes") or {}).values():
                    if not isinstance(outcome, dict):
                        continue
                    counts["resultado"].update(outcome.keys())
                    for price in (outcome.get("players") or {}).values():
                        if isinstance(price, dict):
                            counts["precio"].update(price.keys())
                            examples.setdefault(slug, price)


def feed_fields(store) -> list[str]:
    """Campos de las cuotas guardadas en la caché (sin gastar nada)."""
    rows = store.db.execute("SELECT key, fetched_at, payload FROM cache WHERE key LIKE 'oddspapi:odds:%'").fetchall()
    out = [f"Cuotas en la caché: {len(rows)} ({', '.join(k for k, _, _ in rows) or 'ninguna'})"]
    counts: dict[str, Counter] = {k: Counter() for k in ("partido", "casa", "mercado", "resultado", "precio")}
    examples: dict[str, dict] = {}
    for _, _, payload in rows:
        data = json.loads(payload)
        _walk(data if isinstance(data, list) else [data], counts, examples)
    for level, c in counts.items():
        out.append(f"  campos de {level}: {', '.join(f'{k} ({n})' for k, n in sorted(c.items())) or '—'}")
    for slug, ex in examples.items():
        out.append(f"  ejemplo de precio de {slug}: {json.dumps(ex, ensure_ascii=False)[:400]}")
    return out


def _finished_nba(store) -> list[str]:
    rows = store.db.execute("SELECT payload FROM cache WHERE key LIKE 'oddspapi:finished:%'").fetchall()
    ids = []
    for (payload,) in rows:
        data = json.loads(payload)
        for f in (data if isinstance(data, list) else list((data or {}).values())):
            if isinstance(f, dict) and f.get("fixtureId"):
                ids.append(str(f["fixtureId"]))
    return ids


def _finished_football(docs: Path, now: pd.Timestamp) -> list[str]:
    path = docs / "futbol.json"
    if not path.exists():
        return []
    snap = json.loads(path.read_text(encoding="utf-8"))
    done = [f for f in snap.get("partidos") or [] if pd.Timestamp(f["inicio_utc"]) < now - pd.Timedelta(hours=3)]
    return [str(f["fixture_id"]) for f in sorted(done, key=lambda f: f["inicio_utc"], reverse=True)]


def history_probe(api: OddsPapi, fixture_ids: list[str], books: list[str], label: str, tries: int = 2) -> list[str]:
    """Qué casas de `books` tienen historial en partidos terminados (gratis, 3 casas por llamada)."""
    out = [f"Historial gratis ({label}): {len(fixture_ids)} partidos terminados en la caché"]
    for fid in fixture_ids[:tries]:
        for i in range(0, len(books), 3):
            part = books[i:i + 3]
            try:
                data = api._get("historical-odds", billable=False, fixtureId=fid, bookmakers=",".join(part)) or {}
            except (OddsPapiError, requests.RequestException, ValueError) as exc:
                out.append(f"  {fid} {part}: error ({exc})")
                continue
            got = data.get("bookmakers") or {}
            for slug in part:
                markets = (got.get(slug) or {}).get("markets") or {}
                points = sum(len(v) for m in markets.values() if isinstance(m, dict)
                             for o in (m.get("outcomes") or {}).values() if isinstance(o, dict)
                             for v in (o.get("players") or {}).values() if isinstance(v, list))
                out.append(f"  {fid} {slug}: {len(markets)} mercados, {points} precios")
    return out


def run(api: OddsPapi, store, docs: Path, now: pd.Timestamp) -> list[str]:
    sub = api.subscription()
    allowed = sorted((sub.get("bookmakers") or {}).keys())
    out = [f"Casas en el plan: {len(allowed) or 'todas (la cuenta no da lista)'}"]
    if allowed:
        out.append("  " + ", ".join(allowed))
    out += feed_fields(store)
    pool = [b for b in WANTED if not allowed or b in allowed or any(a.startswith(b + "+") for a in allowed)]
    pool = [api.resolve_bookmaker(b) or b for b in pool][:9]
    out += history_probe(api, _finished_nba(store), pool, "NBA")
    out += history_probe(api, _finished_football(docs, now), pool, "fútbol")
    return out
