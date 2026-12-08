"""Caso de uso: la inflación general y la subyacente, con su aceleración."""

from __future__ import annotations

from core.ecb.domain.inflation import inflation_measures
from core.ecb.domain.models import Series
from core.ecb.domain.reports import InflationReport


class ComputeInflation:
    def execute(self, headline_annual: Series | None, core_annual: Series | None,
                headline_adjusted_index: Series | None, core_adjusted_index: Series | None) -> InflationReport:
        return InflationReport(
            headline=None if headline_annual is None else inflation_measures(headline_annual, headline_adjusted_index),
            core=None if core_annual is None else inflation_measures(core_annual, core_adjusted_index),
        )
