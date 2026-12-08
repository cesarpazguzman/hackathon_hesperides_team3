"""Paro: último mes, media del último trimestre completo, media de 12 meses y sus variaciones. Python puro.

El «último trimestre completo» es el último con sus tres meses publicados: con dato hasta octubre, es el tercero
(julio-septiembre). La media de 12 meses acaba con ese trimestre, para que las dos miren al mismo momento.
"""

from __future__ import annotations

from core.ecb.domain.models import Series
from core.ecb.domain.periods import last_complete_quarter, months_of_quarter, shift_month, shift_quarter
from core.ecb.domain.reports import PERCENT, PERCENTAGE_POINTS, Measure, UnemploymentMeasures


def average(series: Series, periods: tuple[str, ...]) -> float | None:
    """Media de la serie en esos periodos. None si falta alguno: no se promedia con huecos."""
    values = [series.get(p) for p in periods]
    if any(v is None for v in values):
        return None
    return sum(v.value for v in values) / len(values)  # type: ignore[union-attr]


def quarter_average(series: Series, quarter: str) -> float | None:
    return average(series, months_of_quarter(quarter))


def twelve_month_average(series: Series, last_month: str) -> float | None:
    return average(series, tuple(shift_month(last_month, -k) for k in range(11, -1, -1)))


def _measure(value: float | None, unit: str, period: str) -> Measure | None:
    return None if value is None else Measure(value, unit, period)


def _difference(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else a - b


def unemployment_measures(rate: Series) -> UnemploymentMeasures:
    latest = rate.latest()
    quarter = last_complete_quarter(latest.period)
    quarter_end = months_of_quarter(quarter)[-1]
    this_quarter = quarter_average(rate, quarter)
    annual = twelve_month_average(rate, quarter_end)
    return UnemploymentMeasures(
        latest_month=Measure(latest.value, PERCENT, latest.period, latest.provisional),
        quarter_average=_measure(this_quarter, PERCENT, quarter),
        quarter_change=_measure(
            _difference(this_quarter, quarter_average(rate, shift_quarter(quarter, -1))), PERCENTAGE_POINTS, quarter),
        quarter_change_year=_measure(
            _difference(this_quarter, quarter_average(rate, shift_quarter(quarter, -4))), PERCENTAGE_POINTS, quarter),
        annual_average=_measure(annual, PERCENT, quarter),
        annual_change=_measure(
            _difference(annual, twelve_month_average(rate, shift_month(quarter_end, -12))), PERCENTAGE_POINTS, quarter),
    )
