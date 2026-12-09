"""Crecimiento del PIB real del último trimestre, anualizado, a partir de los niveles. Python puro.

Se calcula con los niveles encadenados y no con la tasa publicada porque Eurostat la da con un decimal: 0,4 % pasa
a 1,61 % anualizado, pero el dato real puede estar entre 1,4 % y 1,8 %. Anualización compuesta: (1 + q)^4 - 1.
"""

from __future__ import annotations

from core.ecb.domain.models import Series
from core.ecb.domain.periods import shift_quarter
from core.ecb.domain.reports import PERCENT, PERCENTAGE_POINTS, GrowthMeasures, Measure


def growth_measures(real_gdp_levels: Series, trend_growth_pct: float) -> GrowthMeasures | None:
    """None si no hay dos trimestres seguidos con dato."""
    latest = real_gdp_levels.latest()
    previous = real_gdp_levels.get(shift_quarter(latest.period, -1))
    if previous is None or previous.value <= 0:
        return None
    ratio = latest.value / previous.value
    annualized = (ratio ** 4 - 1) * 100
    return GrowthMeasures(
        quarter_on_quarter=Measure((ratio - 1) * 100, PERCENT, latest.period, latest.provisional),
        annualized=Measure(annualized, PERCENT, latest.period, latest.provisional),
        gap_to_trend=Measure(annualized - trend_growth_pct, PERCENTAGE_POINTS, latest.period, latest.provisional),
    )
