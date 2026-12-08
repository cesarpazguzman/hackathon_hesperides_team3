"""Curva OIS sobre el €STR: tipos cero y forwards implícitos, capitalización continua y base ACT/360. Python puro.

Eurex publica el tipo cero (Z) y el factor de descuento (S) para cada día. Comprobado el 2026-12-08 sobre los 22.335
puntos del archivo: Z = -ln(DF) / (t / 360) con diferencia 0. Si un plazo no trae Z, se calcula así.

Forward entre t1 y t2: F = ln(DF(t1) / DF(t2)) / ((t2 - t1) / 360). Es el tipo a un día medio que descuenta el
mercado para ese tramo: encadenados cada 3 meses hasta 3 años dan la senda esperada (con primas a plazo).
"""

from __future__ import annotations

import math
from datetime import date

from core.ecb.domain.models import CurvePoint, ForwardPoint, OisCurve
from core.ecb.domain.periods import add_months
from core.ecb.domain.reports import CurveSpread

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


def discount_factor(days: int, discount_factors: dict[int, float], zero_rates: dict[int, float]) -> float | None:
    """DF a `days` días: el de Eurex; si no lo trae, a partir de su Z; si tampoco, None (no se interpola)."""
    if days == 0:
        return 1.0
    if days in discount_factors:
        return discount_factors[days]
    if days in zero_rates:
        return math.exp(-zero_rates[days] * days / DAY_COUNT_BASIS)
    return None


def forward_rate(df_start: float, df_end: float, days: int) -> float:
    """Forward en % (continuo, ACT/360) entre dos factores de descuento separados `days` días."""
    if df_start <= 0 or df_end <= 0 or days <= 0:
        raise ValueError("Los factores de descuento y los días tienen que ser positivos")
    return math.log(df_start / df_end) / (days / DAY_COUNT_BASIS) * 100


def forward_points(value_date: date, step_months: int, horizon_months: int, discount_factors: dict[int, float],
                   zero_rates: dict[int, float]) -> tuple[ForwardPoint, ...]:
    """Forwards encadenados (0-3M, 3M-6M, ...) hasta `horizon_months`. Un tramo sin DF en sus dos extremos se omite."""
    forwards = []
    for start_months in range(0, horizon_months, step_months):
        end_months = start_months + step_months
        start, end = add_months(value_date, start_months), add_months(value_date, end_months)
        start_days, end_days = (start - value_date).days, (end - value_date).days
        df_start = discount_factor(start_days, discount_factors, zero_rates)
        df_end = discount_factor(end_days, discount_factors, zero_rates)
        if df_start is None or df_end is None:
            continue
        forwards.append(ForwardPoint(f"{start_months}M-{end_months}M", start, end, start_days, end_days,
                                     forward_rate(df_start, df_end, end_days - start_days)))
    return tuple(forwards)


def curve_spreads(curve: OisCurve, deposit_rate_pct: float | None, estr_pct: float | None) -> tuple[CurveSpread, ...]:
    """Cada tramo forward menos el tipo de depósito y menos el €STR, en pp.

    Aproximación consciente: el forward es continuo y el depósito y el €STR son simples (ACT/360). A estos niveles y
    plazos la diferencia de convención es de décimas de punto básico, muy por debajo de un movimiento de 25 pb.
    """
    def minus(reference: float | None, rate: float) -> float | None:
        return None if reference is None else rate - reference
    return tuple(CurveSpread(f.period, minus(deposit_rate_pct, f.forward_rate_pct), minus(estr_pct, f.forward_rate_pct))
                 for f in curve.forwards)
