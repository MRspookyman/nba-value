"""Fútbol: ¿funciona en las ligas europeas la regla de las ganadoras de la NBA (Betfair Exchange sin margen frente a
bet365)? Es un estudio: no toca el informe diario ni la página.

- `backtest_report`: cuotas históricas gratuitas de football-data.co.uk. De cada partido trae las cuotas 1X2 de
  bet365 y de otras casas tomadas antes del partido (los viernes por la tarde para el fin de semana, los martes para
  entre semana), las de cierre y el resultado. Con Betfair Exchange sin margen como referencia (y, para comparar,
  Pinnacle y la media del mercado) se buscan las cuotas de bet365 con ventaja, como en la NBA, y se mide su CLV frente
  al cierre sin margen de Pinnacle (la referencia habitual en fútbol; el de Betfair si falta) y de bet365 (el del
  registro de señales), y lo que habrían ganado con el resultado real.
- `discover`: qué ligas de OddsPapi tienen ahora cuotas 1X2 de bet365.es y de Betfair Exchange, con el id del torneo
  y del mercado, y cuántas señales hay en este momento. Gasta unas 5 peticiones y se para antes de comerse las que
  necesita la NBA.
"""

from __future__ import annotations

import math
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

FD_BASE = "https://www.football-data.co.uk/mmz4281"
LEAGUES = {"E0": "Premier League", "SP1": "LaLiga", "I1": "Serie A", "D1": "Bundesliga", "F1": "Ligue 1",
           "N1": "Eredivisie", "P1": "Primeira Liga", "E1": "Championship"}
TOP5 = ("E0", "SP1", "I1", "D1", "F1")
SEASONS = ("1920", "2021", "2122", "2223", "2324", "2425", "2526", "2627")
SIDES = ("H", "D", "A")
SIDE_NAMES = {"H": "Local (1)", "D": "Empate (X)", "A": "Visitante (2)"}
# Cuotas 1X2 en football-data.co.uk: prefijo + H/D/A. Algunas casas cambiaron de prefijo con los años: se usa el
# primero que tenga dato. Los de cierre llevan una C (B365CH = cierre de bet365, local).
BOOK = ("B365",)
REFS = {"betfair": ("BFE",), "pinnacle": ("PS", "P"), "media": ("Avg", "BbAv")}
CLOSES = {"pinnacle": ("PSC", "PC"), "betfair": ("BFEC",), "bet365": ("B365C",)}
REF_NAMES = {"betfair": "Betfair Exchange", "pinnacle": "Pinnacle", "media": "Media del mercado"}
# Los mismos filtros que las ganadoras de la NBA
MIN_ODDS, MAX_ODDS, MAX_GAP = 1.30, 5.0, 0.12
BANDS = ((0.01, 0.03, "1–3 %"), (0.03, 0.05, "3–5 %"), (0.05, None, "5 % o más"), (0.03, None, "3 % o más"))


# ----------------------------------------------------------------------------------------------- datos históricos
def download(dest: Path, leagues=tuple(LEAGUES), seasons=SEASONS, log=print, session=None) -> list[Path]:
    """CSV de football-data.co.uk por temporada y liga en `dest` (la última temporada se vuelve a bajar siempre)."""
    dest.mkdir(parents=True, exist_ok=True)
    http = session or requests.Session()
    paths = []
    for season in seasons:
        for league in leagues:
            path = dest / f"{season}_{league}.csv"
            if not path.exists() or season == seasons[-1]:
                try:
                    resp = http.get(f"{FD_BASE}/{season}/{league}.csv", timeout=60,
                                    headers={"User-Agent": "nbavalue-estudio/1.0"})
                except requests.RequestException as exc:
                    log(f"[aviso] {season}/{league}: {exc}")
                    continue
                if resp.status_code != 200 or len(resp.content) < 100:
                    log(f"[aviso] {season}/{league}: HTTP {resp.status_code}")
                    continue
                path.write_bytes(resp.content)
                time.sleep(0.3)
            paths.append(path)
    return paths


def _dates(s: pd.Series) -> pd.Series:
    """Fechas dd/mm/aaaa o dd/mm/aa (football-data.co.uk usa las dos según la temporada)."""
    d = pd.to_datetime(s, format="%d/%m/%Y", errors="coerce")
    return d.fillna(pd.to_datetime(s, format="%d/%m/%y", errors="coerce"))


def load(paths) -> pd.DataFrame:
    """Une los CSV (una fila por partido) con su liga, temporada y fecha."""
    frames = []
    for path in paths:
        season, league = Path(path).stem.split("_", 1)
        try:
            df = pd.read_csv(path, encoding="latin-1", on_bad_lines="skip", low_memory=False)
        except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError, OSError):
            continue
        df.columns = [str(c).replace("ï»¿", "").replace("\ufeff", "").strip() for c in df.columns]
        df = df.dropna(how="all")
        if df.empty or not {"HomeTeam", "AwayTeam", "FTR"} <= set(df.columns):
            continue
        df = df.assign(liga=league, temporada=season)
        df["fecha"] = _dates(df["Date"].astype(str)) if "Date" in df else pd.NaT
        frames.append(df)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True, sort=False)


def _odds(df: pd.DataFrame, prefixes: tuple[str, ...]) -> pd.DataFrame:
    """Cuotas 1X2 (columnas H, D, A) con el primer prefijo que tenga dato en cada partido; NaN si falta."""
    out = pd.DataFrame(np.nan, index=df.index, columns=list(SIDES))
    for prefix in prefixes:
        cols = [f"{prefix}{s}" for s in SIDES]
        if all(c in df for c in cols):
            part = df[cols].apply(pd.to_numeric, errors="coerce").set_axis(list(SIDES), axis=1)
            out = out.fillna(part.where(part > 1))
    return out


def fair(odds: pd.DataFrame) -> pd.DataFrame:
    """Probabilidades sin margen (multiplicativo, como en la NBA); NaN si falta alguna cuota del partido."""
    inv = 1 / odds
    return inv.div(inv.sum(axis=1, skipna=False), axis=0)


def candidates(df: pd.DataFrame) -> pd.DataFrame:
    """Una fila por partido y resultado (1, X, 2): cuota de bet365, probabilidad sin margen de bet365 (p_casa), de
    cada referencia (p_betfair, p_pinnacle, p_media) y de cada cierre (pc_pinnacle, pc_betfair, pc_bet365), si gana
    y el beneficio por euro apostado. `pc_bolsa` es el cierre de Pinnacle o, si falta, el de Betfair."""
    if df.empty:
        return pd.DataFrame()
    book = _odds(df, BOOK)
    p_book = fair(book)
    refs = {k: fair(_odds(df, v)) for k, v in REFS.items()}
    closes = {k: fair(_odds(df, v)) for k, v in CLOSES.items()}
    settled = df["FTR"].isin(SIDES).to_numpy()
    parts = []
    for side in SIDES:
        part = pd.DataFrame({"partido": df.index, "liga": df["liga"].to_numpy(), "temporada": df["temporada"].to_numpy(),
                             "fecha": df["fecha"].to_numpy(), "resultado": side, "cuota": book[side].to_numpy(),
                             "p_casa": p_book[side].to_numpy(), "gana": df["FTR"].eq(side).to_numpy()})
        for k, p in refs.items():
            part[f"p_{k}"] = p[side].to_numpy()
        for k, p in closes.items():
            part[f"pc_{k}"] = p[side].to_numpy()
        parts.append(part[settled])
    out = pd.concat(parts, ignore_index=True)
    out = out[out["cuota"].notna()].reset_index(drop=True)
    out["pc_bolsa"] = out["pc_pinnacle"].fillna(out["pc_betfair"])
    out["beneficio"] = np.where(out["gana"], out["cuota"] - 1, -1.0)
    return out


def signals(cand: pd.DataFrame, ref: str, lo: float, hi: float | None = None) -> pd.DataFrame:
    """Cuotas de bet365 con ventaja según `ref` entre `lo` y `hi` y los filtros de las ganadoras (cuota de 1,30 a 5;
    la referencia y bet365 sin margen a menos de 12 puntos). Añade `ev`."""
    p = cand[f"p_{ref}"]
    ev = p * cand["cuota"] - 1
    ok = cand["cuota"].between(MIN_ODDS, MAX_ODDS) & (p - cand["p_casa"]).abs().le(MAX_GAP) & ev.ge(lo)
    if hi is not None:
        ok &= ev.lt(hi)
    return cand[ok].assign(ev=ev[ok])


def _mean_ci(x: pd.Series) -> tuple[float, tuple[float, float] | None]:
    x = x.dropna()
    if x.empty:
        return float("nan"), None
    m = float(x.mean())
    if len(x) < 2:
        return m, None
    half = 1.96 * float(x.std(ddof=1)) / math.sqrt(len(x))
    return m, (m - half, m + half)


def metrics(sig: pd.DataFrame) -> dict:
    """Apuestas, partidos, ventaja y cuota medias, acierto, CLV frente a cada cierre sin margen y rentabilidad, con
    intervalos del 95 % por partido (si un partido tiene dos apuestas cuentan como una: su media)."""
    if sig.empty:
        return {"apuestas": 0, "partidos": 0}
    s = sig.assign(clv_bolsa=sig["pc_bolsa"] * sig["cuota"] - 1, clv_bet365=sig["pc_bet365"] * sig["cuota"] - 1)
    per = s.groupby("partido")[["clv_bolsa", "clv_bet365", "beneficio"]].mean()
    out = {"apuestas": len(s), "partidos": len(per), "cuota": float(s["cuota"].mean()), "acierto": float(s["gana"].mean()),
           "ev": float(s["ev"].mean()) if "ev" in s else float("nan")}
    for col in ("clv_bolsa", "clv_bet365", "beneficio"):
        out[col], out[f"{col}_ic"] = _mean_ci(per[col])
        out[f"{col}_n"] = int(per[col].notna().sum())
    return out


# -------------------------------------------------------------------------------------------------- informe
def _pct(x, d=1) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    return f"{x * 100:+.{d}f} %".replace(".", ",").replace("-", "−")


def _ci(ic) -> str:
    return f"{_pct(ic[0])} a {_pct(ic[1])}" if ic else "–"


def _weeks(dates: pd.Series) -> int:
    d = pd.to_datetime(dates).dropna()
    return max(1, d.dt.strftime("%G-%V").nunique()) if not d.empty else 1


def _n(x: int) -> str:
    return f"{x:,}".replace(",", ".")


def _season(s: str) -> str:
    return f"{s[:2]}/{s[2:]}"


def _row(name: str, m: dict, extra: str = "") -> str:
    if not m["apuestas"]:
        return f"| {name} |{extra} 0 | | | | | |"
    odds = f"{m['cuota']:.2f}".replace(".", ",")
    return (f"| {name} |{extra} {_n(m['apuestas'])} | {odds} | {m['acierto'] * 100:.0f} % "
            f"| {_pct(m['clv_bolsa'])} ({_ci(m['clv_bolsa_ic'])}) | {_pct(m['clv_bet365'])} ({_ci(m['clv_bet365_ic'])}) "
            f"| {_pct(m['beneficio'])} ({_ci(m['beneficio_ic'])}) |")


HEAD = ("| Apuestas | Cuota media | Acierto | CLV cierre Pinnacle/Betfair (IC 95 %) | CLV cierre bet365 (IC 95 %) "
        "| Rentabilidad (IC 95 %) |")


def backtest_report(df: pd.DataFrame) -> str:
    """Informe en Markdown del backtest (ver el docstring del módulo)."""
    if df.empty:
        return "# Fútbol: backtest\n\nNo se pudo descargar ningún CSV de football-data.co.uk.\n"
    cand = candidates(df)
    seasons = sorted(df["temporada"].unique())
    leagues = [LEAGUES[x] for x in LEAGUES if x in set(df["liga"])]
    L = ["# Fútbol: la regla de Betfair frente a bet365 (backtest con football-data.co.uk)", "",
         f"{_n(len(df))} partidos de {', '.join(leagues)}; temporadas {_season(seasons[0])} a {_season(seasons[-1])}. "
         "Cuotas tomadas antes del partido (viernes por la tarde o martes) y de cierre; resultado a los 90 minutos.",
         "", "## Qué datos hay", "",
         "| Temporada | Partidos | bet365 | Betfair Exchange | Pinnacle | Cierre Pinnacle | Cierre Betfair | Cierre bet365 |",
         "|---|---|---|---|---|---|---|---|"]
    have = {"bet365": _odds(df, BOOK), **{f"r_{k}": _odds(df, v) for k, v in REFS.items()},
            **{f"c_{k}": _odds(df, v) for k, v in CLOSES.items()}}
    for season in seasons:
        idx = df.index[df["temporada"] == season]
        n = {k: int(v.loc[idx].notna().all(axis=1).sum()) for k, v in have.items()}
        L.append(f"| {_season(season)} | {len(idx)} | {n['bet365']} | {n['r_betfair']} | {n['r_pinnacle']} "
                 f"| {n['c_pinnacle']} | {n['c_betfair']} | {n['c_bet365']} |")
    bf = sorted(c for c in df.columns if c.startswith("BF") and not c.startswith("BFD"))
    L += ["", f"Columnas de Betfair: {', '.join(bf) or 'ninguna'}."]

    m = metrics(cand[cand["cuota"].between(MIN_ODDS, MAX_ODDS)])
    L += ["", "## Todo bet365 de 1,30 a 5, sin elegir (lo que cuesta el margen)", "", "| Grupo " + HEAD,
          "|---|---|---|---|---|---|---|", _row("Todas", m)]

    L += ["", "## La regla de la NBA: bet365 paga más que la referencia sin margen", "",
          "Mismos filtros que las ganadoras: cuota de 1,30 a 5 y la referencia y bet365 sin margen a menos de 12 "
          "puntos. CLV frente al cierre sin margen de Pinnacle (o el de Betfair si falta); rentabilidad con el "
          "resultado. «Por semana»: apuestas en las 5 grandes ligas por semana con partidos y con la referencia.", "",
          "| Referencia | Ventaja | Por semana " + HEAD, "|---|---|---|---|---|---|---|---|---|"]
    for ref in REFS:
        has = cand[f"p_{ref}"].notna()
        if not has.any():
            L.append(f"| {REF_NAMES[ref]} | – | sin datos | | | | | | |")
            continue
        weeks = _weeks(cand.loc[has & cand["liga"].isin(TOP5), "fecha"])
        for lo, hi, label in BANDS:
            sig = signals(cand, ref, lo, hi)
            per_week = sig["liga"].isin(TOP5).sum() / weeks
            L.append(_row(REF_NAMES[ref], metrics(sig), f" {label} | {per_week:.1f} |".replace(".", ",")))

    ref = next((r for r in REFS if cand[f"p_{r}"].notna().any()), None)
    if ref is not None:
        sig = signals(cand, ref, 0.03)
        L += ["", f"## {REF_NAMES[ref]}, ventaja de 3 % o más, por partes", ""]
        groups = [("Resultado", sig["resultado"].map(SIDE_NAMES)),
                  ("Cuota", pd.cut(sig["cuota"], [MIN_ODDS, 2.0, 3.0, MAX_ODDS + 1e-9], right=False,
                                   labels=["1,30–2", "2–3", "3–5"]).astype(str)),
                  ("Liga", sig["liga"].map(LEAGUES)), ("Temporada", sig["temporada"].map(_season))]
        for title, key in groups:
            L += [f"| {title} " + HEAD, "|---|---|---|---|---|---|---|"]
            L += [_row(str(k), metrics(part)) for k, part in sig.groupby(key, sort=True)]
            L.append("")
    return "\n".join(L).rstrip() + "\n"


# --------------------------------------------------------------------------------------------------- OddsPapi
FOOTBALL_SPORT_ID = 10
# (categoría, nombre, id esperado) de las ligas que interesan. Los ids son los de Sportradar, que OddsPapi usa (la NBA
# es el 132); se busca por nombre y, si no aparece, por id.
TARGETS = (("England", "Premier League", 17), ("Spain", "LaLiga", 8), ("Italy", "Serie A", 23),
           ("Germany", "Bundesliga", 35), ("France", "Ligue 1", 34), ("International Clubs", "UEFA Champions League", 7))
NBA_RESERVE = 120  # el estudio no sigue si quedan menos peticiones libres en el mes: son las de la NBA


def _norm(s) -> str:
    return "".join(ch for ch in str(s or "").lower() if ch.isalnum())


def _rows(data) -> list[dict]:
    if isinstance(data, dict):
        return [data] if "fixtureId" in data or "tournamentId" in data else list(data.values())
    return [x for x in (data or []) if isinstance(x, dict)]


def _tournament_name(t: dict) -> str:
    return str(t.get("tournamentName") or t.get("name") or t.get("tournamentSlug") or "")


def _category(t: dict) -> str:
    return str(t.get("categoryName") or t.get("categorySlug") or t.get("category") or t.get("countryName") or "")


def find_tournaments(tours: list[dict]) -> list[dict]:
    """Las ligas de TARGETS en la lista de /tournaments: por nombre y categoría; si no, por el id esperado."""
    found = []
    for country, name, tid in TARGETS:
        by_name = [t for t in tours if _norm(_tournament_name(t)) == _norm(name) and _norm(country) in _norm(_category(t))]
        by_id = [t for t in tours if str(t.get("tournamentId")) == str(tid)]
        pick = max(by_name, key=lambda t: t.get("futureFixtures") or 0) if by_name else (by_id[0] if by_id else None)
        if pick is not None and pick not in found:
            found.append(pick)
    return found


def one_x_two(catalog: list[dict], sport_id: int) -> dict | None:
    """El mercado 1X2 del partido (sin prórroga) del catálogo /markets, con sus tres resultados."""
    cands = [m for m in catalog if m.get("sportId") == sport_id and m.get("marketType") == "1x2"
             and len(m.get("outcomes") or []) == 3]
    pref = [m for m in cands if str(m.get("period")) in ("fulltime", "result", "regulartime", "ft")]
    return (pref or cands or [None])[0]


def fixture_signals(book: list[dict], exch: list[dict], bet: str, ref: str, market: dict, now: pd.Timestamp,
                    min_ev: float = 0.01) -> tuple[list[dict], dict[str, dict]]:
    """Señales 1X2 de partidos por empezar con cuotas de las dos casas, y cuántos partidos tiene cada torneo."""
    from .probability import devig
    from .value import BOOK_MAX_OVERROUND, REF_MAX_OVERROUND, market_prices

    mid = str(market["marketId"])
    order = [str(o["outcomeId"]) for o in market["outcomes"]]
    ex = {str(f.get("fixtureId")): f for f in exch}
    count: dict[str, dict] = {}

    def prices(f: dict, slug: str, limit: float) -> dict[str, float] | None:
        m = (((f.get("bookmakerOdds") or {}).get(slug) or {}).get("markets") or {}).get(mid)
        p = market_prices(m, "0")
        if sorted(p) != sorted(order) or not 0.98 <= sum(1 / x for x in p.values()) <= limit:
            return None
        return p

    for f in exch:
        count.setdefault(str(f.get("tournamentId")), {"bet": 0, "ref": 0, "ambas": 0})["ref"] += \
            prices(f, ref, REF_MAX_OVERROUND) is not None
    out = []
    for f in book:
        c = count.setdefault(str(f.get("tournamentId")), {"bet": 0, "ref": 0, "ambas": 0})
        b = prices(f, bet, BOOK_MAX_OVERROUND)
        c["bet"] += b is not None
        x = prices(ex.get(str(f.get("fixtureId")), {}), ref, REF_MAX_OVERROUND)
        if b is None or x is None:
            continue
        c["ambas"] += 1
        start = pd.to_datetime(f.get("startTime"), utc=True, errors="coerce")
        if pd.isna(start) or start <= now:
            continue
        p_ref = dict(zip(order, devig([x[o] for o in order])))
        p_book = dict(zip(order, devig([b[o] for o in order])))
        for o, side in zip(order, SIDES):
            ev = p_ref[o] * b[o] - 1
            if ev >= min_ev and MIN_ODDS <= b[o] <= MAX_ODDS and abs(p_ref[o] - p_book[o]) <= MAX_GAP:
                out.append({"torneo": str(f.get("tournamentId")), "partido": f"{f.get('participant1Name') or f.get('participant1Id')} – "
                            f"{f.get('participant2Name') or f.get('participant2Id')}", "inicio": start,
                            "apuesta": SIDE_NAMES[side], "cuota": b[o], "p_ref": p_ref[o], "ev": ev})
    return sorted(out, key=lambda s: -s["ev"]), count


def discover(api, bet_wanted: str, ref_wanted: str, log=print, max_calls: int = 7) -> str:
    """Informe en Markdown: ligas de fútbol de OddsPapi con cuotas 1X2 de bet365.es y de Betfair Exchange ahora
    mismo, ids de torneo y de mercado, y las señales de este momento. Se para al llegar a `max_calls` peticiones o si
    el mes se queda con menos de NBA_RESERVE libres."""
    from .oddspapi import OddsPapiError

    used0, limit = api.usage()
    L = ["# Fútbol en OddsPapi: qué ligas tienen bet365.es y Betfair", "",
         f"Peticiones del mes antes de empezar: {used0} de {limit}."]

    def room() -> bool:
        used, _ = api.usage()
        return used - used0 < max_calls and used < limit - NBA_RESERVE

    def end(msg: str) -> str:
        used, _ = api.usage()
        return "\n".join(L + ["", msg, "", f"Peticiones gastadas: {used - used0} (van {used} de {limit} este mes)."]) + "\n"

    bet, ref = api.resolve_bookmaker(bet_wanted), api.resolve_bookmaker(ref_wanted)
    pin = api.resolve_bookmaker("pinnacle")
    L.append(f"Casas del plan: bet365 → {bet or 'no está'}; Betfair → {ref or 'no está'}; Pinnacle → {pin or 'no está'}.")
    if not (bet and ref):
        return end("Sin bet365 o sin Betfair en el plan: no se sigue.")

    sport, tours = FOOTBALL_SPORT_ID, []
    if room():
        tours = _rows(api._get("tournaments", sportId=sport))
    if not find_tournaments(tours) and room():
        sports = _rows(api._get("sports"))
        log(f"/sports: {sports[:40]}")
        soccer = [s for s in sports if _norm(s.get("sportName") or s.get("slug") or s.get("name")) in ("soccer", "football")]
        if soccer and soccer[0].get("sportId") != sport and room():
            sport = soccer[0]["sportId"]
            tours = _rows(api._get("tournaments", sportId=sport))
    log(f"/tournaments (sportId {sport}): {len(tours)} torneos; ejemplo: {tours[:2]}")
    found = find_tournaments(tours)
    L += ["", f"## Torneos (sportId {sport})", "", "| Liga | Id | Categoría | Próximos partidos |", "|---|---|---|---|"]
    L += [f"| {_tournament_name(t)} | {t.get('tournamentId')} | {_category(t)} | {t.get('futureFixtures', '')} |"
          for t in found]
    if not found:
        return end("No aparecen las ligas buscadas: mira en el log el ejemplo de /tournaments.")

    catalog = _rows(api._get("markets", language="en")) if room() else []
    market = one_x_two(catalog, sport)
    L += ["", "## Mercado 1X2", ""]
    if market is None:
        return end(f"No está en el catálogo ({sum(m.get('sportId') == sport for m in catalog)} mercados de fútbol).")
    L.append(f"{market.get('marketId')}: {market.get('marketName') or ''} ({market.get('period')}); resultados "
             + ", ".join(f"{o.get('outcomeId')} = {o.get('outcomeName')}" for o in market["outcomes"]) + ".")

    ids = [str(t["tournamentId"]) for t in found]
    book: list[dict] = []
    if room():
        try:
            book = _rows(api._get("odds-by-tournaments", tournamentIds=",".join(ids[:5]), bookmaker=bet, verbosity=3))
        except OddsPapiError as exc:
            log(f"[aviso] bet365 con {len(ids[:5])} torneos a la vez: {exc}")
    exch: list[dict] = []
    if room():
        try:
            exch = _rows(api._get("odds-by-tournaments", tournamentIds=",".join(ids[:3]), bookmaker=ref, verbosity=3))
        except OddsPapiError as exc:
            log(f"[aviso] Betfair con 3 torneos a la vez: {exc}; se prueba con uno")
            if room():
                try:
                    exch = _rows(api._get("odds-by-tournaments", tournamentIds=ids[0], bookmaker=ref, verbosity=3))
                except OddsPapiError as exc2:
                    log(f"[aviso] Betfair, torneo {ids[0]}: {exc2}")
    if book:
        f0 = book[0]
        log(f"Ejemplo de partido: claves {sorted(f0)}; mercados de bet365: "
            f"{len(((f0.get('bookmakerOdds') or {}).get(bet) or {}).get('markets') or {})}")
    sig, count = fixture_signals(book, exch, bet, ref, market, pd.Timestamp.now(tz="UTC"))
    names = {str(t["tournamentId"]): _tournament_name(t) for t in found}
    L += ["", "## Cuotas 1X2 ahora mismo", "",
          f"bet365 pedido para {len(ids[:5])} ligas y Betfair para {min(3, len(ids))}.", "",
          "| Liga | Partidos con bet365 | Con Betfair | Con las dos |", "|---|---|---|---|"]
    L += [f"| {names.get(t, t)} | {c['bet']} | {c['ref']} | {c['ambas']} |" for t, c in count.items()]
    L += ["", f"## Señales de ahora (ventaja de 1 % o más según Betfair, filtros de las ganadoras): {len(sig)}", ""]
    if sig:
        L += ["| Liga | Partido | Inicio (UTC) | Apuesta | Cuota bet365 | Prob. Betfair | Ventaja |",
              "|---|---|---|---|---|---|---|"]
        L += [f"| {names.get(s['torneo'], s['torneo'])} | {s['partido']} | {s['inicio']:%d/%m %H:%M} | {s['apuesta']} "
              f"| {s['cuota']:.2f} | {s['p_ref'] * 100:.1f} % | {_pct(s['ev'])} |" for s in sig[:25]]
    return end("Fin del sondeo.")
