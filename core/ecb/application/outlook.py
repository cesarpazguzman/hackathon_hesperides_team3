"""La foto del día que produce el orquestador: datos, cálculos y el estado de cada fuente."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from core.ecb.application.refresh import SourceResult
from core.ecb.domain.models import CentralBankText, InflationSwapCurve, OisCurve, Series
from core.ecb.domain.reports import (
    CurveSpread, GrowthMeasures, InflationExpectation, InflationReport, MeetingOdds, TaylorBand, UnemploymentMeasures,
)
from core.ecb.domain.taylor import TaylorRule


@dataclass(frozen=True)
class Outlook:
    generated_at: datetime
    refresh_seconds: float
    deposit_facility_rate: Series | None
    estr: Series | None
    ois_curve: OisCurve | None
    ois_spreads: tuple[CurveSpread, ...]   # cada plazo menos el depósito y menos el €STR
    inflation_swaps: InflationSwapCurve | None
    inflation_expectations: tuple[InflationExpectation, ...]   # implícita, distancia y pérdida por plazo
    next_meetings: tuple[date, ...]
    inflation: InflationReport
    unemployment: UnemploymentMeasures | None
    growth: GrowthMeasures | None
    taylor_rule: TaylorRule
    taylor_bands: tuple[TaylorBand, ...]
    market_odds: tuple[MeetingOdds, ...]
    statement: CentralBankText | None
    account: CentralBankText | None
    sources: tuple[SourceResult, ...]
    notes: tuple[str, ...]           # avisos fijos para quien lea el resultado (p. ej. la composición de la zona)
    computed_warnings: tuple[str, ...] = ()

    def source(self, key: str) -> SourceResult | None:
        return next((s for s in self.sources if s.key == key), None)

    def warnings(self) -> tuple[str, ...]:
        return tuple(w for s in self.sources for w in s.warnings) + self.computed_warnings
