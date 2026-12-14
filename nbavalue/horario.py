"""Cuándo pide cuotas la nube: según la hora de los partidos, sin gastar peticiones de OddsPapi para decidirlo.

.github/workflows/daily.yml se lanza cada media hora (en los minutos 17 y 47) y `python -m nbavalue due` decide, con el
calendario de la NBA y los partidos de fútbol de ESPN (gratis) y docs/estado.json, si esa ejecución hace la
actualización completa (`daily`) o se acaba ahí, sin commit ni peticiones. Toca:

- pedir las cuotas de un deporte si alguno de sus partidos empieza dentro de menos de ANTES_MIN + CADA + HOLGURA (la
  ejecución siguiente llegaría con menos de ANTES_MIN) y aún no está cubierto: no se han pedido las cuotas de ese deporte
  desde ANTES_MAX antes de su inicio. Así cada partido tiene cuotas de entre 30 min y 2 h antes de empezar (normalmente
  de 45 min a 1¼ h) y una consulta sirve para todos los que empiezan en las ANTES_MAX horas siguientes: los que empiezan
  seguidos comparten consulta. Si GitHub se salta o retrasa la ejecución buena, la siguiente aún las pide, hasta TARDE
  antes del inicio;
- la actualización de la mañana: la primera ejecución desde las HORA_DIARIA de cada día (hora de España). Liquida las
  apuestas con los resultados y las cuotas de cierre de la noche (resultados.json, senales.json) aunque no haya partidos.

Peticiones (simulado con los calendarios reales de la NBA y de las seis ligas del 15/12/2026 al 14/01/2027): la NBA
pide unas 109 veces al mes (unas 3 o 4 por noche) y el fútbol unas 67. Con Betfair de The Odds API (THE_ODDS_API_KEY)
cada consulta gasta 1 petición de OddsPapi (bet365): con la lista diaria de partidos terminados para los cierres, unas
206 al mes, por debajo de las 240 de MONTHLY_REQUEST_BUDGET (futbol_diario.nba_reserve y football_reserve guardan las de
los días que quedan); y unos 235 créditos de The Odds API (1 por consulta de la NBA y 1 por liga con partidos en cada
una del fútbol) de los 500. Antigüedad de las cuotas al empezar cada partido (mediana; 90 %): NBA, 33 min; 1 h.
Fútbol, 1 h; 1½ h. Con la consulta de antes (de 1 a 4 h, cada hora) era 1½ h; 2½ h en los dos. Sin The Odds API,
Betfair costaría otra petición por consulta y no cabe: ANTES_MAX tendría que volver a 4 h.

docs/estado.json: {"ultima": ISO UTC de la última actualización completa, "nba": de la última consulta de las cuotas de
la NBA, "futbol": de la última del fútbol}.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .value import LOCAL_TZ

FILE = "estado.json"
CONSULTA_ANTES_H = (0.5, 2)                    # las cuotas de cada partido, de entre 30 min y 2 h antes de su inicio
ANTES_MIN = pd.Timedelta(hours=CONSULTA_ANTES_H[0])
ANTES_MAX = pd.Timedelta(hours=CONSULTA_ANTES_H[1])
CADA = pd.Timedelta(minutes=30)                # el cron del workflow: cada media hora
HOLGURA = pd.Timedelta(minutes=15)             # lo que GitHub suele retrasar una ejecución programada
TARDE = pd.Timedelta(minutes=15)               # con menos, ya no da tiempo a apostar: no se piden
HORA_DIARIA = 8                                # la actualización de la mañana, desde las 8:00 en España
KEYS = ("ultima", "nba", "futbol")


def load(path: Path) -> dict[str, pd.Timestamp | None]:
    """docs/estado.json; sin el archivo (o ilegible), todo por hacer."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    return {k: pd.Timestamp(data[k]) if data.get(k) else None for k in KEYS}


def save(path: Path, estado: dict[str, pd.Timestamp | None]) -> Path:
    body = {k: estado[k].tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ") if estado.get(k) is not None else None
            for k in KEYS}
    path.write_text(json.dumps(body, indent=1) + "\n", encoding="utf-8")
    return path


def covered(start: pd.Timestamp, last: pd.Timestamp | None) -> bool:
    """El partido ya tiene sus cuotas: se pidieron (`last`, la última consulta de su deporte) en su ventana, desde
    ANTES_MAX antes de su inicio."""
    return last is not None and start - ANTES_MAX <= last < start


def pending(starts, last: pd.Timestamp | None, now: pd.Timestamp) -> list[pd.Timestamp]:
    """Partidos que piden la consulta de las cuotas en esta ejecución."""
    return sorted(s for s in starts if TARDE < s - now <= ANTES_MIN + CADA + HOLGURA and not covered(s, last))


def fresh(last: pd.Timestamp | None, now: pd.Timestamp) -> bool:
    """La última consulta aún vale para la página (tiene menos de ANTES_MAX)."""
    return last is not None and now - last < ANTES_MAX


def morning_due(ultima: pd.Timestamp | None, now: pd.Timestamp) -> bool:
    """Toca la actualización de la mañana: son las HORA_DIARIA o más en España y la última es de antes."""
    local = now.tz_convert(LOCAL_TZ)
    mark = local.replace(hour=HORA_DIARIA, minute=0, second=0, microsecond=0)
    return local >= mark and (ultima is None or ultima < mark)


@dataclass
class Plan:
    nba: list[pd.Timestamp]      # partidos que piden cuotas ahora
    futbol: list[pd.Timestamp]
    morning: bool

    @property
    def due(self) -> bool:
        return bool(self.nba or self.futbol or self.morning)

    def reason(self) -> str:
        """Por qué toca (o no), en una línea."""
        parts = [f"cuotas de {name}: {len(games)} partido(s) desde las {games[0].tz_convert(LOCAL_TZ):%H:%M}"
                 for name, games in (("la NBA", self.nba), ("fútbol", self.futbol)) if games]
        if self.morning:
            parts.append(f"actualización de la mañana (desde las {HORA_DIARIA}:00)")
        return "; ".join(parts) or "ningún partido pide cuotas ahora"


def plan(now: pd.Timestamp, starts: dict[str, list[pd.Timestamp]], estado: dict) -> Plan:
    """Qué toca en la ejecución de `now`: `starts`, el inicio de los partidos por jugar de cada deporte ("nba",
    "futbol"); `estado`, el de docs/estado.json."""
    return Plan(nba=pending(starts.get("nba") or [], estado.get("nba"), now),
                futbol=pending(starts.get("futbol") or [], estado.get("futbol"), now),
                morning=morning_due(estado.get("ultima"), now))
