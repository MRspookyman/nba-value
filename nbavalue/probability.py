"""Eliminación del margen (vig), valor esperado y Kelly."""

from __future__ import annotations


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
