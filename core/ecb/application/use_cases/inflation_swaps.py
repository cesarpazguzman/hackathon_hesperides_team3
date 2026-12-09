"""Caso de uso: lo que descuentan los swaps de inflación a 6 meses, 1 año y 2 años frente al objetivo del BCE."""

from __future__ import annotations

from core.ecb.domain.breakeven import inflation_expectations
from core.ecb.domain.models import InflationSwapCurve
from core.ecb.domain.reports import InflationExpectation


class ComputeInflationExpectations:
    def __init__(self, inflation_target_pct: float) -> None:
        self._inflation_target_pct = inflation_target_pct

    def execute(self, curve: InflationSwapCurve | None) -> tuple[InflationExpectation, ...]:
        return () if curve is None else inflation_expectations(curve, self._inflation_target_pct)
