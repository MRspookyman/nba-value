"""Distribuciones, eliminación del margen (vig), valor esperado y Kelly."""

from __future__ import annotations

import math
from dataclasses import dataclass

SQRT2 = math.sqrt(2.0)


def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / SQRT2))


def normal_between(mu: float, sd: float, lo: float, hi: float) -> float:
    return norm_cdf((hi - mu) / sd) - norm_cdf((lo - mu) / sd)


def over_integer_normal(mu: float, sd: float, line: float) -> tuple[float, float]:
    """X entera ~ N(mu, sd) con corrección de continuidad. Devuelve (P(X > line), P(push)).

    Líneas enteras pueden quedar en push (se devuelve la apuesta); líneas .5 no.
    """
    if float(line).is_integer():
        push = normal_between(mu, sd, line - 0.5, line + 0.5)
        return 1.0 - norm_cdf((line + 0.5 - mu) / sd), push
    return 1.0 - norm_cdf((line - mu) / sd), 0.0


@dataclass(frozen=True)
class CountDist:
    """Conteo (puntos, rebotes...) con binomial negativa ajustada a media/varianza; Poisson si no hay sobredispersión."""

    mean: float
    var: float

    def pmf(self, k: int) -> float:
        m = self.mean
        if m <= 0:
            return 1.0 if k == 0 else 0.0
        if self.var <= m * 1.0001:
            return math.exp(-m + k * math.log(m) - math.lgamma(k + 1))
        r = m * m / (self.var - m)
        p = r / (r + m)
        return math.exp(math.lgamma(k + r) - math.lgamma(r) - math.lgamma(k + 1) + r * math.log(p) + k * math.log1p(-p))

    def p_at_least(self, k: int) -> float:
        if k <= 0:
            return 1.0
        return max(0.0, 1.0 - sum(self.pmf(j) for j in range(k)))

    def over(self, line: float) -> tuple[float, float]:
        """(P(X > line), P(push)) para over/under de jugador."""
        if float(line).is_integer():
            k = int(line)
            return self.p_at_least(k + 1), self.pmf(k)
        return self.p_at_least(math.floor(line) + 1), 0.0


def devig(prices: list[float]) -> list[float]:
    """Probabilidades justas quitando el margen de forma proporcional (método multiplicativo)."""
    inv = [1.0 / p for p in prices]
    total = sum(inv)
    return [x / total for x in inv]


def expected_value(p_win: float, p_push: float, price: float) -> float:
    """Beneficio esperado por unidad apostada a cuota decimal `price`."""
    return p_win * price + p_push - 1.0


def kelly(p_win: float, p_push: float, price: float) -> float:
    """Fracción de Kelly completa con push (stake devuelto); 0 si no hay valor.

    Maximiza p_win·ln(1+f·b) + p_lose·ln(1−f)  ->  f = (p_win·b − p_lose) / (b·(p_win + p_lose)).
    """
    b = price - 1.0
    p_lose = 1.0 - p_win - p_push
    if b <= 0 or p_win + p_lose <= 0:
        return 0.0
    return max(0.0, (p_win * b - p_lose) / (b * (p_win + p_lose)))
