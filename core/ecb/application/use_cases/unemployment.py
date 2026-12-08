"""Caso de uso: el paro del último mes, trimestre y año, con sus variaciones."""

from __future__ import annotations

from core.ecb.domain.labour import unemployment_measures
from core.ecb.domain.models import Series
from core.ecb.domain.reports import UnemploymentMeasures


class ComputeUnemployment:
    def execute(self, unemployment_rate: Series | None) -> UnemploymentMeasures | None:
        return None if unemployment_rate is None else unemployment_measures(unemployment_rate)
