"""Regla de Taylor, variante con brecha de CRECIMIENTO (decisión del equipo, ver docs/bce.md). Python puro.

    i = r* + π + a·(π - π*) + b·(g - g*)

- r*: tipo natural real. Se usa una banda (bajo, central, alto) porque las estimaciones difieren mucho.
- π: inflación (general o subyacente; interanual o trimestral anualizada: se enseñan todas y decide el agente).
- π* = 2 % (objetivo del BCE). g = crecimiento del PIB real anualizado. g* = crecimiento de largo plazo.
- No es la regla original (que usa la brecha de producción en NIVEL): hay que llamarla por su nombre.
"""

from __future__ import annotations

from dataclasses import dataclass

from core.ecb.domain.reports import Measure, TaylorBand


@dataclass(frozen=True)
class TaylorRule:
    r_star_low: float
    r_star_central: float
    r_star_high: float
    inflation_target: float = 2.0
    trend_growth: float = 1.5
    inflation_weight: float = 0.5
    growth_weight: float = 0.5

    def __post_init__(self) -> None:
        if not self.r_star_low <= self.r_star_central <= self.r_star_high:
            raise ValueError("La banda de r* tiene que ir de menor a mayor")

    def rate(self, r_star: float, inflation: float, growth: float) -> float:
        return (r_star + inflation + self.inflation_weight * (inflation - self.inflation_target)
                + self.growth_weight * (growth - self.trend_growth))

    def band(self, inflation: Measure, growth: Measure, inflation_measure: str, inflation_horizon: str,
             policy_rate: float | None) -> TaylorBand:
        low, central, high = (self.rate(r, inflation.value, growth.value)
                              for r in (self.r_star_low, self.r_star_central, self.r_star_high))
        return TaylorBand(
            inflation_measure=inflation_measure, inflation_horizon=inflation_horizon,
            inflation=inflation, growth=growth, low=low, central=central, high=high,
            distance_to_policy_rate=None if policy_rate is None else central - policy_rate,
        )
