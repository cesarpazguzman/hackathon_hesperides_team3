"""Caso de uso: las bandas de la regla de Taylor para cada medida de inflación disponible.

Se calculan todas las combinaciones (general o subyacente; interanual o trimestral anualizada) y decide el agente
cuál pesa más: con un choque energético, la general y la subyacente cuentan historias opuestas.
"""

from __future__ import annotations

from core.ecb.domain.reports import GrowthMeasures, InflationReport, Measure, TaylorBand
from core.ecb.domain.taylor import TaylorRule


class ComputeTaylorBands:
    def __init__(self, rule: TaylorRule) -> None:
        self._rule = rule

    def execute(self, inflation: InflationReport, growth: GrowthMeasures | None,
                policy_rate: float | None) -> tuple[TaylorBand, ...]:
        if growth is None:
            return ()
        bands = []
        for measure_name, measures in (("headline", inflation.headline), ("core", inflation.core)):
            if measures is None:
                continue
            candidates: tuple[tuple[str, Measure | None], ...] = (
                ("annual", measures.annual_rate), ("annualized_3m", measures.annualized_3m))
            for horizon, value in candidates:
                if value is not None:
                    bands.append(self._rule.band(value, growth.annualized, measure_name, horizon, policy_rate))
        return tuple(bands)
