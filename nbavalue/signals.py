"""Registro de señales (docs/senales.json): mide qué tipos de apuesta funcionan sin tener que apostarlos todos.

Cada ejecución apunta las cuotas de bet365 que son una señal (`selection.signal_type`): Betfair Exchange sin margen ve
al menos un 1 % de ventaja en el Ganador, el hándicap o los puntos totales del partido de la NBA, o en el resultado
final del fútbol contando el pago anticipado de bet365, y pasan los filtros de seguridad de las ganadoras. Cuando el
partido ya tiene cuotas de cierre en resultados.json, se calcula su CLV: lo que valía la cuota con la probabilidad de
cierre sin margen de bet365. El CLV es la medida del backtest y la que antes converge (con 50 apuestas dice más que
el beneficio con 500).

Una señal es una cuota (partido|mercado|selección) y vale la primera vez que la vio la página, que es cuando se puede
apostar; si se vuelve a ver, se apunta la última cuota aparte. El resumen agrupa por tipo y por tramo de ventaja
(desde el mínimo de las ganadoras o por debajo) y cuenta cada partido y mercado una vez, porque las líneas de un
mismo partido (Más de 220,5, de 222,5...) ganan o pierden juntas.

{"generado": ISO UTC, "senales": [{...}, ...]}  # una señal por línea: los diffs de git se leen bien
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path

import pandas as pd

from .selection import EXPLORE_MIN_EV, Rules, _info, bf_margin, signal_type

FILE = "senales.json"
KEEP_DAYS = 120          # se borran las señales de partidos de hace más de 4 meses
SETTLE_AFTER = pd.Timedelta(hours=4)  # el partido ya ha terminado
GIVE_UP = pd.Timedelta(days=5)        # sin cuota de cierre en 5 días ya no llegará (resultados.json guarda 21)
GRADUATE_N = 50          # «funciona»: al menos 50 partidos y todo el intervalo del 95 % por encima de 0
VERDICT_N = 20           # «no funciona»: al menos 20 partidos y todo el intervalo por debajo de 0
TYPES = ("ganador", "principal", "alternativa", "futbol")
_NAMES = {"ganador": "Ganador del partido", "principal": "Línea principal de hándicap y puntos",
          "alternativa": "Líneas alternativas de hándicap y puntos",
          "futbol": "Fútbol: resultado final con el pago anticipado"}
_NOTES = {("ganador", "alta"): "la regla de las ganadoras", ("futbol", "alta"): "la regla del fútbol"}


def load(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return {"generado": data.get("generado"), "senales": list(data.get("senales") or [])}


def save(path: Path, log: dict, now: pd.Timestamp) -> Path:
    """Una señal por línea, ordenadas por inicio y clave (diffs pequeños: casi todo es añadir al final)."""
    items = sorted(log["senales"], key=lambda e: (e["inicio"], e["clave"]))
    body = ",\n".join(json.dumps(e, ensure_ascii=False, separators=(",", ":"), sort_keys=True) for e in items)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'{{"generado":"{_iso(now)}","senales":[\n{body}\n]}}\n', encoding="utf-8")
    return path


def _iso(ts) -> str:
    return pd.Timestamp(ts).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def _num(x, nd: int = 4) -> float:
    return round(float(x), nd) if x is not None and pd.notna(x) else 0.0


def record(log: dict, df: pd.DataFrame, now: pd.Timestamp, rules: Rules) -> int:
    """Añade las señales de `df` (el informe ya evaluado, con `linea_principal`) de partidos que aún no han empezado.
    Una señal ya apuntada solo guarda la última cuota, cuántas veces se ha visto y si la página la propuso. Devuelve
    cuántas son nuevas."""
    if df is None or df.empty:
        return 0
    by_key = {e["clave"]: e for e in log["senales"]}
    new = 0
    for _, r in df.iterrows():
        if any(pd.isna(r.get(c)) for c in ("fixture_id", "market_id", "outcome_id", "inicio_utc")):
            continue
        start = pd.to_datetime(r["inicio_utc"], utc=True)
        if start <= now:
            continue
        sig = signal_type(r, rules)
        if sig is None:
            continue
        tipo, ev = sig
        key = f"{r['fixture_id']}|{r['market_id']}|{r['outcome_id']}"
        chosen = bool(r.get("en_plan")) or bool(r.get("en_explorar"))
        if key in by_key:
            e = by_key[key]
            e["vistas"] = e.get("vistas", 1) + 1
            e["cuota_ult"], e["ev_ult"], e["visto_ult"] = _num(r["cuota"], 3), round(ev, 4), _iso(now)
            e["propuesta"] = e.get("propuesta", False) or chosen
            continue
        e = {"clave": key, "partido": r.get("partido"), "seleccion": r.get("seleccion"), "mercado": r.get("mercado"),
             "kind": _info(r).get("kind"), "tipo": tipo, "veredicto": r.get("veredicto"), "propuesta": chosen,
             "cuota": _num(r["cuota"], 3), "p_ref": _num(r.get("p_ref")), "ev": round(ev, 4),
             "visto": _iso(now), "inicio": _iso(start), "vistas": 1}
        for col in ("p_push", "p_extra"):
            if (v := _num(r.get(col))) > 0:
                e[col] = v
        # Dinero en Betfair cuando salió la señal, para medir más adelante si el CLV depende de él
        if (m := bf_margin(r)) is not None:
            e["bf_margen"] = round(m, 4)
        if (v := _num(r.get("bf_dinero"), 2)) > 0:
            e["bf_dinero"] = v
        log["senales"].append(e)
        by_key[key] = e
        new += 1
    return new


def closing_index(cierre: dict) -> dict[tuple[str, str], dict[str, float]]:
    """{(fixture_id, market_id): {outcome_id: cuota de cierre}} de resultados.json."""
    out: dict[tuple[str, str], dict[str, float]] = defaultdict(dict)
    for key, price in (cierre or {}).items():
        parts = key.split("|")
        if len(parts) == 3 and price and float(price) > 1:
            out[(parts[0], parts[1])][parts[2]] = float(price)
    return out


def closing_prob(index: dict, key: str) -> float | None:
    """Probabilidad de cierre sin margen (multiplicativo, como el registro del navegador y el backtest); None si falta
    la cuota de la selección o de la contraria."""
    fid, mid, oid = key.split("|")
    market = index.get((fid, mid)) or {}
    if oid not in market or len(market) < 2:
        return None
    return (1 / market[oid]) / sum(1 / v for v in market.values())


def clv(entry: dict, p_close: float) -> float:
    """CLV de la señal: su EV con la probabilidad de cierre en lugar de la de Betfair (con el empate exacto y la oferta
    +20, como el EV)."""
    push, extra = entry.get("p_push", 0.0), entry.get("p_extra", 0.0)
    return (p_close * (1 - push) + extra) * entry["cuota"] + push - 1


def settle(log: dict, cierre: dict, now: pd.Timestamp) -> int:
    """Pone el CLV a las señales de partidos terminados con cuota de cierre; las que no la tienen en GIVE_UP quedan
    marcadas sin cierre. Borra las de hace más de KEEP_DAYS. Devuelve cuántas ha cerrado."""
    index, done = closing_index(cierre), 0
    keep = []
    for e in log["senales"]:
        start = pd.Timestamp(e["inicio"])
        if now - start > pd.Timedelta(days=KEEP_DAYS):
            continue
        keep.append(e)
        if "clv" in e or e.get("sin_cierre") or now < start + SETTLE_AFTER:
            continue
        p = closing_prob(index, e["clave"])
        if p is not None:
            e["p_cierre"], e["clv"] = round(p, 4), round(clv(e, p), 4)
            done += 1
        elif now - start > GIVE_UP:
            e["sin_cierre"] = True
    log["senales"] = keep
    return done


def _pct(x: float) -> str:
    return f"{x * 100:.0f} %"


def summary(log: dict, rules: Rules) -> dict:
    """CLV por tipo y tramo de ventaja para la tabla «Qué funciona»: n = partidos y mercados distintos (la media de
    sus líneas), CLV medio, intervalo del 95 % (aproximación normal) y estado: «funciona» (n ≥ GRADUATE_N y el
    intervalo por encima de 0), «no_funciona» (n ≥ VERDICT_N y por debajo de 0) o «midiendo»."""
    groups: dict[tuple[str, str], dict[tuple[str, str], list[float]]] = defaultdict(lambda: defaultdict(list))
    for e in log["senales"]:
        if "clv" in e:
            band = "alta" if e["ev"] >= rules.min_ev else "baja"
            groups[(e["tipo"], band)][(e["clave"].split("|")[0], e.get("kind") or "")].append(e["clv"])
    rows = []
    for tipo in TYPES:
        for band in ("alta", "baja"):
            clusters = groups.get((tipo, band))
            if not clusters:
                continue
            xs = [sum(v) / len(v) for v in clusters.values()]
            n, mean = len(xs), sum(xs) / len(xs)
            ic = None
            if n >= 2:
                sd = math.sqrt(sum((x - mean) ** 2 for x in xs) / (n - 1))
                half = 1.96 * sd / math.sqrt(n)
                ic = [round(mean - half, 4), round(mean + half, 4)]
            state = ("funciona" if ic and n >= GRADUATE_N and ic[0] > 0
                     else "no_funciona" if ic and n >= VERDICT_N and ic[1] < 0 else "midiendo")
            rng = (f"ventaja desde {_pct(rules.min_ev)}" if band == "alta"
                   else f"ventaja de {_pct(EXPLORE_MIN_EV)} a {_pct(rules.min_ev)}")
            rows.append({"clave": f"{tipo}|{band}", "nombre": _NAMES[tipo], "rango": rng,
                         "nota": _NOTES.get((tipo, band), ""),
                         "n": n, "senales": sum(len(v) for v in clusters.values()), "clv": round(mean, 4), "ic": ic,
                         "estado": state})
    pending = sum(1 for e in log["senales"] if "clv" not in e and not e.get("sin_cierre"))
    first = min((e["visto"] for e in log["senales"]), default=None)
    return {"desde": first, "tipos": rows, "pendientes": pending, "total": len(log["senales"])}

