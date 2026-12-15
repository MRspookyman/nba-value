"""Cruza las cuotas de la casa (bet365) con las de la referencia sharp (Betfair Exchange) para medir el valor.

La probabilidad de cada selección es la de la referencia sin margen; en el Ganador de la NBA se suma lo que añade la
oferta +20 de bet365. No hay modelo propio: en los backtests acertaba menos que el mercado (ESTUDIO.md).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from collections import Counter
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

import pandas as pd

from .injuries import Injury
from .markets import MarketSpec, classify
from .nba_data import match_team
from .probability import devig, devig_mid, expected_value, kelly

# Hora de España (la de la página y los registros), con sus cambios de horario: en la nube, TZ=Europe/Madrid
LOCAL_TZ = ZoneInfo(os.environ.get("TZ") or "Europe/Madrid")


@dataclass
class GameContext:
    fixture_id: str
    start: pd.Timestamp
    team: dict[int, int]  # slot (1/2 = participant1/participant2) -> team_id NBA
    name: dict[int, str]  # slot -> nombre
    home_slot: int
    label: str
    game_id: str = ""  # id NBA (para liquidar con los resultados)
    injuries: dict[int, list[Injury]] = field(default_factory=dict)  # team_id -> bajas (parte de ESPN)


@dataclass
class ValueSettings:
    kelly_fraction: float
    bankroll: float
    spread_sign: int = 1  # +1: el hándicap del catálogo aplica al resultado "1" (participant1)
    early_payout: bool = False  # oferta +20 de bet365 en el ganador NBA (NBA_OFERTA_20)


@dataclass
class RunStats:
    counts: Counter = field(default_factory=Counter)
    warnings: list[str] = field(default_factory=list)


# Oferta "20 puntos de ventaja - NBA" de bet365: la apuesta sencilla al ganador se paga si el equipo llega a +20 en
# algún momento, aunque luego pierda. Probabilidad de ese caso (ir +20 y perder) según la cuota, medida con
# 2.547 partidos con jugada a jugada de ESPN y cuota de cierre (2022-23, 2025-26 y 2026-27; ver ESTUDIO.md).
EARLY_PAYOUT_LEAD = 20
EARLY_PAYOUT_P = ((1.3, 0.0079), (1.6, 0.0080), (2.0, 0.0115), (2.5, 0.0152), (3.5, 0.0165), (5.0, 0.0163),
                  (8.0, 0.0071), (math.inf, 0.0101))


def early_payout_prob(price: float) -> float:
    """P(el equipo llega a +20 y aun así pierde): lo que la oferta añade a la probabilidad de cobrar."""
    return next(p for top, p in EARLY_PAYOUT_P if price <= top)


def build_contexts(fixtures: list[dict], participants: dict[str, str], sched: pd.DataFrame, teams: pd.DataFrame,
                   now: pd.Timestamp, hours_ahead: float, stats: RunStats,
                   injuries: dict[int, list[Injury]] | None = None) -> dict[str, GameContext]:
    """Partidos de bet365 que empiezan en las próximas `hours_ahead` horas, emparejados con el calendario de la NBA
    (para liquidarlos con el resultado oficial) y con las bajas de cada equipo."""
    injuries = injuries or {}
    ctxs: dict[str, GameContext] = {}
    horizon = now + pd.Timedelta(hours=hours_ahead)
    for f in fixtures:
        start = pd.Timestamp(f["startTime"])
        if f.get("statusId", 0) != 0 or not (now <= start <= horizon):
            continue
        names = {s: participants.get(str(f[f"participant{s}Id"])) or f.get(f"participant{s}Name") for s in (1, 2)}
        team = {s: match_team(names[s], teams) if names[s] else None for s in (1, 2)}
        if None in team.values():
            stats.warnings.append(f"Equipos no reconocidos en {f['fixtureId']}: {names}")
            continue
        pair = {team[1], team[2]}
        cand = sched[(sched["home_id"].isin(pair)) & (sched["away_id"].isin(pair))
                     & ((sched["start_utc"] - start).abs() < pd.Timedelta(hours=12))]
        if cand.empty:
            stats.warnings.append(f"Sin partido en el calendario NBA para {names[1]} - {names[2]} ({start})")
            continue
        game = cand.iloc[0]
        home, away = int(game["home_id"]), int(game["away_id"])
        ctxs[f["fixtureId"]] = GameContext(
            fixture_id=f["fixtureId"], start=start, team=team, name=names,
            home_slot=1 if home == team[1] else 2, label=f"{game['away_tri']} @ {game['home_tri']}",
            game_id=str(game["game_id"]), injuries={t: injuries.get(t, []) for t in (home, away)},
        )
    return ctxs


# ------------------------------------------------------------- referencia
# Margen máximo (suma de probabilidades implícitas) para fiarse de un mercado. En las bolsas y mercados de
# predicción solo vemos el precio de compra de cada lado; en líneas sin liquidez son órdenes de relleno
# (1.01 / 6.25, suma ~1.14) que empujan cualquier probabilidad hacia el 50 %. Un mercado líquido suma ≤ 1.05.
REF_MAX_OVERROUND = 1.06
BOOK_MAX_OVERROUND = 1.15  # bet365: ~1.07 en líneas principales, más en las alternativas
# Mercados de predicción con poca liquidez: un precio suelto puede ser ruido. Solo se usan si su probabilidad
# coincide (± THIN_REF_MAX_GAP) con la de la propia casa sin margen en esa misma línea; si se aleja, se ignoran.
THIN_REFS = ("kalshi", "polymarket")
THIN_REF_MAX_GAP = 0.03
# Una cuota ≤ 1.02 en un lado es una orden de relleno (bolsas y mercados de predicción) o una línea ya decidida:
# hace que el margen parezca razonable (14.7 + 1.01 suma 1.058) sin que haya precio real del otro lado.
FILLER_PRICE = 1.02


def is_thin_ref(slug: str) -> bool:
    return slug.split("+", 1)[0] in THIN_REFS


# Bolsas de apuestas: en sus mercados de dos resultados el precio justo es el punto medio entre comprar y vender cada
# lado (`devig_mid`), no el reparto proporcional del margen de una casa de apuestas (15/12/2026).
EXCHANGES = ("betfair-ex",)


def is_exchange(slug: str) -> bool:
    return slug.split("+", 1)[0] in EXCHANGES


def ref_fair(ref_market: dict | None, player_key: str, catalog: dict,
             max_overround: float = BOOK_MAX_OVERROUND, exchange: bool = False) -> dict[str, float] | None:
    """Probabilidades justas (sin margen) de un mercado completo, excluyente y con margen razonable. De una bolsa
    (`exchange`) con dos resultados, el punto medio de cada lado (`devig_mid`); si no, el reparto proporcional."""
    if not ref_market or not ref_market.get("marketActive", True):
        return None
    prices: dict[str, float] = {}
    for oid, oc in ref_market.get("outcomes", {}).items():
        pl = (oc.get("players") or {}).get(player_key)
        if pl and pl.get("active") and pl.get("price", 0) > FILLER_PRICE:
            prices[oid] = pl["price"]
    if len(prices) != len(catalog["outcomes"]) or len(prices) < 2:
        return None
    overround = sum(1 / p for p in prices.values())
    if not 0.98 <= overround <= max_overround:
        return None
    fair = (devig_mid if exchange else devig)(list(prices.values()))
    return dict(zip(prices.keys(), fair))


def exchange_depth(pl: dict | None) -> dict[str, float]:
    """Dinero de la bolsa en una selección, del libro de órdenes que OddsPapi da con cada precio de Betfair
    (exchangeMeta): `bf_dinero`, lo que se puede apostar a favor a la mejor cuota; `bf_venta`, la mejor cuota en contra
    (lay) y `bf_dinero_venta`, su dinero. Vacío si no hay libro. Sin las órdenes de relleno (cuota ≤ 1,02 o 1000)."""
    meta = (pl or {}).get("exchangeMeta") or {}
    side = lambda key: [x for x in meta.get(key) or [] if FILLER_PRICE < float(x.get("price") or 0) < 1000]
    out: dict[str, float] = {}
    if back := side("availableToBack"):
        out["bf_dinero"] = round(float(max(back, key=lambda x: float(x["price"])).get("size") or 0), 2)
    if lay := side("availableToLay"):
        best = min(lay, key=lambda x: float(x["price"]))
        out.update(bf_venta=float(best["price"]), bf_dinero_venta=round(float(best.get("size") or 0), 2))
    return out


def market_prices(market: dict | None, player_key: str) -> dict[str, float]:
    """{outcomeId: cuota} activas de un mercado (sin quitar el margen)."""
    out = {}
    for oid, oc in ((market or {}).get("outcomes") or {}).items():
        pl = (oc.get("players") or {}).get(player_key)
        if pl and pl.get("active") and pl.get("price", 0) > FILLER_PRICE:
            out[str(oid)] = float(pl["price"])
    return out


def check_spread_sign(fixtures: list[dict], slug: str, markets: dict[str, dict]) -> tuple[int, int, int]:
    """Comprueba con el favorito del moneyline qué lado lleva el hándicap del catálogo.

    Devuelve (signo, coincidencias, discrepancias). Si el favorito suele llevar hándicap positivo
    en el resultado "1", la convención está invertida y el signo es -1.
    """
    agree = disagree = 0
    for f in fixtures:
        mk = ((f.get("bookmakerOdds") or {}).get(slug) or {}).get("markets") or {}
        ml = sp = None
        for mid, data in mk.items():
            cat = markets.get(mid)
            if not cat or cat.get("period") != "result":
                continue
            names = {str(o["outcomeId"]): o["outcomeName"] for o in cat["outcomes"]}
            price = {names.get(oid): (oc.get("players") or {}).get("0", {}) for oid, oc in data.get("outcomes", {}).items()}
            if cat["marketType"] == "moneyline" and price.get("1") and price.get("2"):
                ml = 1 if price["1"].get("price", 0) < price["2"].get("price", 0) else 2
            if cat["marketType"] == "spreads" and (price.get("1") or {}).get("mainLine") and cat.get("handicap"):
                sp = float(cat["handicap"])
        if ml and sp:
            if (ml == 1) == (sp < 0):
                agree += 1
            else:
                disagree += 1
    return (-1 if disagree > agree and disagree >= 3 else 1), agree, disagree


# ------------------------------------------------------------------ motor
def evaluate(bet_fixtures: list[dict], bet_slug: str, refs: list[tuple[str, list[dict]]],
             markets: dict[str, dict], ctxs: dict[str, GameContext], settings: ValueSettings,
             stats: RunStats) -> pd.DataFrame:
    """Valora cada cuota de la casa con la primera referencia (en orden) que tenga un precio válido para esa
    selección. Sin referencia no hay probabilidad y la cuota no se valora: las props de jugadores, los cuartos y las
    mitades no tienen precio en Betfair."""
    ref_by_id = [(slug, {f["fixtureId"]: (((f.get("bookmakerOdds") or {}).get(slug) or {}).get("markets") or {})
                         for f in fixtures}) for slug, fixtures in refs]
    rows = []
    for f in bet_fixtures:
        ctx = ctxs.get(f["fixtureId"])
        book = (f.get("bookmakerOdds") or {}).get(bet_slug)
        if ctx is None or not book or book.get("suspended") or book.get("bookmakerIsActive") is False:
            continue
        book_markets = book.get("markets") or {}
        ref_markets = [(slug, r[f["fixtureId"]]) for slug, r in ref_by_id if r.get(f["fixtureId"])]
        warning = _game_doubts(ctx)
        for mid, mk in book_markets.items():
            cat = markets.get(mid)
            if cat is None or not mk.get("marketActive", True):
                stats.counts["mercado desconocido/inactivo"] += 1
                continue
            if cat.get("playerProp"):
                stats.counts["prop de jugador (sin referencia)"] += 1
                continue
            spec = classify(cat)
            names = {str(o["outcomeId"]): o["outcomeName"] for o in cat["outcomes"]}
            for oid, oc in (mk.get("outcomes") or {}).items():
                for pkey, pl in (oc.get("players") or {}).items():
                    price = pl.get("price") or 0
                    if not pl.get("active") or price <= 1:
                        continue
                    outcome = names.get(oid, oid)
                    fair, fair_book, ref_check = None, "", ""
                    ref_prices: dict[str, float] = {}
                    depth: dict[str, float] = {}
                    book_fair = (ref_fair(mk, pkey, cat, BOOK_MAX_OVERROUND) or {}).get(oid)
                    for slug, rm in ref_markets:
                        cand = (ref_fair(rm.get(mid), pkey, cat, REF_MAX_OVERROUND, is_exchange(slug))
                                or {}).get(oid)
                        if cand is None:
                            continue
                        if is_thin_ref(slug):
                            if book_fair is not None and abs(cand - book_fair) > THIN_REF_MAX_GAP:
                                stats.counts[f"referencia ignorada: {slug} se aleja de {bet_slug}"] += 1
                                continue
                            ref_check = "confirmada" if book_fair is not None else "sin contrastar"
                        else:
                            ref_check = "sharp"
                        fair, fair_book = cand, slug
                        ref_prices = market_prices(rm.get(mid), pkey)
                        depth = exchange_depth((((rm.get(mid) or {}).get("outcomes") or {}).get(oid) or {})
                                               .get("players", {}).get(pkey))
                        break
                    if fair is None:
                        stats.counts["sin referencia"] += 1
                        continue
                    row = _price_row(ctx, cat, spec, outcome, price, fair, settings)
                    row["casa_ref"] = fair_book
                    # Cuotas de la referencia (esta selección y la contraria) para enseñar el cálculo en la página
                    row["cuota_ref"] = ref_prices.get(oid)
                    row["cuota_ref_otra"] = next((v for k, v in ref_prices.items() if k != oid), None) \
                        if len(ref_prices) == 2 else None
                    own = market_prices(mk, pkey)
                    row["cuota_otra"] = next((v for k, v in own.items() if k != oid), None) if len(own) == 2 else None
                    row["ref_fiable"] = ref_check
                    row.update(depth)
                    row["p_casa"] = book_fair
                    row["aviso"] = warning
                    stats.counts["valorado"] += 1
                    row["link"] = book.get("fixturePath") or ""
                    settle = _settle_info(ctx, cat, spec, outcome, settings.spread_sign)
                    if row["p_extra"]:
                        settle["early20"] = True
                    row.update({
                        "id": pick_id(f["fixtureId"], mid, oid, pkey), "bookmaker": bet_slug,
                        "fixture_id": f["fixtureId"], "market_id": mid, "outcome_id": oid, "player_key": pkey,
                        "game_id": ctx.game_id, "inicio_utc": ctx.start.isoformat(),
                        "liquidacion": json.dumps(settle),
                    })
                    rows.append(row)
    return pd.DataFrame(rows)


def winner_market(fixtures: list[dict], slug: str, markets: dict[str, dict]) -> tuple[str, tuple[str, str]] | None:
    """El ganador del partido con prórroga de la casa en el catálogo de OddsPapi: (marketId, (outcomeId de
    participant1, de participant2)); None si la casa no lo tiene en ningún partido."""
    for f in fixtures:
        for mid in ((f.get("bookmakerOdds") or {}).get(slug) or {}).get("markets") or {}:
            cat = markets.get(mid)
            spec = classify(cat) if cat and not cat.get("playerProp") else None
            if spec and spec.kind == "moneyline" and spec.period == "game" and spec.overtime:
                ids = {o["outcomeName"]: str(o["outcomeId"]) for o in cat["outcomes"]}
                if "1" in ids and "2" in ids:
                    return mid, (ids["1"], ids["2"])
    return None


def pinnacle_columns(df: pd.DataFrame, pin: list[dict], markets: dict[str, dict]) -> pd.DataFrame:
    """`p_pin_vivo` y `ev_pin_vivo`: Pinnacle sin margen al decidir (y el EV con su probabilidad y la oferta), en las
    filas que tiene `pin` (partidos con la forma de OddsPapi). Solo se apuntan, para medir si confirmar con Pinnacle
    mejora la regla; no deciden nada."""
    if df.empty or not pin:
        return df
    fair: dict[tuple[str, str, str], float] = {}
    for f in pin:
        for slug_odds in (f.get("bookmakerOdds") or {}).values():
            for mid, mk in (slug_odds.get("markets") or {}).items():
                for oid, p in (ref_fair(mk, "0", markets[mid], REF_MAX_OVERROUND) or {}).items():
                    fair[(str(f["fixtureId"]), str(mid), str(oid))] = p
    p_pin = [fair.get((str(a), str(b), str(c))) for a, b, c in zip(df["fixture_id"], df["market_id"], df["outcome_id"])]
    df["p_pin_vivo"] = pd.Series(p_pin, index=df.index, dtype=float)
    df["ev_pin_vivo"] = [expected_value(min(p + extra, 1.0), 0.0, price) if p is not None else None
                         for p, extra, price in zip(p_pin, df["p_extra"], df["cuota"])]
    return df


def _game_doubts(ctx: GameContext) -> str:
    """Jugadores importantes en duda (parte de ESPN): la cuota se moverá cuando se sepa si juegan."""
    doubts = [i for lst in ctx.injuries.values() for i in lst if not i.is_out and i.impact >= 1.5]
    return "Duda: " + ", ".join(f"{i.player} ({i.status})" for i in doubts) if doubts else ""


def pick_id(fixture_id: str, market_id: str, outcome_id: str, player_key: str) -> str:
    """Identificador corto y estable de una selección (igual en todos los informes)."""
    return hashlib.sha1(f"{fixture_id}|{market_id}|{outcome_id}|{player_key}".encode()).hexdigest()[:6]


def _settle_info(ctx: GameContext, cat: dict, spec: MarketSpec | None, outcome: str, spread_sign: int) -> dict:
    """Lo necesario para liquidar la apuesta con el resultado oficial; kind='manual' si no se sabe."""
    if spec is None:
        return {"kind": "manual"}
    home, away = ctx.team[ctx.home_slot], ctx.team[3 - ctx.home_slot]
    info = {"kind": spec.kind, "period": spec.period, "ot": spec.overtime, "line": spec.line, "outcome": outcome,
            "home": int(home), "away": int(away)}
    if outcome in ("1", "2"):
        info["team"] = int(ctx.team[int(outcome)])
        if spec.kind == "spread":
            info["line"] = spread_sign * spec.line if outcome == "1" else -spread_sign * spec.line
    if spec.kind == "team_total":
        info["team"] = int(ctx.team[spec.team])
    return info


def _price_row(ctx: GameContext, cat: dict, spec: MarketSpec | None, outcome: str, price: float, fair: float,
               s: ValueSettings) -> dict:
    """Fila de una selección con la probabilidad de la referencia. En las líneas enteras de hándicap y totales el
    empate devuelve la apuesta: `fair` es entonces la probabilidad de ganar si no hay empate, y el EV, el de esos
    casos (el real es algo menor, unos 3 céntimos por cada euro de EV)."""
    # Oferta +20: cobra también si el equipo va +20 y pierde (solo ganador del partido con prórroga, pre-partido).
    # bet365 la renueva cada pocos meses: está siempre, salvo que NBA_OFERTA_20=0
    extra = early_payout_prob(price) if s.early_payout and spec is not None and spec.kind == "moneyline" \
        and spec.period == "game" and spec.overtime and outcome in ("1", "2") else 0.0
    p_paid = min(fair + extra, 1.0)
    return {
        "inicio": ctx.start.tz_convert(LOCAL_TZ).strftime("%d/%m %H:%M"),
        "partido": ctx.label,
        "mercado": cat["marketName"],
        "seleccion": _selection_label(ctx, cat, spec, outcome, s.spread_sign),
        "cuota": price,
        "p_ref": fair,
        "p": fair,
        "p_push": 0.0,
        "p_extra": p_paid - fair,
        "cuota_justa": 1 / p_paid if p_paid > 0 else math.inf,
        "EV": expected_value(p_paid, 0.0, price),
        "stake": round(s.bankroll * s.kelly_fraction * kelly(p_paid, 0.0, price), 2),
    }


def _selection_label(ctx: GameContext, cat: dict, spec: MarketSpec | None, outcome: str, spread_sign: int) -> str:
    team = {"1": ctx.name[1], "2": ctx.name[2], "X": "Empate"}
    line = float(cat.get("handicap") or 0)
    if spec and spec.kind == "spread" and outcome in ("1", "2"):
        h = spread_sign * line if outcome == "1" else -spread_sign * line
        return f"{team[outcome]} {h:+g}"
    if spec and spec.kind == "team_total":
        return f"{ctx.name[spec.team]} {outcome} {line:g}"
    if outcome in ("Over", "Under"):
        return f"{outcome} {line:g}"
    return team.get(outcome, outcome)
