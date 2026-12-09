"""Inflación implícita en los swaps de inflación cupón cero y su pérdida cuadrática frente al objetivo. Python puro.

    π(τ) = ln(I_T / I_0) / τ        (capitalización continua, en % anual)
    L(τ) = (π(τ) - π*)²            (pp², con π* = 2 %)

- I_0: índice base del swap; I_T: índice proyectado para el plazo. Los dos son índices MENSUALES con el mismo retraso,
  así que τ es exacto en meses: τ = meses / 12 (no hace falta una base de días).
- La pérdida es simétrica, como el objetivo del BCE: pasarse y quedarse corto pesan igual. Por eso se da también la
  distancia con signo.
"""

from __future__ import annotations

import math
from datetime import date

from core.ecb.domain.models import InflationSwapCurve
from core.ecb.domain.periods import shift_month
from core.ecb.domain.reports import (
    PERCENT, PERCENTAGE_POINTS, SQUARED_PERCENTAGE_POINTS, InflationExpectation, Measure,
)

MONTHS_PER_YEAR = 12


def implied_inflation(base_level: float, index_level: float, years: float) -> float:
    """Inflación anual implícita en %, capitalización continua."""
    if base_level <= 0 or index_level <= 0 or years <= 0:
        raise ValueError("Los índices y el plazo tienen que ser positivos")
    return math.log(index_level / base_level) / years * 100


def quadratic_loss(inflation_pct: float, target_pct: float) -> float:
    """(π - π*)², en pp²."""
    return (inflation_pct - target_pct) ** 2


def _month(day: date) -> str:
    return f"{day.year:04d}-{day.month:02d}"


def inflation_expectations(curve: InflationSwapCurve, target_pct: float) -> tuple[InflationExpectation, ...]:
    """Inflación implícita, distancia al objetivo y pérdida para cada plazo de la curva."""
    start = _month(curve.base_month)
    expectations = []
    for point in curve.points:
        years = point.months / MONTHS_PER_YEAR
        period = f"{start}/{shift_month(start, point.months)}"
        implied = implied_inflation(curve.base_level, point.index_level, years)
        expectations.append(InflationExpectation(
            tenor=point.tenor, years=years,
            implied=Measure(implied, PERCENT, period),
            gap_to_target=Measure(implied - target_pct, PERCENTAGE_POINTS, period),
            loss=Measure(quadratic_loss(implied, target_pct), SQUARED_PERCENTAGE_POINTS, period),
        ))
    return tuple(expectations)
