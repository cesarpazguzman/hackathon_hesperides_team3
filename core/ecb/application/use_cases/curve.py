"""Caso de uso: la curva OIS frente al tipo de depósito y al €STR (cuánto descuenta el mercado que suban o bajen)."""

from __future__ import annotations

from core.ecb.domain.curve import curve_spreads
from core.ecb.domain.models import OisCurve, Series
from core.ecb.domain.reports import CurveSpread


class ComputeCurveSpreads:
    def execute(self, curve: OisCurve | None, deposit_rate: Series | None,
                estr: Series | None) -> tuple[CurveSpread, ...]:
        if curve is None:
            return ()
        return curve_spreads(curve, deposit_rate.latest().value if deposit_rate else None,
                             estr.latest().value if estr else None)
