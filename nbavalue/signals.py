"""Registro de señales (docs/senales.json): mide qué tipos de apuesta funcionan sin tener que apostarlos todos.

Cada ejecución apunta las cuotas de bet365 que son una señal (`selection.signal_type`): Betfair Exchange sin margen ve
al menos un 1 % de ventaja en el Ganador, el hándicap o los puntos totales del partido de la NBA, o en el resultado
final del fútbol contando el pago anticipado de bet365, y pasan los filtros de seguridad de las ganadoras. Cuando el
partido ya tiene cuotas de cierre en resultados.json, se calcula su CLV: lo que valía la cuota con la probabilidad de
cierre sin margen de bet365. El CLV es la medida del backtest y la que antes converge (con 50 apuestas dice más que
el beneficio con 500).

Una señal es una cuota (partido|mercado|selección) y vale la primera vez que la vio la página, que es cuando se puede
apostar; si se vuelve a ver, se apunta la última cuota aparte. El resumen agrupa por tipo y por tramo y cuenta cada
partido y mercado una vez, porque las líneas de un mismo partido (Más de 220,5, de 222,5...) ganan o pierden juntas.
En el Ganador y el fútbol, el tramo «alta» es la regla de verdad: cada señal guarda si la página la dio por ganadora
(`regla`, con todos sus filtros: ventaja mínima, dinero en Betfair y, en el fútbol, liga, cuota y pago anticipado)
y con qué cuota (`cuota_regla`, la primera vez que la cumplió, aunque antes se viera con menos ventaja); su CLV se
mide con esa cuota. En el hándicap y los puntos, el tramo es la ventaja de la primera vez (desde el mínimo o menos).

Las cuotas del fútbol pueden ser de una toma anterior (`cuotas_de`): con más de STALE de antigüedad la señal se apunta
(con esa hora), pero la app no apuesta, porque ese precio puede ya no estar.

«La app con 100 €» (`bank`): cada apuesta que propone la página (las recomendadas del plan y las de prueba) se apunta
en su señal (`apuesta`) con la cuota del momento y el stake sobre una banca de BANK €: las recomendadas, Kelly
fraccionado como la página; las de prueba, el mínimo. Cuando llega el resultado (resultados.json) se liquida, y el
resumen da la banca, el beneficio, el yield (beneficio / apostado), el acierto, la cuota media, el CLV y la caída
máxima. Las señales con apuesta no se borran nunca (son unas pocas al día): así los totales no cambian.

Pinnacle a posteriori (`pinnacle`): con el historial gratuito de OddsPapi, cada señal de un partido terminado guarda la
probabilidad sin margen de Pinnacle, la casa de referencia, cuando se vieron las cuotas (`p_pin`; con ella, la
ventaja de la cuota de la señal, `ev_pin`) y al cierre (`p_pin_cierre` y `clv_pin`). En el estudio del fútbol, cuando
Pinnacle también veía ventaja el CLV era mayor (+5,0 % frente a +1,0 %); así se sabe si pasa lo mismo en real antes de
gastar peticiones en pedir Pinnacle en directo. `pinnacle_summary` lo resume por tipo.

{"generado": ISO UTC, "senales": [{...}, ...]}  # una señal por línea: los diffs de git se leen bien
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from statistics import NormalDist

import pandas as pd
import requests

from .bets import LOST, VOID, WON, grade
from .futbol_diario import offer_extra
from .oddspapi import OddsPapiError
from .probability import kelly
from .selection import (
    EXPLORE_MIN_EV,
    FOOTBALL,
    Placed,
    Rules,
    _info,
    bf_margin,
    family_of,
    local_day,
    signal_type,
    stake_to_bet,
)

FILE = "senales.json"
KEEP_DAYS = 120          # se borran las señales de partidos de hace más de 4 meses
SETTLE_AFTER = pd.Timedelta(hours=4)  # el partido ya ha terminado
GIVE_UP = pd.Timedelta(days=5)        # sin cuota de cierre en 5 días ya no llegará (resultados.json guarda 21)
GRADUATE_N = 50          # «funciona»: al menos 50 partidos (ver `_state`)
VERDICT_N = 20           # «no funciona»: al menos 20 partidos
# «Qué funciona» se decide solo en estas revisiones (n partidos, por orden de inicio), no en cada ejecución: mirar el
# intervalo del 95 % cada día en 8 grupos daría «funciona» por azar mucho más del 5 % de las veces. El 5 % de error se
# reparte (Bonferroni) entre los 8 grupos y las 5 revisiones: cada prueba, de una cola, con 0,05 / 40.
CHECKPOINTS = (VERDICT_N, GRADUATE_N, 100, 200, 400)
ALPHA = 0.05
TYPES = ("ganador", "principal", "alternativa", "futbol")
_Z = NormalDist().inv_cdf(1 - ALPHA / (len(TYPES) * 2 * len(CHECKPOINTS)))
RULE_TYPES = ("ganador", FOOTBALL)  # tipos con regla de ganadoras: su tramo «alta» es la regla (`_rule_price`)
STALE = pd.Timedelta(hours=3)  # cuotas más viejas: no se apuestan como si fueran de ahora
_NAMES = {"ganador": "Ganador del partido", "principal": "Línea principal de hándicap y puntos",
          "alternativa": "Líneas alternativas de hándicap y puntos",
          "futbol": "Fútbol: resultado final con el pago anticipado"}
_NOTES = {("ganador", "alta"): "la regla de las ganadoras", ("futbol", "alta"): "la regla del fútbol"}
BANK = 100.0             # «la app con 100 €»: banca de referencia de las apuestas que propone la página
PENDING, NO_RESULT = "pendiente", "sin_resultado"
LAST_BETS = 15           # apuestas que enseña la página
PIN = "pinnacle"         # la casa de referencia del estudio: su historial es gratis
MAX_PIN_PER_RUN = 30     # partidos por ejecución: /historical-odds tarda unos 5 s por llamada


def load(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return {"generado": data.get("generado"), "revisiones": dict(data.get("revisiones") or {}),
            "senales": list(data.get("senales") or [])}


def save(path: Path, log: dict, now: pd.Timestamp) -> Path:
    """Una señal por línea, ordenadas por inicio y clave (diffs pequeños: casi todo es añadir al final). Antes, lo que
    decidió cada revisión de `_state` (`revisiones`)."""
    items = sorted(log["senales"], key=lambda e: (e["inicio"], e["clave"]))
    body = ",\n".join(json.dumps(e, ensure_ascii=False, separators=(",", ":"), sort_keys=True) for e in items)
    reviews = json.dumps(log.get("revisiones") or {}, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'{{"generado":"{_iso(now)}","revisiones":{reviews},"senales":[\n{body}\n]}}\n',
                    encoding="utf-8")
    log["generado"] = _iso(now)
    return path


def _iso(ts) -> str:
    return pd.Timestamp(ts).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def _num(x, nd: int = 4) -> float:
    return round(float(x), nd) if x is not None and pd.notna(x) else 0.0


def record(log: dict, df: pd.DataFrame, now: pd.Timestamp, rules: Rules) -> int:
    """Añade las señales de `df` (el informe ya evaluado, con `linea_principal` y `veredicto`) de partidos que aún no
    han empezado. Una señal ya apuntada solo guarda la última cuota, cuántas veces se ha visto, si la página la propuso
    y si pasó a cumplir la regla. Con cuotas de más de STALE (`cuotas_de`) no se apuesta ni se actualiza una señal ya
    apuntada. Devuelve cuántas son nuevas."""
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
        seen = r["cuotas_de"] if isinstance(r.get("cuotas_de"), str) and r["cuotas_de"] else None
        stale = seen is not None and now - pd.Timestamp(seen) > STALE
        chosen = bool(r.get("en_plan")) or bool(r.get("en_explorar"))
        if key in by_key:
            if stale:
                continue
            e = by_key[key]
            e["vistas"] = e.get("vistas", 1) + 1
            e["cuota_ult"], e["ev_ult"], e["visto_ult"] = _num(r["cuota"], 3), round(ev, 4), _iso(now)
            e["propuesta"] = e.get("propuesta", False) or chosen
            _mark_rule(e, r, now)
            _propose(e, r, ev, now, rules)
            continue
        e = {"clave": key, "partido": r.get("partido"), "seleccion": r.get("seleccion"), "mercado": r.get("mercado"),
             "kind": _info(r).get("kind"), "tipo": tipo, "veredicto": r.get("veredicto"),
             "propuesta": chosen and not stale, "cuota": _num(r["cuota"], 3), "p_ref": _num(r.get("p_ref")),
             "ev": round(ev, 4), "visto": _iso(now), "inicio": _iso(start), "vistas": 1}
        for col in ("p_push", "p_extra", "p_pin_vivo"):
            if (v := _num(r.get(col))) > 0:
                e[col] = v
        if e.get("p_pin_vivo"):  # Pinnacle al decidir (The Odds API): si también veía ventaja
            e["ev_pin_vivo"] = round(float(r["ev_pin_vivo"]), 4)
        if seen is not None:  # fútbol: las cuotas pueden ser de antes
            e["cuotas_de"] = _iso(seen)
        # Dinero en Betfair cuando salió la señal, para medir más adelante si el CLV depende de él
        if (m := bf_margin(r)) is not None:
            e["bf_margen"] = round(m, 4)
        if (v := _num(r.get("bf_dinero"), 2)) > 0:
            e["bf_dinero"] = v
        _mark_rule(e, r, now)
        if not stale:
            _propose(e, r, ev, now, rules)
        log["senales"].append(e)
        by_key[key] = e
        new += 1
    return new


def new_bets(log: dict, now: pd.Timestamp) -> list[dict]:
    """Las señales cuya apuesta de la app se propuso en la ejecución de `now` (la hora con la que `record` la apuntó):
    las que hay que avisar."""
    stamp = _iso(now)
    return [e for e in log["senales"] if (e.get("apuesta") or {}).get("propuesta") == stamp]


def placed(log: dict, now: pd.Timestamp) -> list[Placed]:
    """Las apuestas de la app de partidos de ayer en adelante, para que los topes por partido, familia y día
    (`selection.plan_candidates` y `explore_candidates`) cuenten también las de ejecuciones anteriores."""
    since = now - pd.Timedelta(days=1)
    return [Placed(clave=e["clave"], partido=str(e.get("partido")), familia=family_of(e.get("kind"), e.get("mercado")),
                   grupo=FOOTBALL if e.get("tipo") == FOOTBALL else "nba", dia=local_day(pd.Timestamp(e["inicio"])),
                   categoria=e["apuesta"]["categoria"])
            for e in log["senales"] if e.get("apuesta") and pd.Timestamp(e["inicio"]) >= since]


def _legacy_rule(e: dict) -> tuple[float, str] | None:
    """(cuota, cuándo) con la que una señal de antes del campo `regla` cumplió la regla, deducido con prudencia: vista
    por primera vez como ganadora, o con apuesta recomendada de la app; si no, None (no cuenta como regla)."""
    if e.get("veredicto") == "ganadora":
        return e["cuota"], e["visto"]
    b = e.get("apuesta")
    if b and b.get("categoria") == "recomendada":
        return b["cuota"], b["propuesta"]
    return None


def _mark_rule(e: dict, r: pd.Series, now: pd.Timestamp) -> None:
    """`regla`: la página dio la cuota por ganadora (cumple la regla con todos sus filtros); `cuota_regla` y
    `visto_regla`, la primera vez. Una vez cumplida, se queda. Las señales de antes del campo, con `_legacy_rule`."""
    if "regla" not in e:
        old = _legacy_rule(e)
        e["regla"] = old is not None
        if old:
            e["cuota_regla"], e["visto_regla"] = old
    if not e["regla"] and r.get("veredicto") == "ganadora":
        e["regla"], e["cuota_regla"], e["visto_regla"] = True, _num(r["cuota"], 3), _iso(now)


def _rule_price(e: dict) -> float | None:
    """La cuota con la que la señal cumplió la regla, o None si no la cumplió."""
    if "regla" in e:
        return e.get("cuota_regla") if e["regla"] else None
    old = _legacy_rule(e)
    return old[0] if old else None


def _bet(r: pd.Series, ev: float, now: pd.Timestamp, rules: Rules) -> dict | None:
    """La apuesta de «la app con BANK €» si la página propone la fila: las recomendadas (`en_plan`) con Kelly
    fraccionado sobre BANK, como la página (el mínimo de la casa si el Kelly completo llega); las de prueba
    (`en_explorar`), el mínimo. None si no la propone, si no se sabe liquidar o si Kelly no da importe."""
    plan, explore = bool(r.get("en_plan")), bool(r.get("en_explorar"))
    info, game = r.get("liquidacion"), r.get("game_id")
    if not (plan or explore) or not isinstance(info, str) or not info or game is None or pd.isna(game):
        return None
    if plan:
        p = _num(r.get("p"), 6) + _num(r.get("p_extra"), 6)
        stake = stake_to_bet(rules.kelly_fraction * kelly(p, _num(r.get("p_push"), 6), float(r["cuota"])) * BANK,
                             rules)[0]
    else:
        stake = rules.min_stake
    if stake is None:
        return None
    return {"categoria": "recomendada" if plan else "explorar", "cuota": _num(r["cuota"], 3), "stake": stake,
            "ev": round(ev, 4), "liquidacion": info, "game_id": str(game), "propuesta": _iso(now), "estado": PENDING}


def _propose(e: dict, r: pd.Series, ev: float, now: pd.Timestamp, rules: Rules) -> None:
    """Apunta la apuesta de la app la primera vez que la página la propone, con la cuota de ese momento. Si era de
    prueba y luego pasa a recomendada, se apunta de nuevo como recomendada; al revés, no."""
    old = e.get("apuesta")
    if old and (old["categoria"] == "recomendada" or not r.get("en_plan") or old["estado"] != PENDING):
        return
    if (b := _bet(r, ev, now, rules)) is not None:
        e["apuesta"] = b


def closing_index(cierre: dict) -> dict[tuple[str, str], dict[str, float]]:
    """{(fixture_id, market_id): {outcome_id: cuota de cierre}} de resultados.json."""
    out: dict[tuple[str, str], dict[str, float]] = defaultdict(dict)
    for key, price in (cierre or {}).items():
        parts = key.split("|")
        if len(parts) == 3 and price and float(price) > 1:
            out[(parts[0], parts[1])][parts[2]] = float(price)
    return out


def closing_prob(index: dict, key: str) -> float | None:
    """Probabilidad de cierre sin margen (multiplicativo, como el backtest); None si falta
    la cuota de la selección o de la contraria."""
    fid, mid, oid = key.split("|")
    market = index.get((fid, mid)) or {}
    if oid not in market or len(market) < 2:
        return None
    return (1 / market[oid]) / sum(1 / v for v in market.values())


def clv(entry: dict, p_close: float) -> float:
    """CLV de la señal: su EV con la probabilidad de cierre en lugar de la de Betfair (con el empate exacto y la oferta
    +20, como el EV). En el fútbol, el pago anticipado se recalcula con la probabilidad de cierre (`offer_extra`), como
    en el backtest."""
    push, extra = entry.get("p_push", 0.0), entry.get("p_extra", 0.0)
    if entry.get("tipo") == FOOTBALL and extra:
        extra = min(offer_extra(p_close), 1.0 - p_close)
    return (p_close * (1 - push) + extra) * entry["cuota"] + push - 1


def settle(log: dict, cierre: dict, now: pd.Timestamp, partidos: dict | None = None) -> int:
    """Pone el CLV a las señales de partidos terminados con cuota de cierre; las que no la tienen en GIVE_UP quedan
    marcadas sin cierre. Liquida con `partidos` (resultados.json) las apuestas de la app. Borra las señales de hace
    más de KEEP_DAYS, salvo las que tienen apuesta. Devuelve cuántas ha cerrado."""
    index, done = closing_index(cierre), 0
    keep = []
    for e in log["senales"]:
        start = pd.Timestamp(e["inicio"])
        if now - start > pd.Timedelta(days=KEEP_DAYS) and not e.get("apuesta"):
            continue
        keep.append(e)
        if partidos is not None and e.get("apuesta"):
            _settle_bet(e["apuesta"], start, partidos, now)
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


def closing_wanted(log: dict, now: pd.Timestamp) -> dict[str, str]:
    """{fixture_id: inicio} de los partidos NBA ya terminados con señales que esperan su cuota de cierre (para
    `cloud.update`; los del fútbol los trae `futbol_diario.update_results`)."""
    out = {}
    for e in log["senales"]:
        start = pd.Timestamp(e["inicio"])
        if e.get("tipo") != FOOTBALL and "clv" not in e and not e.get("sin_cierre") and now >= start + SETTLE_AFTER:
            out[e["clave"].split("|", 1)[0]] = e["inicio"]
    return out


def _pin_prob(history: dict, mid: str, oid: str, t: pd.Timestamp) -> float | None:
    """Probabilidad sin margen (multiplicativa, como el cierre) de `oid` en el mercado `mid` del historial de Pinnacle,
    con la última cuota activa de cada resultado publicada hasta `t`; None si falta la de algún resultado del mercado
    (en el 1X2 hacen falta los tres)."""
    outcomes = (history.get(mid) or {}).get("outcomes") or {}
    prices = {}
    for o, oc in outcomes.items():
        before = [h for h in (oc.get("players") or {}).get("0") or []
                  if h.get("active") and float(h.get("price") or 0) > 1 and pd.Timestamp(h["createdAt"]) <= t]
        if before:
            prices[str(o)] = float(max(before, key=lambda h: pd.Timestamp(h["createdAt"]))["price"])
    if oid not in prices or len(prices) < max(2, len(outcomes)):
        return None
    return (1 / prices[oid]) / sum(1 / v for v in prices.values())


def pinnacle(log: dict, api, now: pd.Timestamp, out=print) -> int:
    """Comprueba con el historial gratuito de Pinnacle las señales de partidos terminados que aún no lo están: `p_pin`
    y `ev_pin` cuando se vieron las cuotas (`cuotas_de` en el fútbol, si no `visto`), y `p_pin_cierre` y `clv_pin` al
    cierre. Si Pinnacle tiene el partido pero no esa línea, `sin_pin`; si no tiene nada del partido, se reintenta hasta
    GIVE_UP. Una llamada por partido, lo más reciente primero, como mucho MAX_PIN_PER_RUN. Devuelve cuántas ha
    comprobado."""
    todo: dict[str, list[dict]] = defaultdict(list)
    for e in log["senales"]:
        if "p_pin" not in e and not e.get("sin_pin") and now >= pd.Timestamp(e["inicio"]) + SETTLE_AFTER:
            todo[e["clave"].split("|")[0]].append(e)
    done = 0
    for fid in sorted(todo, key=lambda f: max(e["inicio"] for e in todo[f]), reverse=True)[:MAX_PIN_PER_RUN]:
        try:
            history = api.price_history(fid, PIN)
        except (OddsPapiError, requests.RequestException) as exc:
            out(f"[aviso] Pinnacle: historial de {fid} no disponible ({exc}); se reintentará en la próxima ejecución")
            break
        for e in todo[fid]:
            _, mid, oid = e["clave"].split("|")
            start = pd.Timestamp(e["inicio"])
            p_seen = _pin_prob(history, mid, oid, pd.Timestamp(e.get("cuotas_de") or e["visto"]))
            p_close = _pin_prob(history, mid, oid, start)
            if p_seen is None or p_close is None:
                if history or now - start > GIVE_UP:
                    e["sin_pin"] = True
                continue
            e["p_pin"], e["p_pin_cierre"] = round(p_seen, 4), round(p_close, 4)
            e["ev_pin"], e["clv_pin"] = round(clv(e, p_seen), 4), round(clv(e, p_close), 4)
            done += 1
    return done


def _mean_by_game(items: list[dict], key: str) -> tuple[int, float | None]:
    """Partidos y mercados distintos y la media de `key` contando cada uno una vez (la media de sus líneas)."""
    groups: dict[tuple[str, str], list[float]] = defaultdict(list)
    for e in items:
        groups[(e["clave"].split("|")[0], e.get("kind") or "")].append(e[key])
    xs = [sum(v) / len(v) for v in groups.values()]
    return len(xs), (round(sum(xs) / len(xs), 4) if xs else None)


def _band(e: dict, rules: Rules) -> str:
    """«alta» o «baja»: en RULE_TYPES, si la señal cumplió la regla; en el resto, si su ventaja llegaba al mínimo."""
    if e["tipo"] in RULE_TYPES:
        return "alta" if _rule_price(e) is not None else "baja"
    return "alta" if e["ev"] >= rules.min_ev else "baja"


def _close_value(e: dict, band: str) -> float | None:
    """El CLV que cuenta en el resumen, con la probabilidad de cierre: el de la cuota de la regla en el tramo «alta»
    de RULE_TYPES; si no, el de la cuota de la señal. None si aún no hay cierre."""
    if "p_cierre" not in e:
        return None
    price = _rule_price(e) if band == "alta" and e["tipo"] in RULE_TYPES else e["cuota"]
    return clv({**e, "cuota": price}, e["p_cierre"])


def pinnacle_summary(log: dict, rules: Rules) -> dict:
    """Las señales comprobadas con Pinnacle, por tipo y tramo como `summary`: CLV medio frente al cierre de Pinnacle y,
    partidas según Pinnacle también viera ventaja en la cuota de la señal (`ev_pin` ≥ 0) o no, el CLV de cada grupo
    frente al cierre de bet365 (`clv`) y al de Pinnacle. n = partidos y mercados distintos. Los de Pinnacle son con la
    cuota de la primera vez que se vio la señal."""
    recent = [e for e in _recent(log) if "clv_pin" in e]
    rows = []
    for tipo in TYPES:
        for band in ("alta", "baja"):
            items = [e for e in recent if e["tipo"] == tipo and _band(e, rules) == band]
            if not items:
                continue
            n, mean = _mean_by_game(items, "clv_pin")
            row = {"clave": f"{tipo}|{band}", "nombre": _NAMES[tipo], "n": n, "senales": len(items), "clv_pin": mean}
            for name, part in (("confirma", [e for e in items if e["ev_pin"] >= 0]),
                               ("no_confirma", [e for e in items if e["ev_pin"] < 0])):
                with_close = [e for e in part if "clv" in e]
                row[name] = {"n": _mean_by_game(part, "clv_pin")[0], "clv_pin": _mean_by_game(part, "clv_pin")[1],
                             "clv": _mean_by_game(with_close, "clv")[1]}
            rows.append(row)
    pending = sum(1 for e in _recent(log) if "p_pin" not in e and not e.get("sin_pin"))
    return {"tipos": rows, "comprobadas": len(recent), "sin_pin": sum(1 for e in _recent(log) if e.get("sin_pin")),
            "pendientes": pending}


def _result_game(g: dict) -> dict:
    """La entrada de resultados.json como la espera `bets.grade`: en la NBA, los ids de equipo como enteros."""
    if g.get("deporte") == "futbol":
        return g
    out = {"quarters": None, "overtime": {}, **g}
    for k in ("pts", "quarters", "overtime", "max_lead", "max_lead_aprox"):
        if isinstance(out.get(k), dict):
            out[k] = {int(t): v for t, v in out[k].items()}
    return out


def _settle_bet(b: dict, start: pd.Timestamp, partidos: dict, now: pd.Timestamp) -> bool:
    """Liquida una apuesta pendiente de la app con el resultado (reglas de bet365, con la oferta +20 y el pago
    anticipado). Si en GIVE_UP no hay resultado, queda «sin resultado» y no cuenta. Si hay resultado pero no se puede
    comprobar la oferta (falta la jugada a jugada o el orden de los goles: `grade` da None, y solo pasa con apuestas
    que han perdido), cuenta como perdida: sacarla de los totales solo quitaría derrotas e inflaría el yield. True si
    ha cambiado."""
    if b.get("estado") != PENDING or now < start + SETTLE_AFTER:
        return False
    game = partidos.get(b["game_id"])
    try:
        info = json.loads(b["liquidacion"])
        res = grade(info, _result_game(game)) if game else None
        if res is None and game and now - start > GIVE_UP:
            plain = grade({**info, "early20": False, "early2": False}, _result_game(game))
            res = plain and (plain[0], f"{plain[1]} · sin datos para comprobar la oferta: se cuenta como {plain[0]}")
    except (KeyError, TypeError, ValueError):
        res = None
    if res is None:
        if now - start > GIVE_UP:
            b["estado"] = NO_RESULT
            return True
        return False
    b["estado"], b["detalle"] = res
    b["beneficio"] = (round(b["stake"] * (b["cuota"] - 1), 2) if res[0] == WON
                      else -b["stake"] if res[0] == LOST else 0.0)
    return True


def _bet_clv(e: dict) -> float | None:
    """CLV de la apuesta de la app: su cuota con la probabilidad de cierre de la señal."""
    return clv({**e, "cuota": e["apuesta"]["cuota"]}, e["p_cierre"]) if "p_cierre" in e else None


def _stats(items: list[tuple[dict, dict]]) -> dict:
    """Totales de una lista de (señal, apuesta) ordenada por inicio: yield = beneficio / apostado; caída = la mayor
    bajada de la banca (BANK + beneficio acumulado) desde su máximo."""
    done = [(e, b) for e, b in items if b["estado"] in (WON, LOST, VOID)]
    staked = sum(b["stake"] for _, b in done)
    profit = sum(b["beneficio"] for _, b in done)
    won = sum(b["estado"] == WON for _, b in done)
    lost = sum(b["estado"] == LOST for _, b in done)
    clvs = [c for e, _ in done if (c := _bet_clv(e)) is not None]
    cur = peak = BANK
    drop = 0.0
    for _, b in done:
        cur += b["beneficio"]
        peak = max(peak, cur)
        drop = max(drop, (peak - cur) / peak)
    return {"apuestas": len(items), "liquidadas": len(done), "ganadas": won, "perdidas": lost,
            "devueltas": len(done) - won - lost, "pendientes": sum(b["estado"] == PENDING for _, b in items),
            "en_juego": round(sum(b["stake"] for _, b in items if b["estado"] == PENDING), 2),
            "apostado": round(staked, 2), "beneficio": round(profit, 2),
            "yield": round(profit / staked, 4) if staked else None,
            "acierto": round(won / (won + lost), 4) if won + lost else None,
            "cuota_media": round(sum(b["cuota"] for _, b in done) / len(done), 2) if done else None,
            "clv": round(sum(clvs) / len(clvs), 4) if clvs else None,
            "esperado": round(sum(b["stake"] * b["ev"] for _, b in done), 2), "caida": round(drop, 4)}


def bank(log: dict) -> dict:
    """«La app con BANK €»: las apuestas que propuso la página, con su stake sobre BANK, liquidadas con el resultado.
    Banca, totales (`_stats`) en conjunto y por categoría (recomendada, explorar) y las últimas LAST_BETS."""
    items = sorted(((e, e["apuesta"]) for e in log["senales"] if e.get("apuesta")),
                   key=lambda x: (x[0]["inicio"], x[0]["clave"]))
    total = _stats(items)
    last = [{"partido": e.get("partido"), "seleccion": e.get("seleccion"), "mercado": e.get("mercado"),
             "inicio": e["inicio"], "categoria": b["categoria"], "cuota": b["cuota"], "stake": b["stake"],
             "estado": b["estado"], "beneficio": b.get("beneficio"), "detalle": b.get("detalle"),
             "clv": None if (c := _bet_clv(e)) is None else round(c, 4)}
            for e, b in reversed(items[-LAST_BETS:])]
    return {"banca_inicial": BANK, "banca": round(BANK + total["beneficio"], 2),
            "desde": min((b["propuesta"] for _, b in items), default=None), "total": total,
            "recomendada": _stats([x for x in items if x[1]["categoria"] == "recomendada"]),
            "explorar": _stats([x for x in items if x[1]["categoria"] == "explorar"]), "ultimas": last}


def _pct(x: float) -> str:
    return f"{x * 100:.0f} %"


def _state(xs: list[float], done: dict[str, str] | None = None) -> str:
    """«funciona», «no_funciona» o «midiendo» con los CLV por partido en orden de inicio. Solo se decide en las
    revisiones de CHECKPOINTS, con los n primeros partidos de cada una (lo que llegue después espera a la siguiente):
    «funciona» si n ≥ GRADUATE_N y la cota inferior (media − _Z · error típico) pasa de 0; «no_funciona» si la
    superior queda por debajo. _Z reparte ALPHA entre todos los grupos y revisiones (Bonferroni), así que el error
    de dar por buena una regla que no gana es como mucho ALPHA en todo el resumen. Una revisión que no decide
    mantiene lo de la anterior.

    `done` ({"20": estado, ...}, guardado en `revisiones`) es lo que decidió cada revisión cuando llegó: no se vuelve
    a hacer. Sin eso, al borrarse las señales de más de KEEP_DAYS los «n primeros» cambiarían cada día y cada revisión
    se repetiría con otra muestra, que es justo lo que la corrección no cubre."""
    done = {} if done is None else done
    state = "midiendo"
    for c in CHECKPOINTS:
        if str(c) not in done:
            if len(xs) < c:
                break
            part = xs[:c]
            mean = sum(part) / c
            half = _Z * (sum((x - mean) ** 2 for x in part) / (c - 1)) ** 0.5 / c ** 0.5
            done[str(c)] = ("funciona" if c >= GRADUATE_N and mean - half > 0
                            else "no_funciona" if mean + half < 0 else "midiendo")
        if done[str(c)] != "midiendo":
            state = done[str(c)]
    return state


def summary(log: dict, rules: Rules) -> dict:
    """CLV por tipo y tramo («Qué funciona»): n = partidos y mercados distintos (la media de sus líneas), CLV medio,
    intervalo del 95 % (aproximación normal, descriptivo: se recalcula cada día) y estado según `_state`."""
    groups: dict[tuple[str, str], dict[tuple[str, str], list]] = defaultdict(lambda: defaultdict(list))
    recent = _recent(log)
    for e in recent:
        if "clv" in e:
            band = _band(e, rules)
            if (v := _close_value(e, band)) is not None:
                groups[(e["tipo"], band)][(e["clave"].split("|")[0], e.get("kind") or "")].append((e["inicio"], v))
    rows = []
    for tipo in TYPES:
        for band in ("alta", "baja"):
            clusters = groups.get((tipo, band))
            if not clusters:
                continue
            ordered = sorted(clusters.values(), key=lambda v: min(t for t, _ in v))
            xs = [sum(x for _, x in v) / len(v) for v in ordered]
            n, mean = len(xs), sum(xs) / len(xs)
            ic = None
            if n >= 2:
                sd = (sum((x - mean) ** 2 for x in xs) / (n - 1)) ** 0.5
                half = 1.96 * sd / n ** 0.5
                ic = [round(mean - half, 4), round(mean + half, 4)]
            if tipo in RULE_TYPES:
                rng = (f"cumple la regla: ventaja desde {_pct(rules.min_ev)} y sus filtros" if band == "alta"
                       else f"ventaja desde {_pct(EXPLORE_MIN_EV)} sin cumplir la regla")
            else:
                rng = (f"ventaja desde {_pct(rules.min_ev)}" if band == "alta"
                       else f"ventaja de {_pct(EXPLORE_MIN_EV)} a {_pct(rules.min_ev)}")
            done = log.setdefault("revisiones", {}).setdefault(f"{tipo}|{band}", {})
            rows.append({"clave": f"{tipo}|{band}", "nombre": _NAMES[tipo], "rango": rng,
                         "nota": _NOTES.get((tipo, band), ""),
                         "n": n, "senales": sum(len(v) for v in clusters.values()), "clv": round(mean, 4), "ic": ic,
                         "estado": _state(xs, done)})
    pending = sum(1 for e in recent if "clv" not in e and not e.get("sin_cierre"))
    first = min((e["visto"] for e in recent), default=None)
    return {"desde": first, "tipos": rows, "pendientes": pending, "total": len(recent), "banca": bank(log),
            "pinnacle": pinnacle_summary(log, rules)}


def _recent(log: dict) -> list[dict]:
    """Las señales de los últimos KEEP_DAYS antes de la última grabación: las que tienen apuesta se guardan siempre,
    pero el resumen por tipo mira el mismo periodo para todas."""
    if not log.get("generado"):
        return list(log["senales"])
    cutoff = pd.Timestamp(log["generado"]) - pd.Timedelta(days=KEEP_DAYS)
    return [e for e in log["senales"] if pd.Timestamp(e["inicio"]) >= cutoff]

