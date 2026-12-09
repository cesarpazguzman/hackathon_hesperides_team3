"""El orquestador: de las fuentes a la foto del día, sin que ningún agente elija datos.

    1. Refresca todas las fuentes EN PARALELO, cada una según su política (una consulta al día).
    2. Si el presupuesto de tiempo se acaba, lo que no haya llegado se sirve de la caché, marcado.
    3. Calcula las variables derivadas con los casos de uso (inflación, paro, PIB, Taylor, swaps de inflación,
       mercados).
    4. Devuelve un `Outlook` con cada dato, su estado y los avisos.

Qué series, qué enlaces y qué fechas se usan lo decide este código; quien llama no pasa ningún parámetro.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import date
from typing import Any, Mapping

from core.ecb.application.outlook import Outlook
from core.ecb.application.ports import (
    AdjustedPriceIndexSource, AnnualInflationSource, CentralBankTextSource, Clock, InflationSwapSource,
    MeetingCalendarSource, OisCurveSource, OvernightRateSource, PolicyRateSource, PredictionMarketSource, RealGdpSource,
    UnemploymentSource,
)
from core.ecb.application.refresh import SourceRefresher, SourceResult, SourceSpec
from core.ecb.application.use_cases.curve import ComputeCurveSpreads
from core.ecb.application.use_cases.growth import ComputeGrowth
from core.ecb.application.use_cases.inflation import ComputeInflation
from core.ecb.application.use_cases.inflation_swaps import ComputeInflationExpectations
from core.ecb.application.use_cases.markets import ComputeMarketOdds
from core.ecb.application.use_cases.taylor import ComputeTaylorBands
from core.ecb.application.use_cases.unemployment import ComputeUnemployment
from core.ecb.domain.freshness import FreshnessPolicy
from core.ecb.domain.models import (
    CentralBankText, InflationSwapCurve, MeetingCalendar, MeetingMarket, OisCurve, Series,
)
from core.ecb.domain.periods import period_end
from core.ecb.domain.taylor import TaylorRule

NEXT_MEETINGS = 4


class SourceKey:
    """Los nombres de cada fuente: claves de la caché, de las políticas y de la salida."""

    HEADLINE_ANNUAL = "hicp_headline_annual"
    CORE_ANNUAL = "hicp_core_annual"
    HEADLINE_INDEX = "hicp_headline_adjusted_index"
    CORE_INDEX = "hicp_core_adjusted_index"
    UNEMPLOYMENT = "unemployment_rate"
    REAL_GDP = "real_gdp"
    DEPOSIT_RATE = "deposit_facility_rate"
    ESTR = "estr"
    OIS_CURVE = "estr_ois_curve"
    INFLATION_SWAPS = "hicp_inflation_swaps"
    CALENDAR = "meeting_calendar"
    STATEMENT = "monetary_policy_statement"
    ACCOUNT = "monetary_policy_account"
    MARKETS = "prediction_markets"   # política común; cada mercado tiene su clave: prediction_markets_<venue>

    @staticmethod
    def market(venue: str) -> str:
        return f"{SourceKey.MARKETS}_{venue}"


@dataclass(frozen=True)
class EcbSources:
    """Los puertos que necesita el orquestador. Se inyectan en `composition.py` (o fakes en los tests)."""

    annual_inflation: AnnualInflationSource
    adjusted_prices: AdjustedPriceIndexSource
    unemployment: UnemploymentSource
    real_gdp: RealGdpSource
    policy_rate: PolicyRateSource
    overnight_rate: OvernightRateSource
    ois_curve: OisCurveSource
    inflation_swaps: InflationSwapSource
    calendar: MeetingCalendarSource
    texts: CentralBankTextSource
    markets: tuple[PredictionMarketSource, ...]


def _series_as_of(series: Series) -> date:
    return period_end(series.latest().period)


def _never_outdated(_: Any) -> None:
    return None


class OutlookOrchestrator:
    def __init__(self, sources: EcbSources, refresher: SourceRefresher, clock: Clock,
                 policies: Mapping[str, FreshnessPolicy], taylor_rule: TaylorRule, budget_seconds: float,
                 notes: tuple[str, ...] = ()) -> None:
        self._sources = sources
        self._refresher = refresher
        self._clock = clock
        self._policies = policies
        self._taylor_rule = taylor_rule
        self._budget_seconds = budget_seconds
        self._notes = notes
        self._inflation = ComputeInflation()
        self._unemployment = ComputeUnemployment()
        self._growth = ComputeGrowth(taylor_rule.trend_growth)
        self._taylor = ComputeTaylorBands(taylor_rule)
        self._inflation_expectations = ComputeInflationExpectations(taylor_rule.inflation_target)
        self._markets = ComputeMarketOdds()
        self._spreads = ComputeCurveSpreads()

    def build(self) -> Outlook:
        started = time.perf_counter()
        results = self._refresh_all(self._specs())
        today = self._clock.now().date()

        def value(key: str) -> Any:
            result = results.get(key)
            return None if result is None else result.value

        dfr: Series | None = value(SourceKey.DEPOSIT_RATE)
        calendar: MeetingCalendar | None = value(SourceKey.CALENDAR)
        inflation = self._inflation.execute(value(SourceKey.HEADLINE_ANNUAL), value(SourceKey.CORE_ANNUAL),
                                            value(SourceKey.HEADLINE_INDEX), value(SourceKey.CORE_INDEX))
        growth = self._growth.execute(value(SourceKey.REAL_GDP))
        markets: tuple[MeetingMarket, ...] = tuple(
            m for source in self._sources.markets for m in (value(SourceKey.market(source.venue)) or ()))
        next_meetings = calendar.upcoming(today)[:NEXT_MEETINGS] if calendar else ()

        computed_warnings = []
        if calendar is not None and not next_meetings:
            computed_warnings.append("El calendario del BCE no tiene reuniones futuras: hay que revisarlo.")
        if value(SourceKey.REAL_GDP) is not None and growth is None:
            computed_warnings.append("No hay dos trimestres seguidos de PIB: sin crecimiento ni regla de Taylor.")

        return Outlook(
            generated_at=self._clock.now(),
            refresh_seconds=time.perf_counter() - started,
            deposit_facility_rate=dfr,
            estr=value(SourceKey.ESTR),
            ois_curve=value(SourceKey.OIS_CURVE),
            ois_spreads=self._spreads.execute(value(SourceKey.OIS_CURVE), dfr, value(SourceKey.ESTR)),
            inflation_swaps=value(SourceKey.INFLATION_SWAPS),
            inflation_expectations=self._inflation_expectations.execute(value(SourceKey.INFLATION_SWAPS)),
            next_meetings=next_meetings,
            inflation=inflation,
            unemployment=self._unemployment.execute(value(SourceKey.UNEMPLOYMENT)),
            growth=growth,
            taylor_rule=self._taylor_rule,
            taylor_bands=self._taylor.execute(inflation, growth, dfr.latest().value if dfr else None),
            market_odds=self._markets.execute(markets, today),
            statement=value(SourceKey.STATEMENT),
            account=value(SourceKey.ACCOUNT),
            sources=tuple(results[spec_key] for spec_key in sorted(results)),
            notes=self._notes,
            computed_warnings=tuple(computed_warnings),
        )

    def _refresh_all(self, specs: list[SourceSpec[Any]]) -> dict[str, SourceResult[Any]]:
        """Todas las fuentes a la vez; las que no terminan dentro del presupuesto se sirven de la caché."""
        pool = ThreadPoolExecutor(max_workers=max(1, len(specs)), thread_name_prefix="ecb-source")
        futures = {pool.submit(self._refresher.refresh, spec): spec for spec in specs}
        done, pending = wait(futures, timeout=self._budget_seconds)
        pool.shutdown(wait=False, cancel_futures=True)   # no esperar a las lentas: siguen en segundo plano
        results = {futures[f].key: f.result() for f in done}
        for future in pending:
            spec = futures[future]
            reason = f"«{spec.label}» no respondió en {self._budget_seconds:g} s"
            results[spec.key] = self._refresher.from_cache(spec, reason)
        return results

    def _specs(self) -> list[SourceSpec[Any]]:
        s, k, p = self._sources, SourceKey, self._policies
        specs: list[SourceSpec[Any]] = [
            SourceSpec(k.HEADLINE_ANNUAL, "Inflación general interanual (zona del euro)",
                       s.annual_inflation.headline_annual_rate, Series, _series_as_of, p[k.HEADLINE_ANNUAL]),
            SourceSpec(k.CORE_ANNUAL, "Inflación subyacente interanual (zona del euro)",
                       s.annual_inflation.core_annual_rate, Series, _series_as_of, p[k.CORE_ANNUAL]),
            SourceSpec(k.HEADLINE_INDEX, "Índice de precios general desestacionalizado",
                       s.adjusted_prices.headline_adjusted_index, Series, _series_as_of, p[k.HEADLINE_INDEX]),
            SourceSpec(k.CORE_INDEX, "Índice de precios subyacente desestacionalizado",
                       s.adjusted_prices.core_adjusted_index, Series, _series_as_of, p[k.CORE_INDEX]),
            SourceSpec(k.UNEMPLOYMENT, "Tasa de paro (zona del euro)",
                       s.unemployment.unemployment_rate, Series, _series_as_of, p[k.UNEMPLOYMENT]),
            SourceSpec(k.REAL_GDP, "PIB real (zona del euro)",
                       s.real_gdp.real_gdp_levels, Series, _series_as_of, p[k.REAL_GDP]),
            SourceSpec(k.DEPOSIT_RATE, "Tipo de la facilidad de depósito del BCE",
                       s.policy_rate.deposit_facility_rate, Series, _series_as_of, p[k.DEPOSIT_RATE]),
            SourceSpec(k.ESTR, "€STR", s.overnight_rate.estr, Series, _series_as_of, p[k.ESTR]),
            SourceSpec(k.OIS_CURVE, "Curva OIS sobre el €STR (Eurex)",
                       s.ois_curve.estr_ois_curve, OisCurve, lambda c: c.value_date, p[k.OIS_CURVE]),
            SourceSpec(k.INFLATION_SWAPS, "Swaps de inflación sobre el HICP de la zona del euro (Eurex)",
                       s.inflation_swaps.hicp_inflation_swap_curve, InflationSwapCurve, lambda c: c.value_date,
                       p[k.INFLATION_SWAPS]),
            SourceSpec(k.CALENDAR, "Calendario de reuniones del BCE",
                       s.calendar.meeting_calendar, MeetingCalendar, _never_outdated, p[k.CALENDAR]),
            SourceSpec(k.STATEMENT, "Comunicado de la última decisión del BCE",
                       s.texts.latest_statement, CentralBankText, lambda t: t.published, p[k.STATEMENT]),
            SourceSpec(k.ACCOUNT, "Actas de la última reunión del BCE",
                       s.texts.latest_account, CentralBankText, lambda t: t.published, p[k.ACCOUNT]),
        ]
        specs += [SourceSpec(k.market(m.venue), f"Mercado de predicción {m.venue}", m.ecb_meetings,
                             tuple[MeetingMarket, ...], _never_outdated, p[k.MARKETS]) for m in s.markets]
        return specs
