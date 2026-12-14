"""Fútbol: ¿funciona en las ligas europeas la regla de las ganadoras de la NBA (Betfair Exchange sin margen frente a
bet365)? Es un estudio: no toca el informe diario ni la página.

- `backtest_report`: cuotas históricas gratuitas de football-data.co.uk. De cada partido trae las cuotas 1X2 de
  bet365 y de otras casas tomadas antes del partido (los viernes por la tarde para el fin de semana, los martes para
  entre semana), las de cierre y el resultado. Con Betfair Exchange sin margen como referencia (y, para comparar,
  Pinnacle y la media del mercado) se buscan las cuotas de bet365 con ventaja, como en la NBA, y se mide su CLV frente
  al cierre sin margen de Pinnacle (la referencia habitual en fútbol; el de Betfair si falta) y de bet365 (el del
  registro de señales), y lo que habrían ganado con el resultado real.
- `discover`: qué ligas de OddsPapi tienen ahora cuotas 1X2 de bet365.es y de Betfair Exchange, con el id del torneo
  y del mercado, y las señales de este momento con la regla del informe diario (futbol_diario y selection). Gasta
  unas 5 peticiones y se para antes de comerse las que necesitan la NBA y el fútbol del resto del mes.
"""

from __future__ import annotations

import json
import math
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from .bets import FOOTBALL_LEAD

FD_BASE = "https://www.football-data.co.uk/mmz4281"
# Las ligas, en un solo sitio: código de football-data.co.uk -> (nombre, liga en ESPN, país e id de torneo en OddsPapi;
# sin id, la liga solo está en el estudio). Los ids son los de Sportradar, que usa OddsPapi (la NBA es el 132).
LEAGUE_TABLE = {"E0": ("Premier League", "eng.1", "England", 17), "SP1": ("LaLiga", "esp.1", "Spain", 8),
                "I1": ("Serie A", "ita.1", "Italy", 23), "D1": ("Bundesliga", "ger.1", "Germany", 35),
                "F1": ("Ligue 1", "fra.1", "France", 34), "N1": ("Eredivisie", "ned.1", None, None),
                "P1": ("Primeira Liga", "por.1", None, None), "E1": ("Championship", "eng.2", "England", 18)}
LEAGUES = {code: v[0] for code, v in LEAGUE_TABLE.items()}
ESPN_LEAGUES = {code: v[1] for code, v in LEAGUE_TABLE.items()}
# Las del informe diario (futbol_diario.LEAGUES): id de torneo en OddsPapi -> (nombre, liga en ESPN). La Eredivisie y
# la Primeira no tienen el pago anticipado en bet365.es: se quedan solo en el estudio.
ODDSPAPI_LEAGUES = {v[3]: (v[0], v[1]) for v in LEAGUE_TABLE.values() if v[3] is not None}
TOP5 = ("E0", "SP1", "I1", "D1", "F1")  # las cinco grandes (el «por semana» del estudio)
SEASONS = ("1920", "2021", "2122", "2223", "2324", "2425", "2526", "2627")
SIDES = ("H", "D", "A")
SIDE_NAMES = {"H": "Local (1)", "D": "Empate (X)", "A": "Visitante (2)"}
# Cuotas 1X2 en football-data.co.uk: prefijo + H/D/A. Algunas casas cambiaron de prefijo con los años: se usa el
# primero que tenga dato. Los de cierre llevan una C (B365CH = cierre de bet365, local).
BOOK = ("B365",)
REFS = {"betfair": ("BFE",), "pinnacle": ("PS", "P"), "media": ("Avg", "BbAv")}
CLOSES = {"pinnacle": ("PSC", "PC"), "betfair": ("BFEC",), "bet365": ("B365C",)}
REF_NAMES = {"betfair": "Betfair Exchange", "pinnacle": "Pinnacle", "media": "Media del mercado"}
# Cuota máxima y media de unas 40 casas (Oddsportal; antes de 2019, Betbrain), sin quitar el margen
MARKET = {"max": ("Max", "BbMx"), "media": ("Avg", "BbAv")}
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
        df = df.dropna(how="all").copy()  # copia compacta: evita el aviso de tabla fragmentada al añadir columnas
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


def fair(odds: pd.DataFrame, method: str = "mult") -> pd.DataFrame:
    """Probabilidades sin margen; NaN si falta alguna cuota del partido. "mult": proporcional, como en la NBA.
    "pot": método de potencia, p = (1/cuota)^k con k tal que sumen 1, que corrige el sesgo favorito-longshot
    (Clarke, Kovalchik e Ingram 2017)."""
    inv = 1 / odds
    if method == "mult":
        return inv.div(inv.sum(axis=1, skipna=False), axis=0)
    lo, hi = pd.Series(0.5, index=odds.index), pd.Series(4.0, index=odds.index)
    for _ in range(50):
        k = (lo + hi) / 2
        total = inv.pow(k, axis=0).sum(axis=1, skipna=False)
        lo, hi = lo.where(total <= 1, k), hi.where(total > 1, k)
    p = inv.pow((lo + hi) / 2, axis=0)
    return p.div(p.sum(axis=1, skipna=False), axis=0)


def leads(seq) -> tuple[float, float]:
    """Máxima ventaja del local y del visitante en algún momento, con la secuencia de goles ('HAH…')."""
    if not isinstance(seq, str):
        return math.nan, math.nan
    d = top_h = top_a = 0
    for g in seq:
        d += 1 if g == "H" else -1
        top_h, top_a = max(top_h, d), max(top_a, -d)
    return top_h, top_a


def team_context(df: pd.DataFrame) -> pd.DataFrame:
    """Lo que se sabía de cada equipo antes del partido, con los partidos de liga anteriores de esa temporada:
    forma (puntos por partido en sus 5 últimos; con menos de 3, NaN), puesto relativo en la tabla (0 = líder,
    1 = último; con menos de 3 partidos, NaN), días desde su partido de liga anterior (no ve copas ni Europa) y
    jornada. Columnas `<dato>_H` y `<dato>_A`, con el índice de `df`."""
    cols = [f"{c}_{s}" for c in ("forma", "puesto", "descanso", "jornada") for s in ("H", "A")]
    out = pd.DataFrame(np.nan, index=df.index, columns=cols)
    need = {"HomeTeam", "AwayTeam", "FTHG", "FTAG", "fecha", "liga", "temporada"}
    if df.empty or not need <= set(df.columns):
        return out
    goals = df[["FTHG", "FTAG"]].apply(pd.to_numeric, errors="coerce")
    for _, part in df[df["fecha"].notna()].groupby(["liga", "temporada"]):
        table: dict[str, list[float]] = {}  # equipo -> [puntos, diferencia, goles a favor, jugados]
        hist: dict[str, list[tuple[pd.Timestamp, int]]] = {}  # equipo -> [(fecha, puntos)]
        for day, rows in part.groupby("fecha", sort=True):
            order = sorted(table, key=lambda t: (-table[t][0], -table[t][1], -table[t][2]))
            pos = {t: i / max(1, len(order) - 1) for i, t in enumerate(order)}
            for idx, home, away in zip(rows.index, rows["HomeTeam"], rows["AwayTeam"]):
                for side, team in (("H", home), ("A", away)):
                    h = hist.get(team, [])
                    if len(h) >= 3:
                        out.at[idx, f"forma_{side}"] = sum(p for _, p in h[-5:]) / len(h[-5:])
                        out.at[idx, f"puesto_{side}"] = pos.get(team, np.nan)
                    if h:
                        out.at[idx, f"descanso_{side}"] = (day - h[-1][0]).days
                    out.at[idx, f"jornada_{side}"] = len(h) + 1
            for idx, home, away in zip(rows.index, rows["HomeTeam"], rows["AwayTeam"]):
                hg, ag = goals.at[idx, "FTHG"], goals.at[idx, "FTAG"]
                if pd.isna(hg) or pd.isna(ag):
                    continue
                for team, gf, ga in ((home, hg, ag), (away, ag, hg)):
                    pts = 3 if gf > ga else 1 if gf == ga else 0
                    row = table.setdefault(team, [0, 0, 0, 0])
                    row[0], row[1], row[2], row[3] = row[0] + pts, row[1] + gf - ga, row[2] + gf, row[3] + 1
                    hist.setdefault(team, []).append((day, pts))
    return out


def with_context(cand: pd.DataFrame, ctx: pd.DataFrame) -> pd.DataFrame:
    """Añade a cada candidata (1 o 2) el contexto del equipo apostado (`_sel`) y del rival (`_rival`). En el empate,
    NaN."""
    out = cand.copy()
    for col in ("forma", "puesto", "descanso", "jornada"):
        h, a = ctx[f"{col}_H"].reindex(out["partido"]).to_numpy(), ctx[f"{col}_A"].reindex(out["partido"]).to_numpy()
        home, away = out["resultado"].eq("H").to_numpy(), out["resultado"].eq("A").to_numpy()
        out[f"{col}_sel"] = np.where(home, h, np.where(away, a, np.nan))
        out[f"{col}_rival"] = np.where(home, a, np.where(away, h, np.nan))
    return out


def candidates(df: pd.DataFrame) -> pd.DataFrame:
    """Una fila por partido y resultado (1, X, 2): cuota de bet365, probabilidad sin margen de bet365 (p_casa), de
    cada referencia (p_betfair, p_pinnacle, p_media) y de cada cierre (pc_pinnacle, pc_betfair, pc_bet365), la cuota
    máxima y la media del mercado (cuota_max, cuota_media), el margen de Betfair en el partido (margen_betfair: suma de
    1/cuota − 1, poco margen = mucho dinero en la bolsa), si gana y el beneficio por euro apostado. `pc_bolsa` es
    el cierre de Pinnacle o, si falta, el de Betfair. Las columnas acabadas en `_pot` quitan el margen con el método
    de potencia. Si `df` trae la columna `goles`, añade
    `con_goles` y `alcanza` (el equipo se puso dos goles por delante en algún momento)."""
    if df.empty:
        return pd.DataFrame()
    book = _odds(df, BOOK)
    raw = {f"cuota_{k}": _odds(df, v) for k, v in MARKET.items()}
    bf = _odds(df, REFS["betfair"])
    raw["margen_betfair"] = pd.DataFrame({s: (1 / bf).sum(axis=1, skipna=False) - 1 for s in SIDES})
    probs = {}
    for suffix, method in (("", "mult"), ("_pot", "pot")):
        probs[f"p_casa{suffix}"] = fair(book, method)
        for k, v in REFS.items():
            probs[f"p_{k}{suffix}"] = fair(_odds(df, v), method)
        for k, v in CLOSES.items():
            probs[f"pc_{k}{suffix}"] = fair(_odds(df, v), method)
    top = pd.DataFrame([leads(x) for x in (df["goles"] if "goles" in df else [None] * len(df))],
                       index=df.index, columns=["H", "A"])
    settled = df["FTR"].isin(SIDES).to_numpy()
    parts = []
    for side in SIDES:
        part = pd.DataFrame({"partido": df.index, "liga": df["liga"].to_numpy(), "temporada": df["temporada"].to_numpy(),
                             "fecha": df["fecha"].to_numpy(), "resultado": side, "cuota": book[side].to_numpy(),
                             "gana": df["FTR"].eq(side).to_numpy(), "con_goles": top["H"].notna().to_numpy(),
                             "alcanza": (top[side] >= FOOTBALL_LEAD).to_numpy() if side in top else False})
        for col, p in {**probs, **raw}.items():
            part[col] = p[side].to_numpy()
        parts.append(part[settled])
    out = pd.concat(parts, ignore_index=True)
    out = out[out["cuota"].notna()].reset_index(drop=True)
    for suffix in ("", "_pot"):
        out[f"pc_bolsa{suffix}"] = out[f"pc_pinnacle{suffix}"].fillna(out[f"pc_betfair{suffix}"])
    out["p_mejor"] = out["pc_bolsa"].fillna(out["p_pinnacle"]).fillna(out["p_betfair"]).fillna(out["p_media"])
    out["beneficio"] = np.where(out["gana"], out["cuota"] - 1, -1.0)
    return out


def signals(cand: pd.DataFrame, ref: str, lo: float, hi: float | None = None, suffix: str = "",
            extra: pd.Series | None = None) -> pd.DataFrame:
    """Cuotas de bet365 con ventaja según `ref` entre `lo` y `hi` y los filtros de las ganadoras (cuota de 1,30 a 5;
    la referencia y bet365 sin margen a menos de 12 puntos). Con `extra` (lo que añade la oferta de pago anticipado a
    la probabilidad de cobrar, por fila) la ventaja la incluye. Añade `ev`."""
    p = cand[f"p_{ref}{suffix}"]
    ev = (p + (0.0 if extra is None else extra)) * cand["cuota"] - 1
    ok = cand["cuota"].between(MIN_ODDS, MAX_ODDS) & (p - cand[f"p_casa{suffix}"]).abs().le(MAX_GAP) & ev.ge(lo)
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


def metrics(sig: pd.DataFrame, suffix: str = "", offer=None) -> dict:
    """Apuestas, partidos, ventaja y cuota medias, acierto, CLV frente a cada cierre sin margen y rentabilidad, con
    intervalos del 95 % por partido (si un partido tiene dos apuestas cuentan como una: su media). Con `offer`
    (función fila → lo que añade el pago anticipado según una probabilidad) el CLV la suma y la apuesta se cobra
    también si el equipo se puso dos goles por delante."""
    if sig.empty:
        return {"apuestas": 0, "partidos": 0}
    s = sig.copy()
    for col, close in (("clv_bolsa", f"pc_bolsa{suffix}"), ("clv_bet365", f"pc_bet365{suffix}")):
        add = offer(s, s[close]) if offer is not None else 0.0
        s[col] = (s[close] + add) * s["cuota"] - 1
    if offer is not None:
        s["gana"] = s["gana"] | s["alcanza"]
        s["beneficio"] = np.where(s["gana"], s["cuota"] - 1, -1.0)
    per = s.groupby("partido")[["clv_bolsa", "clv_bet365", "beneficio"]].mean()
    out = {"apuestas": len(s), "partidos": len(per), "cuota": float(s["cuota"].mean()), "acierto": float(s["gana"].mean()),
           "ev": float(s["ev"].mean()) if "ev" in s else float("nan")}
    for col in ("clv_bolsa", "clv_bet365", "beneficio"):
        out[col], out[f"{col}_ic"] = _mean_ci(per[col])
        out[f"{col}_n"] = int(per[col].notna().sum())
    return out


# ------------------------------------------------------------------------------------- goles minuto a minuto
# Oferta de bet365 «Pago anticipado»: la apuesta sencilla al 1 o al 2 del 1X2 se paga como ganada si el equipo se pone
# dos goles por delante, aunque luego no gane. Para medir lo que vale hace falta el orden de los goles, que no está en
# football-data.co.uk: sale del marcador de ESPN (gratis, también desde GitHub Actions).
ESPN = "https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard"
EXTRA_BINS = np.round(np.arange(0.0, 1.0001, 0.1), 2)


def parse_goals(event: dict) -> dict | None:
    """Partido terminado de ESPN con sus goles en orden ('H' local, 'A' visitante). `goles` es None si la secuencia
    no cuadra con el resultado."""
    comp = (event.get("competitions") or [{}])[0]
    status = (comp.get("status") or event.get("status") or {}).get("type") or {}
    side = {c.get("homeAway"): c for c in comp.get("competitors") or []}
    if not status.get("completed") or set(side) != {"home", "away"}:
        return None
    try:
        gl, gv = int(side["home"].get("score")), int(side["away"].get("score"))
    except (TypeError, ValueError):
        return None
    team = {h: side[h].get("team") or {} for h in side}
    who = {str(team[h].get("id") or side[h].get("id")): h[0].upper() for h in side}
    goals, own = [], []
    for d in comp.get("details") or []:
        if d.get("scoringPlay") and not d.get("shootout"):
            goals.append(who.get(str((d.get("team") or {}).get("id")), "?"))
            own.append(bool(d.get("ownGoal")))
    seq = "".join(goals)
    if (seq.count("H"), seq.count("A")) != (gl, gv) and any(own):  # gol en propia: puede venir con el otro equipo
        flipped = "".join({"H": "A", "A": "H"}.get(g, g) if o else g for g, o in zip(goals, own))
        seq = flipped if (flipped.count("H"), flipped.count("A")) == (gl, gv) else seq
    ok = (seq.count("H"), seq.count("A")) == (gl, gv)
    return {"fecha": str(event.get("date") or comp.get("date") or "")[:10], "gl": gl, "gv": gv,
            "local": team["home"].get("displayName"), "local_corto": team["home"].get("shortDisplayName"),
            "visitante": team["away"].get("displayName"), "visitante_corto": team["away"].get("shortDisplayName"),
            "goles": seq if ok else None}


def _months(dates: pd.Series) -> list[str]:
    d = pd.to_datetime(dates).dropna()
    both = pd.concat([d - pd.Timedelta(days=1), d, d + pd.Timedelta(days=1)])
    return sorted(both.dt.strftime("%Y%m").unique())


def espn_goals(dest: Path, df: pd.DataFrame, log=print, get=None, today: date | None = None) -> pd.DataFrame:
    """Partidos de ESPN (con sus goles en orden) de las ligas y meses de `df`. Caché por liga y mes; los dos últimos
    meses se vuelven a pedir."""
    if df.empty:
        return pd.DataFrame()
    dest.mkdir(parents=True, exist_ok=True)
    get = get or requests.get
    today = today or date.today()
    recent = {f"{today:%Y%m}", f"{today.replace(day=1) - timedelta(days=1):%Y%m}"}
    jobs = [(lg, ym) for lg in sorted(set(df["liga"])) if lg in ESPN_LEAGUES
            for ym in _months(df.loc[df["liga"] == lg, "fecha"])]

    def fetch(job: tuple[str, str]) -> tuple[str, list[dict]]:
        lg, ym = job
        path = dest / f"{ESPN_LEAGUES[lg]}_{ym}.json"
        if path.exists() and ym not in recent:
            return lg, json.loads(path.read_text())
        y, m = int(ym[:4]), int(ym[4:])
        last = (date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1)).day
        rows: list[dict] = []
        for dates in (ym, f"{ym}01-{ym}{last:02d}"):
            try:
                resp = get(ESPN.format(slug=ESPN_LEAGUES[lg]), params={"dates": dates, "limit": 1000}, timeout=30,
                           headers={"User-Agent": "Mozilla/5.0"})
                resp.raise_for_status()
                events = resp.json().get("events") or []
            except (requests.RequestException, ValueError) as exc:
                log(f"[aviso] ESPN {lg} {ym}: {exc}")
                return lg, []
            rows = [r for r in map(parse_goals, events) if r]
            if events:
                break
        if rows:
            path.write_text(json.dumps(rows))
        return lg, rows

    out = []
    with ThreadPoolExecutor(6) as pool:
        for lg, rows in pool.map(fetch, jobs):
            out += [dict(r, liga=lg) for r in rows]
    log(f"ESPN: {len(out)} partidos terminados en {len(jobs)} meses de liga")
    return pd.DataFrame(out)


_GENERIC = {"fc", "cf", "afc", "ac", "sc", "ssc", "as", "rc", "rcd", "cd", "ud", "sd", "sv", "vfl", "vfb", "tsg", "fsv",
            "bv", "ss", "us", "club", "de", "del", "la", "le", "fk", "sk", "ca", "stade", "olympique", "calcio", "1"}
_WEAK = {"united", "city", "town", "real", "athletic", "atletico", "sporting", "inter", "rovers", "wanderers", "albion",
         "county", "hotspur", "racing", "union", "borussia", "eintracht", "bayer", "deportivo", "north", "west"}


def _tokens(name) -> list[str]:
    s = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().lower()
    return [t for t in "".join(ch if ch.isalnum() else " " for ch in s).split() if t not in _GENERIC]


def name_score(a, *others) -> float:
    """Parecido (0 a 1) entre un nombre de football-data.co.uk («Man United») y los de ESPN («Manchester United»)."""
    ta, best = _tokens(a), 0.0
    for b in others:
        tb = _tokens(b)
        if not ta or not tb:
            continue
        score = SequenceMatcher(None, " ".join(ta), " ".join(tb)).ratio()
        for x in ta:
            for y in tb:
                if len(x) >= 3 and len(y) >= 3 and (x.startswith(y) or y.startswith(x)):
                    score = max(score, 0.5 if x in _WEAK and x == y else 0.9 if x == y else 0.8)
        best = max(best, score)
    return best


def attach_goals(df: pd.DataFrame, espn: pd.DataFrame) -> pd.Series:
    """Goles en orden de cada partido de `df` según ESPN: misma liga, fecha (±1 día) y resultado, y los nombres más
    parecidos. None si no aparece o la secuencia no cuadra."""
    out = pd.Series(None, index=df.index, dtype=object)
    if espn.empty or df.empty or not {"FTHG", "FTAG"} <= set(df.columns):
        return out
    index: dict[tuple, list[dict]] = {}
    for r in espn.to_dict("records"):
        index.setdefault((r["liga"], r["fecha"], int(r["gl"]), int(r["gv"])), []).append(r)
    hg, ag = pd.to_numeric(df["FTHG"], errors="coerce"), pd.to_numeric(df["FTAG"], errors="coerce")
    for i in df.index[df["fecha"].notna() & hg.notna() & ag.notna()]:
        day, liga = df.at[i, "fecha"], df.at[i, "liga"]
        cands = [r for k in (0, -1, 1)
                 for r in index.get((liga, f"{day + pd.Timedelta(days=k):%Y-%m-%d}", int(hg[i]), int(ag[i])), [])]
        if not cands:
            continue
        scored = sorted((((name_score(df.at[i, "HomeTeam"], c["local"], c["local_corto"])
                           + name_score(df.at[i, "AwayTeam"], c["visitante"], c["visitante_corto"])) / 2, n)
                         for n, c in enumerate(cands)), reverse=True)
        best, n = scored[0]
        clear = len(scored) == 1 or best - scored[1][0] >= 0.1
        if clear and (best >= 0.5 or (len(cands) == 1 and best >= 0.3)):
            out[i] = cands[n]["goles"]
    return out


def extra_table(cand: pd.DataFrame) -> pd.DataFrame:
    """Por tramos de probabilidad de ganar (la mejor estimación: el cierre sin margen de Pinnacle o Betfair, o si no
    la referencia previa): cuántos equipos se pusieron dos goles por delante y cuántos de ellos no ganaron, que es lo
    que la oferta paga de más."""
    obs = cand[cand["con_goles"] & cand["resultado"].isin(["H", "A"]) & cand["p_mejor"].notna()]
    obs = obs.assign(extra=obs["alcanza"] & ~obs["gana"])
    t = obs.groupby(pd.cut(obs["p_mejor"], EXTRA_BINS, include_lowest=True), observed=True).agg(
        n=("extra", "size"), p=("p_mejor", "mean"), alcanza=("alcanza", "mean"), extra=("extra", "mean"))
    t["no_gana"] = t["extra"] / t["alcanza"].where(t["alcanza"] > 0)
    return t


def offer_fn(cand: pd.DataFrame, min_n: int = 100):
    """Función (filas, probabilidad de ganar) → lo que añade el pago anticipado a la probabilidad de cobrar (0 en
    el empate). Interpola la tabla de las otras temporadas, para no medir la oferta con los partidos apostados."""
    tables = {}
    for season in cand["temporada"].unique():
        t = extra_table(cand[cand["temporada"] != season])
        t = t[t["n"] >= min_n]
        tables[season] = (t["p"].to_numpy(dtype=float), t["extra"].to_numpy(dtype=float))

    def extra(rows: pd.DataFrame, p: pd.Series) -> pd.Series:
        out = pd.Series(np.nan, index=rows.index)
        for season, part in rows.groupby("temporada"):
            xs, ys = tables.get(season, (np.array([]), np.array([])))
            if len(xs):
                out[part.index] = np.interp(p[part.index].astype(float), xs, ys)
        out[rows["resultado"].eq("D")] = 0.0
        return out.where(p.notna())

    return extra


# -------------------------------------------------------------------------------------------------- informe
def _pct(x, d=1) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    return f"{x * 100:+.{d}f} %".replace(".", ",").replace("-", "−")


def _p(x, d=1) -> str:
    """Proporción como porcentaje sin signo («1,86 %»)."""
    return "–" if x is None or pd.isna(x) else f"{x * 100:.{d}f} %".replace(".", ",")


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

    L += ["", "### Comprobación: quitando el margen con el método de potencia", "",
          "El método proporcional da de más a las cuotas altas (empates y visitantes) y puede inventar ventaja y CLV "
          "en ellas. Aquí la referencia, bet365 y los cierres se calculan con el método de potencia.", "",
          "| Referencia | Ventaja | Por semana " + HEAD, "|---|---|---|---|---|---|---|---|---|"]
    for ref in REFS:
        has = cand[f"p_{ref}_pot"].notna()
        if not has.any():
            continue
        weeks = _weeks(cand.loc[has & cand["liga"].isin(TOP5), "fecha"])
        for lo, hi, label in BANDS:
            sig = signals(cand, ref, lo, hi, "_pot")
            per_week = sig["liga"].isin(TOP5).sum() / weeks
            L.append(_row(REF_NAMES[ref], metrics(sig, "_pot"), f" {label} | {per_week:.1f} |".replace(".", ",")))

    ref = next((r for r in REFS if cand[f"p_{r}"].notna().any()), None)
    if ref is not None:
        L += ["", f"## {REF_NAMES[ref]}, ventaja de 3 % o más, por partes", ""]
        L += _parts(signals(cand, ref, 0.03))
    if cand["con_goles"].any():
        L += _offer_section(cand)
        L += _context_section(cand, df)
    L += _others_section(cand, df)
    return "\n".join(L).rstrip() + "\n"


def _parts(sig: pd.DataFrame, offer=None) -> list[str]:
    L = []
    groups = [("Resultado", sig["resultado"].map(SIDE_NAMES)),
              ("Cuota", pd.cut(sig["cuota"], [MIN_ODDS, 2.0, 3.0, MAX_ODDS + 1e-9], right=False,
                               labels=["1,30–2", "2–3", "3–5"]).astype(str)),
              ("Liga", sig["liga"].map(LEAGUES)), ("Temporada", sig["temporada"].map(_season))]
    for title, key in groups:
        L += [f"| {title} " + HEAD, "|---|---|---|---|---|---|---|"]
        L += [_row(str(k), metrics(part, offer=offer)) for k, part in sig.groupby(key, sort=True)]
        L.append("")
    return L


OFFER_REFS = {**{k: REF_NAMES[k] for k in REFS}, "casa": "bet365 sin margen (solo la oferta)"}


def _offer_section(cand: pd.DataFrame) -> list[str]:
    """La regla con el pago anticipado de bet365 (2 goles de ventaja) en el 1 y el 2."""
    games = cand.drop_duplicates("partido")
    have = games.groupby("liga")["con_goles"].agg(["sum", "size"])
    L = ["", "## Con el pago anticipado de bet365 (dos goles de ventaja)", "",
         "bet365 paga como ganada la apuesta al 1 o al 2 si ese equipo se pone dos goles por delante, aunque luego no "
         "gane. El orden de los goles sale de ESPN: "
         f"{_n(int(have['sum'].sum()))} de {_n(int(have['size'].sum()))} partidos ("
         + ", ".join(f"{LEAGUES[lg]} {r['sum'] / r['size'] * 100:.0f} %" for lg, r in have.iterrows()) + ").",
         "", "### Cuánto vale la oferta", "",
         "| Prob. de ganar (cierre sin margen) | Equipos | Se ponen 2 arriba | Se ponen 2 arriba y no ganan "
         "(lo que añade la oferta) | De los que se ponen 2 arriba, no ganan |", "|---|---|---|---|---|"]
    for tramo, r in extra_table(cand).iterrows():
        L.append(f"| {max(0, tramo.left) * 100:.0f}–{tramo.right * 100:.0f} % | {_n(int(r['n']))} | {_p(r['alcanza'])} "
                 f"| {_p(r['extra'], 2)} | {_p(r['no_gana'])} |")
    offer = offer_fn(cand)
    pool = cand[cand["con_goles"] & cand["resultado"].isin(["H", "A"])]
    L += ["", "### La regla con la oferta (solo 1 y 2)", "",
          "Ventaja = (probabilidad de la referencia + lo que añade la oferta) × cuota − 1, con la tabla de las otras "
          "temporadas. CLV igual, con el cierre. Rentabilidad liquidando con la oferta (cobra si gana o si se puso dos "
          "goles arriba); «Acierto» son las cobradas.", "",
          "| Referencia | Ventaja | Por semana " + HEAD, "|---|---|---|---|---|---|---|---|---|"]
    best = None
    for ref, name in OFFER_REFS.items():
        has = pool[f"p_{ref}"].notna()
        if not has.any():
            continue
        weeks = _weeks(pool.loc[has & pool["liga"].isin(TOP5), "fecha"])
        for lo, hi, label in BANDS:
            sig = signals(pool, ref, lo, hi, extra=offer(pool, pool[f"p_{ref}"]))
            per_week = sig["liga"].isin(TOP5).sum() / weeks
            L.append(_row(name, metrics(sig, offer=offer), f" {label} | {per_week:.1f} |".replace(".", ",")))
            if best is None and ref != "casa" and lo == 0.03 and hi is None:
                best = (name, sig)
    L += ["", "Con el método de potencia (referencia, bet365 y cierres), ventaja de 3 % o más:", "",
          "| Referencia | Ventaja | Por semana " + HEAD, "|---|---|---|---|---|---|---|---|---|"]
    for ref, name in OFFER_REFS.items():
        has = pool[f"p_{ref}_pot"].notna()
        if not has.any():
            continue
        weeks = _weeks(pool.loc[has & pool["liga"].isin(TOP5), "fecha"])
        sig = signals(pool, ref, 0.03, None, "_pot", extra=offer(pool, pool[f"p_{ref}_pot"]))
        per_week = sig["liga"].isin(TOP5).sum() / weeks
        L.append(_row(name, metrics(sig, "_pot", offer=offer), f" 3 % o más | {per_week:.1f} |".replace(".", ",")))
    L += ["", "### ¿Cuánto es de la oferta y cuánto del precio? (ventaja de 3 % o más)", "",
          "«Prevista»: lo que la tabla de las otras temporadas suma a la probabilidad de cobrar, de media. «Real»: las "
          "apuestas que se cobraron solo por la oferta (se pusieron 2 arriba y no ganaron). «CLV sin la oferta»: solo "
          "el precio frente al cierre.", "",
          "| Referencia | Ligas | Apuestas | Oferta prevista | Oferta real | CLV sin la oferta | CLV con la oferta "
          "| Rentabilidad (IC 95 %) |", "|---|---|---|---|---|---|---|---|"]
    for ref in ("betfair", "pinnacle"):
        if not pool[f"p_{ref}"].notna().any():
            continue
        sig = signals(pool, ref, 0.03, extra=offer(pool, pool[f"p_{ref}"]))
        for label, part in (("Todas", sig), ("5 grandes", sig[sig["liga"].isin(TOP5)])):
            if part.empty:
                continue
            m, bare = metrics(part, offer=offer), metrics(part)
            L.append(f"| {REF_NAMES[ref]} | {label} | {_n(len(part))} | {_p(offer(part, part[f'p_{ref}']).mean(), 2)} "
                     f"| {_p((part['alcanza'] & ~part['gana']).mean(), 2)} | {_pct(bare['clv_bolsa'])} "
                     f"| {_pct(m['clv_bolsa'])} | {_pct(m['beneficio'])} ({_ci(m['beneficio_ic'])}) |")
    if best is not None:
        L += ["", f"### {best[0]} con la oferta, ventaja de 3 % o más, por partes", ""]
        L += _parts(best[1], offer)
    return L


# Grupos de contexto: (título, función candidatas → etiqueta por fila, orden de las etiquetas)
def _bins(x: pd.Series, edges, labels) -> pd.Series:
    """Tramos con las etiquetas en su orden (no alfabético); NaN fuera de los tramos."""
    return pd.cut(x, edges, labels=labels, right=False)


def _month_stage(fecha: pd.Series) -> pd.Series:
    m = pd.to_datetime(fecha).dt.month
    stage = np.select([m.isin([7, 8, 9]), m.isin([4, 5, 6])], ["inicio (jul–sep)", "final (abr–jun)"], "mitad (oct–mar)")
    return pd.Series(pd.Categorical(stage, ["inicio (jul–sep)", "mitad (oct–mar)", "final (abr–jun)"]),
                     index=fecha.index)


CONTEXT_GROUPS = (
    ("Local o visitante", lambda c: c["resultado"].map(SIDE_NAMES), None),
    ("Cuota", lambda c: _bins(c["cuota"], [MIN_ODDS, 2.5, 3.5, 4.25, MAX_ODDS + 1e-9],
                              ["1,30–2,50", "2,50–3,50", "3,50–4,25", "4,25–5"]), None),
    ("Forma del apostado (puntos por partido, 5 últimos)",
     lambda c: _bins(c["forma_sel"], [0, 1, 1.6, 3.01], ["mala (< 1)", "normal (1–1,6)", "buena (≥ 1,6)"]), None),
    ("Forma del rival", lambda c: _bins(c["forma_rival"], [0, 1, 1.6, 3.01],
                                        ["mala (< 1)", "normal (1–1,6)", "buena (≥ 1,6)"]), None),
    ("Puesto del apostado", lambda c: _bins(c["puesto_sel"], [0, 0.25, 0.75, 1.01],
                                            ["arriba (primer cuarto)", "en medio", "abajo (último cuarto)"]), None),
    ("Puesto del rival", lambda c: _bins(c["puesto_rival"], [0, 0.25, 0.75, 1.01],
                                         ["arriba (primer cuarto)", "en medio", "abajo (último cuarto)"]), None),
    ("Descanso (días desde su partido de liga anterior, apostado − rival)",
     lambda c: _bins(c["descanso_sel"] - c["descanso_rival"], [-99, -2, 3, 99],
                     ["3+ días menos", "parecido", "3+ días más"]), None),
    ("Momento de la temporada", lambda c: _month_stage(c["fecha"]), None),
)


def _group_rows(sig: pd.DataFrame, offer, min_n: int = 15) -> list[str]:
    L = []
    for title, fn, _ in CONTEXT_GROUPS:
        key = fn(sig)
        rows = [_row(str(k), metrics(part, offer=offer)) for k, part in sig.groupby(key, sort=True, observed=True)
                if len(part) >= min_n]
        if rows:
            L += [f"| {title} " + HEAD, "|---|---|---|---|---|---|---|", *rows, ""]
    return L


def _resid(x: pd.DataFrame) -> tuple[int, float, tuple[float, float] | None]:
    """Partidos, residuo medio (gana − probabilidad de cierre sin margen) e IC 95 %."""
    r = x["gana"].astype(float) - x["pc_bolsa"]
    m, ic = _mean_ci(r)
    return int(r.notna().sum()), m, ic


def _resid_row(name: str, x: pd.DataFrame) -> str:
    n, m, ic = _resid(x)
    if not n:
        return f"| {name} | 0 | | | |"
    real, close = x["gana"].mean(), x.loc[x["pc_bolsa"].notna(), "pc_bolsa"].mean()
    return f"| {name} | {_n(n)} | {_p(real)} | {_p(close)} | {_pct(m)} ({_ci(ic)}) |"


def _context_section(cand: pd.DataFrame, df: pd.DataFrame) -> list[str]:
    """Qué decide si una apuesta de fútbol es buena: la regla con la oferta por liga y temporada y por contexto, y si
    el cierre ya incluye el factor campo, la forma, la tabla y el descanso (el residuo frente al cierre)."""
    cand = with_context(cand, team_context(df))
    offer = offer_fn(cand)
    pool = cand[cand["con_goles"] & cand["resultado"].isin(["H", "A"])]
    L = ["", "## Qué decide si una apuesta de fútbol es buena", "",
         "La regla con el pago anticipado (ventaja ≥ 3 %) partida por liga y temporada, y por el contexto del partido. "
         "El contexto se calcula con los partidos de liga anteriores de la temporada: forma = puntos por partido en "
         "los 5 últimos; puesto = posición en la tabla (cuarto de arriba, medio, cuarto de abajo); descanso = días "
         "desde el partido de liga anterior (no ve copas ni Europa). Solo grupos con 15 apuestas o más."]
    for ref in ("betfair", "pinnacle"):
        if not pool[f"p_{ref}"].notna().any():
            continue
        sig = signals(pool, ref, 0.03, extra=offer(pool, pool[f"p_{ref}"]))
        if sig.empty:
            continue
        L += ["", f"### {REF_NAMES[ref]}: liga × temporada (CLV frente al cierre, con la oferta)", "",
              "| Liga | " + " | ".join(_season(s) for s in sorted(sig["temporada"].unique())) + " | Todas |",
              "|---|" + "---|" * (sig["temporada"].nunique() + 1)]
        for lg in [x for x in LEAGUES if x in set(sig["liga"])]:
            part = sig[sig["liga"] == lg]
            cells = []
            for s in sorted(sig["temporada"].unique()):
                m = metrics(part[part["temporada"] == s], offer=offer)
                cells.append(f"{_pct(m['clv_bolsa'])} (n {m['apuestas']})" if m["apuestas"] else "–")
            m = metrics(part, offer=offer)
            cells.append(f"**{_pct(m['clv_bolsa'])}** ({_ci(m['clv_bolsa_ic'])}; n {m['apuestas']}; "
                         f"rentab. {_pct(m['beneficio'])})")
            L.append(f"| {LEAGUES[lg]} | " + " | ".join(cells) + " |")
        L += ["", f"### {REF_NAMES[ref]}: por contexto del partido", ""]
        L += _group_rows(sig, offer)

    # ¿Lo incluye ya el cierre? Residuo medio (gana − probabilidad de cierre sin margen) de todos los 1, X y 2
    base = cand[cand["pc_bolsa"].notna()]
    if base.empty:
        return L
    L += ["", "### ¿El cierre ya incluye el factor campo, la forma, la tabla y el descanso?", "",
          "Todos los partidos con cierre de Pinnacle o Betfair. «Residuo» = gana − probabilidad de cierre sin margen: "
          "si es 0, el mercado ya lo descuenta y el factor no sirve para elegir apuestas; si es positivo, ese "
          "resultado sale más de lo que dice el cierre.", "",
          "| Grupo | Partidos | Sale | Prob. de cierre | Residuo (IC 95 %) |", "|---|---|---|---|---|"]
    for side in SIDES:
        L.append(_resid_row(f"Todos: {SIDE_NAMES[side]}", base[base["resultado"] == side]))
    L += ["", "| Liga: local (1) y empate (X) | Partidos | Sale | Prob. de cierre | Residuo (IC 95 %) |",
          "|---|---|---|---|---|"]
    for lg in [x for x in LEAGUES if x in set(base["liga"])]:
        for side in ("H", "D"):
            L.append(_resid_row(f"{LEAGUES[lg]}: {SIDE_NAMES[side]}", base[(base["liga"] == lg)
                                                                             & (base["resultado"] == side)]))
    ha = base[base["resultado"].isin(["H", "A"])]
    for title, fn, _ in CONTEXT_GROUPS[2:]:
        key = fn(ha)
        L += ["", f"| {title} (1 y 2) | Partidos | Sale | Prob. de cierre | Residuo (IC 95 %) |",
              "|---|---|---|---|---|"]
        L += [_resid_row(str(k), part) for k, part in ha.groupby(key, sort=True, observed=True)]
    return L


# ------------------------------------------------------------------------------------------------ otras casas
# Fuentes de la tabla de precisión: (nombre, prefijos antes del partido, prefijos de cierre)
SOURCES = (("bet365", BOOK, CLOSES["bet365"]), ("Betfair Exchange", REFS["betfair"], CLOSES["betfair"]),
           ("Pinnacle", REFS["pinnacle"], CLOSES["pinnacle"]), ("Media del mercado", REFS["media"], ("AvgC",)))


def accuracy(df: pd.DataFrame, sources: tuple[tuple[str, tuple[str, ...]], ...]) -> list[dict]:
    """Log loss, Brier y margen de las probabilidades sin margen de cada fuente, en los mismos partidos (los que
    tienen las tres cuotas de todas). `dif`/`dif_ic`: log loss de la fuente menos el de la primera, con su IC 95 %
    por partido (pareado). Menos log loss = mejor."""
    odds = {name: _odds(df, pre) for name, pre in sources}
    ok = df["FTR"].isin(SIDES)
    for o in odds.values():
        ok &= o.notna().all(axis=1)
    if not ok.any():
        return []
    y = pd.DataFrame({s: df.loc[ok, "FTR"].eq(s).astype(float) for s in SIDES})
    losses, out = {}, []
    for name, o in odds.items():
        q = fair(o[ok])
        losses[name] = -np.log((q * y).sum(axis=1))
        out.append({"fuente": name, "partidos": int(ok.sum()), "log_loss": float(losses[name].mean()),
                    "brier": float(((q - y) ** 2).sum(axis=1).mean()),
                    "margen": float((1 / o[ok]).sum(axis=1).mean() - 1)})
    first = next(iter(losses.values()))
    for row, loss in zip(out, losses.values()):
        row["dif"], row["dif_ic"] = _mean_ci(loss - first)
    return out


def _num(x, d=4) -> str:
    return f"{x:.{d}f}".replace(".", ",").replace("-", "−")


def _agree(ev: pd.Series) -> pd.Series:
    """¿Ve ventaja otra referencia? Por tramos de su ventaja (con la oferta)."""
    labels = ["también ve 3 % o más", "ve 0–3 %", "ve −3–0 %", "no la ve (< −3 %)"]
    cat = pd.cut(ev, [-np.inf, -0.03, 0, 0.03, np.inf], right=False, labels=labels[::-1])
    return pd.Series(pd.Categorical(cat, labels), index=ev.index)


def _best_price(c: pd.DataFrame) -> pd.Series:
    """bet365 frente a la cuota máxima del mercado (la de la casa que más paga)."""
    gap = c["cuota_max"] / c["cuota"] - 1
    labels = ["bet365 paga lo que más paga el mercado", "otra casa paga hasta un 3 % más", "otra casa paga un 3 % más o más"]
    vals = np.select([gap <= 0.0005, gap < 0.03], labels[:2], labels[2]).astype(object)
    vals[gap.isna().to_numpy()] = None
    return pd.Series(pd.Categorical(vals, labels), index=c.index)


OTHER_GROUPS = (
    ("bet365 y la cuota máxima del mercado", _best_price),
    ("bet365 frente a la cuota media del mercado (cuota / media − 1)",
     lambda c: _bins(c["cuota"] / c["cuota_media"] - 1, [-1, 0.03, 0.06, 0.10, 99],
                     ["menos de 3 %", "3–6 %", "6–10 %", "10 % o más"])),
    ("Margen de Betfair en ese momento (suma de 1/cuota − 1; poco margen = mucho dinero en la bolsa)",
     lambda c: _bins(c["margen_betfair"], [-1, 0.01, 0.02, 0.04, 99], ["menos de 1 %", "1–2 %", "2–4 %", "4 % o más"])),
    ("Dispersión del mercado (cuota máxima / cuota media − 1)",
     lambda c: _bins(c["cuota_max"] / c["cuota_media"] - 1, [-1, 0.05, 0.10, 99],
                     ["menos de 5 %", "5–10 %", "10 % o más"])),
)


def _others_section(cand: pd.DataFrame, df: pd.DataFrame) -> list[str]:
    """Qué dicen las otras casas: qué fuente acierta más, y si la regla con la oferta mejora cuando la otra referencia
    y la media del mercado también ven ventaja, cuando bet365 es la que más paga, cuando se aleja de la media y cuando
    las casas no se ponen de acuerdo."""
    L = ["", "## Qué dicen las otras casas", "",
         "### ¿Qué casa acierta más?", "",
         ("Probabilidades sin margen (método proporcional) en los mismos partidos: los que tienen las cuotas de "
          "todas las fuentes. Log loss = −log(probabilidad que daba al resultado que salió); menos es mejor. "
          "«Diferencia» = log loss de la fuente menos el de bet365, partido a partido (IC 95 %): negativa = acierta "
          "más que bet365."), ""]
    for title, idx in (("Antes del partido (la cuota a la que se apuesta)", 1), ("Cierre", 2)):
        rows = accuracy(df, tuple((s[0], s[idx]) for s in SOURCES))
        if not rows:
            continue
        L += [f"| {title} | Partidos | Margen medio | Log loss | Brier | Diferencia con bet365 (IC 95 %) |",
              "|---|---|---|---|---|---|"]
        for i, r in enumerate(rows):
            dif = f"{_num(r['dif'])} ({_num(r['dif_ic'][0])} a {_num(r['dif_ic'][1])})" if i and r["dif_ic"] else "–"
            L.append(f"| {r['fuente']} | {_n(r['partidos'])} | {_p(r['margen'])} | {_num(r['log_loss'])} "
                     f"| {_num(r['brier'])} | {dif} |")
        L.append("")
    bf = _odds(df, REFS["betfair"])
    margin = (1 / bf).sum(axis=1, skipna=False) - 1
    rows = []
    for label, lo, hi in (("menos de 1 %", -1, 0.01), ("1–2 %", 0.01, 0.02), ("2–4 %", 0.02, 0.04),
                          ("4 % o más", 0.04, 99)):
        part = df[margin.ge(lo) & margin.lt(hi)]
        acc = accuracy(part, (("Pinnacle", REFS["pinnacle"]), ("Betfair", REFS["betfair"]))) if len(part) else []
        if acc and acc[1]["partidos"] >= 50:
            b = acc[1]
            ic = f"{_num(b['dif_ic'][0])} a {_num(b['dif_ic'][1])}" if b["dif_ic"] else "–"
            rows.append(f"| {label} | {_n(b['partidos'])} | {_num(acc[0]['log_loss'])} | {_num(b['log_loss'])} "
                        f"| {_num(b['dif'])} ({ic}) |")
    if rows:
        L += ["### ¿Acierta menos Betfair cuando tiene poco dinero?", "",
              ("Antes del partido. El margen de Betfair (suma de 1/cuota − 1) mide lo separados que están los precios "
               "de compra y venta: cuanto menos dinero hay en la bolsa, más margen. «Diferencia» = log loss de "
               "Betfair menos el de Pinnacle en los mismos partidos: positiva = Betfair acierta menos."), "",
              "| Margen de Betfair | Partidos | Log loss Pinnacle | Log loss Betfair | Diferencia (IC 95 %) |",
              "|---|---|---|---|---|", *rows, ""]
    if not cand["con_goles"].any():
        return L
    offer = offer_fn(cand)
    pool = cand[cand["con_goles"] & cand["resultado"].isin(["H", "A"])]
    L += [("La regla con el pago anticipado (ventaja ≥ 3 %, 1 y 2), partida por lo que dicen las demás casas en el "
           "mismo momento. La ventaja de la otra referencia y de la media también lleva la oferta. Solo grupos con 15 "
           "apuestas o más.")]
    for ref, other in (("betfair", "pinnacle"), ("pinnacle", "betfair")):
        if not pool[f"p_{ref}"].notna().any():
            continue
        sig = signals(pool, ref, 0.03, extra=offer(pool, pool[f"p_{ref}"]))
        if sig.empty:
            continue
        groups = []
        for name, col in ((REF_NAMES[other], f"p_{other}"), ("la media del mercado (sin margen)", "p_media")):
            if sig[col].notna().any():
                ev = (sig[col] + offer(sig, sig[col])) * sig["cuota"] - 1
                groups.append((f"Según {name}", _agree(ev.where(sig[col].notna()))))
        groups += [(title, fn(sig)) for title, fn in OTHER_GROUPS]
        L += ["", f"### {REF_NAMES[ref]} ve ventaja de 3 % o más: ¿qué dicen las demás?", "",
              "| Todas " + HEAD, "|---|---|---|---|---|---|---|", _row(f"{_n(len(sig))} apuestas", metrics(sig, offer=offer)),
              ""]
        for title, key in groups:
            rows = [_row(str(k), metrics(part, offer=offer)) for k, part in sig.groupby(key, sort=True, observed=True)
                    if len(part) >= 15]
            if rows:
                L += [f"| {title} " + HEAD, "|---|---|---|---|---|---|---|", *rows, ""]
    return L


# --------------------------------------------------------------------------------------------------- OddsPapi
FOOTBALL_SPORT_ID = 10
# (categoría, nombre, id esperado) de las ligas que se buscan: las del informe diario y la Champions. Se busca por nombre
# y, si no aparece, por id.
TARGETS = tuple((v[2], v[0], v[3]) for v in LEAGUE_TABLE.values() if v[3] is not None) \
    + (("International Clubs", "UEFA Champions League", 7),)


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


def fixture_signals(book: list[dict], exch: list[dict], bet: str, ref: str, now: pd.Timestamp, rules,
                    offer: bool = True) -> tuple[pd.DataFrame, dict[str, dict]]:
    """Señales 1X2 de los partidos por empezar con cuotas de las dos casas, con la regla del informe diario: las filas
    de `futbol_diario.rows` (con el pago anticipado si `offer`) valoradas con `selection.grade_frame` y que son señal
    (`selection.signal_type`), de más ventaja a menos; y cuántos partidos tiene cada torneo con cuotas de cada casa."""
    from . import futbol_diario as fd
    from .selection import grade_frame, signal_type

    count: dict[str, dict] = {}
    for f in exch:
        count.setdefault(str(f.get("tournamentId")), {"bet": 0, "ref": 0, "ambas": 0})["ref"] += \
            fd._prices(f, ref) is not None
    ex = {str(f.get("fixtureId")) for f in exch if fd._prices(f, ref) is not None}
    for f in book:
        c = count.setdefault(str(f.get("tournamentId")), {"bet": 0, "ref": 0, "ambas": 0})
        has = fd._prices(f, bet) is not None
        c["bet"] += has
        c["ambas"] += has and str(f.get("fixtureId")) in ex
    snap = {"generado": None, "partidos": []}
    horizon = pd.Timedelta(days=60)
    fd.merge(snap, book, exch, bet, ref, now, now + horizon)
    df = fd.rows(snap, now, horizon / pd.Timedelta(hours=1), offer, 1.0, rules.kelly_fraction)
    if df.empty:
        return df, count
    df = grade_frame(df.sort_values("EV", ascending=False), rules)
    return df[[signal_type(r, rules) is not None for _, r in df.iterrows()]], count


def discover(api, bet_wanted: str, ref_wanted: str, rules, offer: bool = True, log=print, max_calls: int = 7,
             now: pd.Timestamp | None = None) -> str:
    """Informe en Markdown: ligas de fútbol de OddsPapi con cuotas 1X2 de bet365.es y de Betfair Exchange ahora
    mismo, ids de torneo y de mercado, y las señales de este momento (`fixture_signals`). Se para al llegar a
    `max_calls` peticiones o si no deja las que necesitan la NBA y el fútbol el resto del mes
    (`futbol_diario.nba_reserve` y `football_reserve`, frente a MONTHLY_REQUEST_BUDGET o el límite del plan)."""
    from .futbol_diario import football_reserve, nba_reserve
    from .oddspapi import OddsPapiError

    now = pd.Timestamp.now(tz="UTC") if now is None else now
    used0, limit = api.usage()
    cap = min(api.monthly_budget, limit or api.monthly_budget)
    reserve = nba_reserve(now) + football_reserve(now)
    L = ["# Fútbol en OddsPapi: qué ligas tienen bet365.es y Betfair", "",
         f"Peticiones del mes antes de empezar: {used0} de {cap}; se guardan {reserve} para la NBA y el fútbol del "
         "resto del mes."]

    def room() -> bool:
        used, _ = api.usage()
        return used - used0 < max_calls and used + reserve < cap

    def end(msg: str) -> str:
        used, _ = api.usage()
        return "\n".join(L + ["", msg, "", f"Peticiones gastadas: {used - used0} (van {used} de {cap} este mes)."]) + "\n"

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
    sig, count = fixture_signals(book, exch, bet, ref, now, rules, offer)
    names = {str(t["tournamentId"]): _tournament_name(t) for t in found}
    L += ["", "## Cuotas 1X2 ahora mismo", "",
          f"bet365 pedido para {len(ids[:5])} ligas y Betfair para {min(3, len(ids))}.", "",
          "| Liga | Partidos con bet365 | Con Betfair | Con las dos |", "|---|---|---|---|"]
    L += [f"| {names.get(t, t)} | {c['bet']} | {c['ref']} | {c['ambas']} |" for t, c in count.items()]
    L += ["", f"## Señales de ahora (ventaja de 1 % o más según Betfair{' con el pago anticipado' if offer else ''}, "
          f"filtros de las ganadoras): {len(sig)}", ""]
    if not sig.empty:
        L += ["| Liga | Partido | Inicio | Apuesta | Cuota bet365 | Prob. Betfair | Ventaja | Veredicto |",
              "|---|---|---|---|---|---|---|---|"]
        L += [f"| {r.liga} | {r.partido} | {r.inicio} | {r.seleccion} | {r.cuota:.2f} | {r.p_ref * 100:.1f} % "
              f"| {_pct(r.ev_mercado)} | {r.veredicto} |" for r in sig.head(25).itertuples()]
    return end("Fin del sondeo.")
