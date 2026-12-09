"""Caso de uso: el crecimiento del PIB real del último trimestre, anualizado, frente al de largo plazo."""

from __future__ import annotations

from core.ecb.domain.growth import growth_measures
from core.ecb.domain.models import Series
from core.ecb.domain.reports import GrowthMeasures


class ComputeGrowth:
    def __init__(self, trend_growth_pct: float) -> None:
        self._trend_growth_pct = trend_growth_pct

    def execute(self, real_gdp_levels: Series | None) -> GrowthMeasures | None:
        return None if real_gdp_levels is None else growth_measures(real_gdp_levels, self._trend_growth_pct)
