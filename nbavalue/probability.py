"""Eliminación del margen (vig), valor esperado y Kelly."""

from __future__ import annotations


def devig(prices: list[float]) -> list[float]:
    """Probabilidades justas quitando el margen de forma proporcional (método multiplicativo)."""
    inv = [1.0 / p for p in prices]
    total = sum(inv)
    return [x / total for x in inv]


def devig_mid(prices: list[float]) -> list[float]:
    """Probabilidades justas de una bolsa de dos resultados (Betfair): el punto medio entre comprar y vender cada lado.
    Vender el lado 1 es comprar el lado 2, así que su precio medio es (1/b1 + 1 − 1/b2) / 2: el margen se quita a
    partes iguales (método aditivo). El proporcional lo quita según la probabilidad y deja al no favorito por encima
    de ese punto medio: con Betfair a 4,60 y 1,26, 21,5 % en lugar de 21,2 %, 1,4 puntos de EV a cuota 4,3. Con más de
    dos resultados, o si un lado quedara en 0 o menos, el proporcional."""
    inv = [1.0 / p for p in prices]
    if len(inv) != 2:
        return devig(prices)
    cut = (sum(inv) - 1.0) / 2
    out = [x - cut for x in inv]
    return out if min(out) > 0 else devig(prices)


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
