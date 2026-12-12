"""Cruza las cuotas de la casa (bet365) con el modelo y con las referencias sharp para medir el valor."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

from .injuries import Injury, team_impact
from .injuries import OWN_SHARE as INJURY_OWN_SHARE
from .context import TeamContext
from .lineup import Lineups, blend_margin
from .markets import PERIOD_FRACTION, MarketSpec, classify
from .matchup import MatchupStats
from .nba_data import match_team
from .player_model import STAT_COLUMNS, PlayerModel
from .probability import CountDist, devig, expected_value, kelly, norm_cdf, normal_between, over_integer_normal
from .team_model import OT_SHARE, GamePrediction, TeamModel

LOCAL_TZ = datetime.now().astimezone().tzinfo

_LADDER_RE = re.compile(r"^(\d+)\+$")
STAT_LABEL = {
    "points": "puntos", "rebounds": "rebotes", "assists": "asistencias", "3pointers": "triples",
    "steals": "robos", "blocks": "tapones", "turnovers": "pérdidas", "ptsassreb": "pts+reb+ast",
    "ptsreb": "pts+reb", "ptsass": "pts+ast", "assreb": "ast+reb", "stlblo": "robos+tapones",
    "doubledouble": "doble-doble", "tripletriple": "triple-doble",
}


@dataclass
class GameContext:
    fixture_id: str
    start: pd.Timestamp
    team: dict[int, int]  # slot (1/2 = participant1/participant2) -> team_id NBA
    name: dict[int, str]  # slot -> nombre
    home_slot: int
    pred: GamePrediction  # con el ajuste por lesiones
    label: str
    base_pred: GamePrediction | None = None  # sin ajuste por lesiones
    game_id: str = ""  # id NBA (para liquidar con los resultados)
    date_et: pd.Timestamp | None = None
    injuries: dict[int, list[Injury]] = field(default_factory=dict)  # team_id -> bajas
    injury_adj: dict[int, float] = field(default_factory=dict)  # team_id -> puntos de margen perdidos

    def injury_of(self, pid: int) -> Injury | None:
        return next((i for lst in self.injuries.values() for i in lst if i.player_id == pid), None)


@dataclass
class ValueSettings:
    model_weight: float
    kelly_fraction: float
    bankroll: float
    spread_sign: int = 1  # +1: el hándicap del catálogo aplica al resultado "1" (participant1)
    early_payout: bool = False  # oferta de bet365: el ganador NBA se paga si el equipo llega a +20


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


def adjust_for_injuries(pred: GamePrediction, home: int, away: int, injuries: dict[int, list[Injury]],
                        lineups: Lineups | None = None) -> tuple[GamePrediction, dict[int, float]]:
    """Resta a cada equipo el impacto de sus bajas (OWN_SHARE baja su anotación y el resto sube la del rival) y,
    si hay modelo de alineaciones, mezcla el margen con el suyo (mismo total)."""
    adj = {t: team_impact(injuries.get(t, [])) for t in (home, away)}
    hp = pred.home_pts - INJURY_OWN_SHARE * adj[home] + (1 - INJURY_OWN_SHARE) * adj[away]
    ap = pred.away_pts - INJURY_OWN_SHARE * adj[away] + (1 - INJURY_OWN_SHARE) * adj[home]
    if lineups is not None:
        hp, ap = blend_margin(hp, ap, lineups.margin(home, away, injuries))
    return GamePrediction(hp, ap, pred.sd, pred.rho), adj


def build_contexts(fixtures: list[dict], participants: dict[str, str], sched: pd.DataFrame, teams: pd.DataFrame,
                   model: TeamModel, now: pd.Timestamp, hours_ahead: float, stats: RunStats,
                   injuries: dict[int, list[Injury]] | None = None,
                   lineups: Lineups | None = None) -> dict[str, GameContext]:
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
        home_slot = 1 if game["home_id"] == team[1] else 2
        try:
            pred = model.predict(int(game["home_id"]), int(game["away_id"]), game["date_et"])
        except KeyError:
            stats.warnings.append(f"Sin datos de modelo para {names[1]} - {names[2]}")
            continue
        home, away = int(game["home_id"]), int(game["away_id"])
        adjusted, adj = adjust_for_injuries(pred, home, away, injuries, lineups)
        ctxs[f["fixtureId"]] = GameContext(
            fixture_id=f["fixtureId"], start=start, team=team, name=names, home_slot=home_slot, pred=adjusted,
            label=f"{game['away_tri']} @ {game['home_tri']}", base_pred=pred,
            game_id=str(game["game_id"]), date_et=game["date_et"],
            injuries={t: injuries.get(t, []) for t in (home, away)}, injury_adj=adj,
        )
    return ctxs


# --------------------------------------------------------------------- modelo
def _slot_dist(ctx: GameContext, spec: MarketSpec) -> tuple[dict[int, float], float, float]:
    """Medias por slot, sd por equipo y correlación para el periodo del mercado."""
    p = ctx.pred
    frac = PERIOD_FRACTION[spec.period]
    # El modelo se ajusta con marcadores finales, que ya incluyen las prórrogas: su media es
    # tiempo reglamentario + prórroga esperada. Se separa la parte reglamentaria y la prórroga solo se suma
    # en los mercados que la incluyen (antes se sumaba dos veces e inflaba los totales).
    ot = p.p_overtime * OT_SHARE
    home, away = p.home_pts / (1 + ot) * frac, p.away_pts / (1 + ot) * frac
    if spec.overtime and spec.period in ("game", "h2", "q4"):
        home, away = home + ot * p.home_pts / (1 + ot), away + ot * p.away_pts / (1 + ot)
    mu = {ctx.home_slot: home, 3 - ctx.home_slot: away}
    return mu, p.sd * math.sqrt(frac), p.rho


def team_market_probs(spec: MarketSpec, outcome: str, ctx: GameContext, spread_sign: int) -> tuple[float, float] | None:
    mu, sd, rho = _slot_dist(ctx, spec)
    m = mu[1] - mu[2]
    sd_m = sd * math.sqrt(2 * (1 - rho))
    if spec.kind == "moneyline":
        if spec.overtime and spec.period == "game":
            p1, push = norm_cdf(m / sd_m), 0.0  # la prórroga deshace el empate
        else:
            p1, push = 1 - norm_cdf((0.5 - m) / sd_m), normal_between(m, sd_m, -0.5, 0.5)
        return {"1": (p1, push), "2": (1 - p1 - push, push)}.get(outcome)
    if spec.kind == "1x2":
        draw = normal_between(m, sd_m, -0.5, 0.5)
        p1 = 1 - norm_cdf((0.5 - m) / sd_m)
        return {"1": (p1, 0.0), "X": (draw, 0.0), "2": (1 - p1 - draw, 0.0)}.get(outcome)
    if spec.kind == "spread":
        h1 = spread_sign * spec.line  # hándicap del participant1
        if outcome == "1":
            return over_integer_normal(m, sd_m, -h1)
        if outcome == "2":
            return over_integer_normal(-m, sd_m, h1)
        return None
    if spec.kind in ("total", "team_total"):
        if spec.kind == "total":
            mean, sdev = mu[1] + mu[2], sd * math.sqrt(2 * (1 + rho))
        else:
            mean, sdev = mu[spec.team], sd
        over, push = over_integer_normal(mean, sdev, spec.line)
        return {"Over": (over, push), "Under": (1 - over - push, push)}.get(outcome)
    if spec.kind == "oddeven":
        return (0.5, 0.0) if outcome in ("Odd", "Even") else None
    return None


def player_market_probs(spec: MarketSpec, outcome: str, pid: int, scale: float,
                        players: PlayerModel) -> tuple[float, float] | None:
    """`scale` ajusta la media del jugador por lo que concede la defensa rival en esa estadística."""
    if spec.kind == "player_yesno":
        p = players.p_multi_double(pid, 2 if spec.stat == "doubledouble" else 3)
        if p is None:
            return None
        return {"Yes": (p, 0.0), "No": (1 - p, 0.0)}.get(outcome)
    dist = players.dist(pid, spec.stat, scale)
    return count_outcome(dist, spec, outcome) if dist else None


def count_outcome(dist: CountDist, spec: MarketSpec, outcome: str) -> tuple[float, float] | None:
    """(P(gana), P(push)) de una selección de jugador (over/under, escalera "k+" o exacto) bajo `dist`."""
    if spec.kind == "player_ou":
        over, push = dist.over(spec.line)
        return {"Over": (over, push), "Under": (1 - over - push, push)}.get(outcome)
    m = _LADDER_RE.match(outcome)
    if m:
        return dist.p_at_least(int(m.group(1))), 0.0
    if outcome.isdigit():  # resultado exacto ("0")
        return dist.pmf(int(outcome)), 0.0
    return None


def implied_dist(base: CountDist, line: float, p_over: float) -> CountDist:
    """Distribución con la dispersión del modelo cuya media reproduce el P(over) del mercado en `line`."""
    ratio = max(base.var / base.mean, 1.0) if base.mean > 0 else 1.0
    lo, hi = 1e-3, 4 * max(base.mean, line) + 10
    for _ in range(50):
        mid = (lo + hi) / 2
        if CountDist(mid, mid * ratio).over(line)[0] < p_over:
            lo = mid
        else:
            hi = mid
    mean = (lo + hi) / 2
    return CountDist(mean, mean * ratio)


def market_anchor(book_markets: dict, markets: dict[str, dict], pkey: str, stat: str,
                  max_overround: float) -> tuple[float, float] | None:
    """Línea principal del jugador (over/under con ambos lados): (línea, P(over) sin margen) más cercana al 50 %.

    Solo valen líneas con P(over) entre ANCHOR_MIN_P y 1 − ANCHOR_MIN_P: una línea de cola (p. ej. 9.5 rebotes al
    6 %) apenas dice nada de la media, y forzar la media a reproducirla dispara las probabilidades del resto."""
    best = None
    for mid, mk in book_markets.items():
        cat = markets.get(mid)
        if not cat or not cat.get("playerProp"):
            continue
        spec = classify(cat)
        if spec is None or spec.kind != "player_ou" or spec.stat != stat:
            continue
        fair = ref_fair(mk, pkey, cat, max_overround)
        if not fair:
            continue
        over_oid = next(str(o["outcomeId"]) for o in cat["outcomes"] if o["outcomeName"] == "Over")
        p = fair.get(over_oid)
        if p is not None and ANCHOR_MIN_P <= p <= 1 - ANCHOR_MIN_P \
                and (best is None or abs(p - 0.5) < abs(best[1] - 0.5)):
            best = (spec.line, p)
    return best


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
ANCHOR_MIN_P = 0.25


def is_thin_ref(slug: str) -> bool:
    return slug.split("+", 1)[0] in THIN_REFS


def ref_fair(ref_market: dict | None, player_key: str, catalog: dict,
             max_overround: float = BOOK_MAX_OVERROUND) -> dict[str, float] | None:
    """Probabilidades justas (sin margen) de un mercado completo, excluyente y con margen razonable."""
    if not ref_market or not ref_market.get("marketActive", True):
        return None
    outcome_names = [o["outcomeName"] for o in catalog["outcomes"]]
    if any(_LADDER_RE.match(n) for n in outcome_names):
        return None  # escalera "1+, 2+, ...": resultados no excluyentes, no se puede quitar el margen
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
    fair = devig(list(prices.values()))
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
def _ou_index(markets: dict[str, dict]) -> dict[tuple[str, float], str]:
    """(estadística, línea) -> marketId del over/under de jugador, para valorar las escaleras "k+"."""
    return {(m["marketType"].split("-", 1)[1], float(m.get("handicap") or 0)): mid for mid, m in markets.items()
            if m.get("marketType", "").startswith("playertotals-") and m.get("period") == "result"}


def fair_prob(book_markets: dict, mid: str, oid: str, pkey: str, outcome: str, cat: dict,
              markets: dict[str, dict], ou_index: dict[tuple[str, float], str], max_overround: float) -> float | None:
    """Probabilidad sin margen de una selección según las cuotas de una casa.

    Las escaleras de jugador ("4+") no son excluyentes: se valoran con el Over 3.5 equivalente.
    """
    ladder = _LADDER_RE.match(outcome)
    if ladder and cat.get("playerProp"):
        ou_mid = ou_index.get((cat["marketType"].split("-", 1)[1], int(ladder.group(1)) - 0.5))
        if ou_mid is None:
            return None
        ou_cat = markets[ou_mid]
        over_oid = next(str(o["outcomeId"]) for o in ou_cat["outcomes"] if o["outcomeName"] == "Over")
        return (ref_fair(book_markets.get(ou_mid), pkey, ou_cat, max_overround) or {}).get(over_oid)
    return (ref_fair(book_markets.get(mid), pkey, cat, max_overround) or {}).get(oid)


def evaluate(bet_fixtures: list[dict], bet_slug: str, refs: list[tuple[str, list[dict]]],
             markets: dict[str, dict], ctxs: dict[str, GameContext], players: PlayerModel, matchup: MatchupStats,
             settings: ValueSettings, stats: RunStats) -> pd.DataFrame:
    """Valora cada cuota de la casa. Probabilidad de mercado: la primera referencia (en orden) con un precio
    válido para esa selección; si ninguna, las cuotas de la propia casa sin margen (solo para moderar al
    modelo, nunca por sí solas). Las props de jugadores que están de baja se descartan."""
    ref_by_id = [(slug, {f["fixtureId"]: (((f.get("bookmakerOdds") or {}).get(slug) or {}).get("markets") or {})
                         for f in fixtures}) for slug, fixtures in refs]
    ou_index = _ou_index(markets)
    rows = []
    for f in bet_fixtures:
        ctx = ctxs.get(f["fixtureId"])
        book = (f.get("bookmakerOdds") or {}).get(bet_slug)
        if ctx is None or not book or book.get("suspended") or book.get("bookmakerIsActive") is False:
            continue
        book_markets = book.get("markets") or {}
        ref_markets = [(slug, r[f["fixtureId"]]) for slug, r in ref_by_id if r.get(f["fixtureId"])]
        anchors: dict[tuple[int, str, str], tuple[float, float] | None] = {}
        team_ids = set(ctx.team.values())
        game_warning = _game_doubts(ctx)
        for mid, mk in book_markets.items():
            cat = markets.get(mid)
            if cat is None or not mk.get("marketActive", True):
                stats.counts["mercado desconocido/inactivo"] += 1
                continue
            spec = classify(cat)
            names = {str(o["outcomeId"]): o["outcomeName"] for o in cat["outcomes"]}
            for oid, oc in (mk.get("outcomes") or {}).items():
                for pkey, pl in (oc.get("players") or {}).items():
                    price = pl.get("price") or 0
                    if not pl.get("active") or price <= 1:
                        continue
                    outcome = names.get(oid, oid)
                    player = pl.get("playerName") or ""
                    pid = players.find(player, team_ids) if cat.get("playerProp") else None
                    warning, context, scale = game_warning, "", 1.0
                    if pid is not None:
                        inj = ctx.injury_of(pid)
                        if inj is not None and inj.is_out:
                            stats.counts["descartado: jugador de baja"] += 1
                            continue
                        warning = f"{inj.status}: puede no jugar" if inj else ""
                        if spec is not None and spec.stat in STAT_COLUMNS:
                            scale, context = _player_context(pid, spec.stat, team_ids, players, matchup)
                    fair, fair_src, fair_book, ref_check = None, "casa", bet_slug, ""
                    ref_prices: dict[str, float] = {}
                    depth: dict[str, float] = {}
                    book_fair = fair_prob(book_markets, mid, oid, pkey, outcome, cat, markets, ou_index,
                                          BOOK_MAX_OVERROUND)
                    for slug, rm in ref_markets:
                        cand = fair_prob(rm, mid, oid, pkey, outcome, cat, markets, ou_index, REF_MAX_OVERROUND)
                        if cand is None:
                            continue
                        if is_thin_ref(slug):
                            if book_fair is not None and abs(cand - book_fair) > THIN_REF_MAX_GAP:
                                stats.counts[f"referencia ignorada: {slug} se aleja de {bet_slug}"] += 1
                                continue
                            ref_check = "confirmada" if book_fair is not None else "sin contrastar"
                        else:
                            ref_check = "sharp"
                        fair, fair_src, fair_book = cand, "ref", slug
                        if not (cat.get("playerProp") and _LADDER_RE.match(outcome)):  # la escalera usa otro mercado
                            ref_prices = market_prices(rm.get(mid), pkey)
                            depth = exchange_depth((((rm.get(mid) or {}).get("outcomes") or {}).get(oid) or {})
                                                   .get("players", {}).get(pkey))
                        break
                    if fair is None:
                        fair = book_fair
                    if fair is None and pid is not None and spec is not None \
                            and spec.kind in ("player_ou", "player_ladder"):
                        sources = [("ref", slug, rm) for slug, rm in ref_markets] + [("casa", bet_slug, book_markets)]
                        fair, fair_src, fair_book = _anchored_fair(spec, outcome, pid, pkey, players, markets,
                                                                   sources, anchors)
                        if fair_src == "ref":
                            ref_check = "sin contrastar" if is_thin_ref(fair_book) else "sharp"
                    model = None
                    if spec is not None and cat.get("playerProp"):
                        model = player_market_probs(spec, outcome, pid, scale, players) if pid is not None else None
                    elif spec is not None:
                        model = team_market_probs(spec, outcome, ctx, settings.spread_sign)
                    row = _price_row(ctx, cat, spec, outcome, player, price, model, fair, fair_src, settings)
                    if row is None:
                        stats.counts["sin modelo ni referencia"] += 1
                        continue
                    row["casa_ref"] = fair_book if fair is not None else ""
                    # Cuotas de la referencia (esta selección y la contraria) para enseñar el cálculo en la página
                    row["cuota_ref"] = ref_prices.get(oid)
                    row["cuota_ref_otra"] = next((v for k, v in ref_prices.items() if k != oid), None) \
                        if len(ref_prices) == 2 else None
                    own = market_prices(mk, pkey)
                    row["cuota_otra"] = next((v for k, v in own.items() if k != oid), None) if len(own) == 2 else None
                    row["ref_fiable"] = ref_check if row["fuente"] in ("ref", "modelo+ref") else ""
                    row.update(depth if row["fuente"] in ("ref", "modelo+ref") else {})
                    row["p_casa"] = book_fair
                    row["aviso"] = warning
                    row["contexto"] = context
                    stats.counts[f"valorado: {row['fuente']}"] += 1
                    row["link"] = book.get("fixturePath") or ""
                    settle = _settle_info(ctx, cat, spec, outcome, pid, settings.spread_sign)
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


def _game_doubts(ctx: GameContext) -> str:
    """Jugadores importantes en duda: el modelo solo descuenta una parte de su impacto, el riesgo sigue ahí."""
    doubts = [i for lst in ctx.injuries.values() for i in lst if not i.is_out and i.impact >= 1.5]
    return "Duda: " + ", ".join(f"{i.player} ({i.status})" for i in doubts) if doubts else ""


def _player_context(pid: int, stat: str, team_ids: set[int], players: PlayerModel,
                    matchup: MatchupStats) -> tuple[float, str]:
    """Factor de la defensa rival para la estadística y texto con medias del jugador y defensa rival."""
    cols = STAT_COLUMNS[stat]
    opp = next((t for t in team_ids if t != players.team.get(pid)), None)
    scale = matchup.allowed_factor(opp, cols) if opp is not None else 1.0
    avg = players.averages(pid, stat)
    if avg is None:
        return scale, ""
    rank = matchup.allowed_rank(opp, cols) if opp is not None else 0
    return scale, (f"media {avg[0]:.1f} · últ. 5 {avg[1]:.1f} ({avg[2]:.0f} min) · rival concede "
                   f"{scale - 1:+.0%} ({rank}º de 30)")


def _anchored_fair(spec: MarketSpec, outcome: str, pid: int, pkey: str, players: PlayerModel,
                   markets: dict[str, dict], sources: list[tuple[str, str, dict]],
                   anchors: dict) -> tuple[float | None, str, str]:
    """Líneas alternativas y escaleras sin contraparte: probabilidad de mercado a partir de la línea principal
    del jugador (la media implícita en esa línea + la dispersión del modelo)."""
    base = players.dist(pid, spec.stat)
    if base is None:
        return None, "casa", ""
    for i, (src, slug, book_markets) in enumerate(sources):
        key = (i, pkey, spec.stat)
        if key not in anchors:
            limit = REF_MAX_OVERROUND if src == "ref" else BOOK_MAX_OVERROUND
            anchors[key] = market_anchor(book_markets, markets, pkey, spec.stat, limit)
        if anchors[key] is None:
            continue
        line, p_over = anchors[key]
        res = count_outcome(implied_dist(base, line, p_over), spec, outcome)
        if res is None or res[1] >= 1:
            return None, src, slug
        return res[0] / (1 - res[1]), src, slug
    return None, "casa", ""


def pick_id(fixture_id: str, market_id: str, outcome_id: str, player_key: str) -> str:
    """Identificador corto y estable de una selección (igual en todos los informes)."""
    return hashlib.sha1(f"{fixture_id}|{market_id}|{outcome_id}|{player_key}".encode()).hexdigest()[:6]


def _settle_info(ctx: GameContext, cat: dict, spec: MarketSpec | None, outcome: str, pid: int | None,
                 spread_sign: int) -> dict:
    """Lo necesario para liquidar la apuesta con el resultado oficial; kind='manual' si no se sabe."""
    if spec is None or (cat.get("playerProp") and pid is None):
        return {"kind": "manual"}
    if cat.get("playerProp"):
        return {"kind": spec.kind, "stat": spec.stat, "line": spec.line, "outcome": outcome, "player_id": int(pid)}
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


def _price_row(ctx: GameContext, cat: dict, spec: MarketSpec | None, outcome: str, player: str, price: float,
               model: tuple[float, float] | None, fair: float | None, fair_src: str,
               s: ValueSettings) -> dict | None:
    if model and fair is not None:
        push = model[1]
        p_win = s.model_weight * model[0] + (1 - s.model_weight) * fair * (1 - push)
        source = f"modelo+{fair_src}"
    elif model:
        p_win, push = model
        source = "modelo"
    elif fair is not None and fair_src == "ref":
        p_win, push = fair, 0.0
        source = "ref"
    else:
        return None  # sin modelo, la propia casa sin margen no aporta información
    # Oferta +20: cobra también si el equipo va +20 y pierde (solo ganador del partido con prórroga, pre-partido)
    extra = early_payout_prob(price) if s.early_payout and spec is not None and spec.kind == "moneyline" \
        and spec.period == "game" and spec.overtime and outcome in ("1", "2") else 0.0
    p_paid = min(p_win + extra, 1.0 - push)
    ev = expected_value(p_paid, push, price)
    stake = s.bankroll * s.kelly_fraction * kelly(p_paid, push, price)
    return {
        "inicio": ctx.start.tz_convert(LOCAL_TZ).strftime("%d/%m %H:%M"),
        "partido": ctx.label,
        "mercado": cat["marketName"],
        "seleccion": _selection_label(ctx, cat, spec, outcome, player, s.spread_sign),
        "cuota": price,
        "p_modelo": model[0] if model else None,
        "p_ref": fair,
        "p": p_win,
        "p_push": push,
        "p_extra": p_paid - p_win,
        "cuota_justa": (1 - push) / p_paid if p_paid > 0 else math.inf,
        "EV": ev,
        "stake": round(stake, 2),
        "fuente": source,
    }


def _selection_label(ctx: GameContext, cat: dict, spec: MarketSpec | None, outcome: str, player: str,
                     spread_sign: int) -> str:
    team = {"1": ctx.name[1], "2": ctx.name[2], "X": "Empate"}
    line = float(cat.get("handicap") or 0)
    if cat.get("playerProp"):
        stat = STAT_LABEL.get(spec.stat, spec.stat) if spec else cat["marketName"]
        tail = f"{outcome} {line:g}" if spec and spec.kind == "player_ou" else outcome
        if "," in player:  # "Jokic, Nikola" -> "Nikola Jokic"
            last, first = player.split(",", 1)
            player = f"{first.strip()} {last.strip()}"
        return f"{player} - {stat} {tail}"
    if spec and spec.kind == "spread" and outcome in ("1", "2"):
        h = spread_sign * line if outcome == "1" else -spread_sign * line
        return f"{team[outcome]} {h:+g}"
    if spec and spec.kind == "team_total":
        return f"{ctx.name[spec.team]} {outcome} {line:g}"
    if outcome in ("Over", "Under"):
        return f"{outcome} {line:g}"
    return team.get(outcome, outcome)



def game_cards(ctxs: dict[str, GameContext], teams: pd.DataFrame, model: TeamModel,
               matchup: MatchupStats, context: TeamContext | None = None) -> list[dict]:
    """Ficha de cada partido para el informe: predicción (con y sin lesiones), medias, defensa y bajas y, si hay
    `context`, casa/fuera, descanso, últimos resultados, enfrentamientos y cambios de plantilla de cada equipo."""
    tri = dict(zip(teams["team_id"], teams["tri"]))
    ratings = model.ratings(teams).set_index("equipo")
    ranks = {"ORtg": ratings["ORtg"].rank(ascending=False, method="min"),
             "DRtg": ratings["DRtg"].rank(method="min"), "ritmo": ratings["ritmo"].rank(ascending=False, method="min")}
    cards = []
    for ctx in sorted(ctxs.values(), key=lambda c: c.start):
        home, away = ctx.team[ctx.home_slot], ctx.team[3 - ctx.home_slot]
        p, base = ctx.pred, ctx.base_pred or ctx.pred
        margin = p.home_pts - p.away_pts
        side = []
        day = ctx.start.tz_convert("America/New_York").tz_localize(None).normalize()
        for tid, role in ((away, "Visitante"), (home, "Local")):
            t = tri.get(tid, "?")
            r = ratings.loc[t] if t in ratings.index else None
            info = {"tri": t, "rol": role, "b2b": model.is_b2b(tid, day),
                    "ajuste_lesiones": round(ctx.injury_adj.get(tid, 0.0), 1),
                    "bajas": [{"jugador": i.player, "estado": i.status, "impacto": i.impact,
                               "cuenta": i.active_recently, "nota": i.comment} for i in ctx.injuries.get(tid, [])]}
            if r is not None:
                info.update({k: round(float(r[k]), 1) for k in ("ORtg", "DRtg", "Net", "ritmo")})
                info.update({f"{k}_rank": int(ranks[k][t]) for k in ranks})
            if tid in matchup.teams.index:
                info.update(matchup.card(tid))
            if context is not None:
                try:
                    info["contexto"] = context.card(tid, home if tid == away else away, tid == home, day)
                except Exception:  # noqa: BLE001 - la ficha es informativa: sin contexto, la página sigue
                    info["contexto"] = None
            side.append(info)
        cards.append({
            "partido": ctx.label, "inicio": ctx.start.tz_convert(LOCAL_TZ).strftime("%d/%m %H:%M"),
            "pred": {"visit": round(p.away_pts, 1), "local": round(p.home_pts, 1),
                     "visit_base": round(base.away_pts, 1), "local_base": round(base.home_pts, 1),
                     "spread_local": round(-margin, 1), "total": round(p.home_pts + p.away_pts, 1),
                     "p_local": round(norm_cdf(margin / p.margin_sd), 3)},
            "equipos": side,
        })
    return cards
