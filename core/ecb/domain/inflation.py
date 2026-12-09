"""Inflación: tasa interanual, trimestral anualizada y su aceleración. Python puro.

- Variación de la interanual: diferencia en pp con la de hace 3 y 12 meses.
- Trimestral anualizada: (I_t / I_t-3)^4 - 1 sobre un índice DESESTACIONALIZADO (con el índice sin ajustar, la
  estacionalidad la deforma). Su variación: frente a la de hace 3 meses.
"""

from __future__ import annotations

from core.ecb.domain.models import Series
from core.ecb.domain.periods import shift_month
from core.ecb.domain.reports import PERCENT, PERCENTAGE_POINTS, InflationMeasures, Measure


def annualized_change(index: Series, period: str, months: int = 3) -> float | None:
    """Variación anualizada del índice entre `period - months` y `period`, en %. None si falta un extremo."""
    end, start = index.get(period), index.get(shift_month(period, -months))
    if end is None or start is None or start.value <= 0:
        return None
    return ((end.value / start.value) ** (12 / months) - 1) * 100


def _change(series: Series, period: str, months: int) -> Measure | None:
    now, before = series.get(period), series.get(shift_month(period, -months))
    if now is None or before is None:
        return None
    return Measure(now.value - before.value, PERCENTAGE_POINTS, period, now.provisional)


def inflation_measures(annual_rates: Series, adjusted_index: Series | None) -> InflationMeasures:
    """Todas las medidas de una inflación (general o subyacente) con el último dato disponible de cada serie."""
    latest = annual_rates.latest()
    annualized = annualized_3m_change = None
    if adjusted_index is not None:
        last = adjusted_index.latest()
        current = annualized_change(adjusted_index, last.period)
        previous = annualized_change(adjusted_index, shift_month(last.period, -3))
        if current is not None:
            annualized = Measure(current, PERCENT, last.period, last.provisional)
            if previous is not None:
                annualized_3m_change = Measure(current - previous, PERCENTAGE_POINTS, last.period, last.provisional)
    return InflationMeasures(
        annual_rate=Measure(latest.value, PERCENT, latest.period, latest.provisional),
        annual_rate_change_3m=_change(annual_rates, latest.period, 3),
        annual_rate_change_12m=_change(annual_rates, latest.period, 12),
        annualized_3m=annualized,
        annualized_3m_change=annualized_3m_change,
    )
