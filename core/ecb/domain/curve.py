"""Curva OIS sobre el €STR: tipos cero en capitalización continua y base ACT/360. Python puro.

Eurex publica el tipo cero (Z) y el factor de descuento (S) para cada día. Comprobado el 2026-12-08 sobre los 22.335
puntos del archivo: Z = -ln(DF) / (t / 360) con diferencia 0. Si un plazo no trae Z, se calcula así.
"""

from __future__ import annotations

import math
from datetime import date

from core.ecb.domain.models import CurvePoint
from core.ecb.domain.periods import add_months

DAY_COUNT_BASIS = 360


def zero_rate_from_discount_factor(discount_factor: float, days: int) -> float:
    """Tipo cero en % (continuo, ACT/360) a partir del factor de descuento a `days` días."""
    if discount_factor <= 0 or days <= 0:
        raise ValueError("El factor de descuento y los días tienen que ser positivos")
    return -math.log(discount_factor) / (days / DAY_COUNT_BASIS) * 100


def tenor_points(value_date: date, tenors_months: dict[str, int],
                 zero_rates: dict[int, float], discount_factors: dict[int, float]) -> tuple[CurvePoint, ...]:
    """Los plazos pedidos (p. ej. {"3M": 3, "1Y": 12}) a partir de los valores por días desde la valoración.

    `zero_rates` y `discount_factors` van indexados por días; los tipos cero, en tanto por uno (como Eurex). Un plazo
    sin Z ni DF para ese día exacto se omite: no se interpola en silencio.
    """
    points = []
    for tenor, months in tenors_months.items():
        maturity = add_months(value_date, months)
        days = (maturity - value_date).days
        if days in zero_rates:
            rate = zero_rates[days] * 100
        elif days in discount_factors:
            rate = zero_rate_from_discount_factor(discount_factors[days], days)
        else:
            continue
        points.append(CurvePoint(tenor=tenor, maturity=maturity, days=days, zero_rate_pct=rate))
    return tuple(points)
