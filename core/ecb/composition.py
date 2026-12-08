"""Raíz de composición: el ÚNICO sitio que conoce las clases concretas y las une.

Para cambiar una fuente (p. ej. otra curva OIS), se cambia aquí el adaptador; ni los casos de uso ni el orquestador
se enteran. Los tests montan el orquestador con fakes y no pasan por aquí.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from core.ecb import config
from core.ecb.application.orchestrator import EcbSources, OutlookOrchestrator
from core.ecb.application.daily_prediction import DailyPrediction
from core.ecb.application.ports import Clock
from core.ecb.application.refresh import SourceRefresher
from core.ecb.application.use_cases.predict import PredictNextDecision
from core.ecb.domain.taylor import TaylorRule
from core.ecb.domain.texts import SectionFocus
from core.ecb.infrastructure.clock import SystemClock
from core.ecb.infrastructure.ecb_data import EcbAdjustedPrices, EcbDataClient, EcbMonetaryRates
from core.ecb.infrastructure.ecb_website import EcbWebsite
from core.ecb.infrastructure.eurex import EurexInflationSwaps, EurexOisCurve
from core.ecb.infrastructure.eurostat import EurostatClient, EurostatInflation, EurostatRealGdp, EurostatUnemployment
from core.ecb.infrastructure.file_cache import JsonFileCache
from core.ecb.infrastructure.http import HttpGateway, JsonPoster, UrllibHttpGateway
from core.ecb.infrastructure.kimi import KimiChat
from core.ecb.infrastructure.kalshi import KalshiEcbMarkets
from core.ecb.infrastructure.polymarket import PolymarketEcbMarkets

ROOT = Path(__file__).resolve().parent.parent.parent
SEED_DIRECTORY = ROOT / "data" / "ecb" / "seed"


def default_cache_directory() -> Path:
    return Path(os.environ.get("ECB_CACHE_DIR") or Path(tempfile.gettempdir()) / "ecb-cache")


def build_sources(http: HttpGateway, clock: Clock) -> EcbSources:
    eurostat = EurostatClient(http, config.EUROSTAT_API)
    ecb_data = EcbDataClient(http, config.ECB_DATA_API)
    rates = EcbMonetaryRates(ecb_data, config.DEPOSIT_FACILITY_RATE, config.ESTR)
    website = EcbWebsite(http, clock, config.ECB_WEBSITE, config.ECB_CALENDAR_PATH,
                         config.ECB_STATEMENTS_LISTING, config.ECB_ACCOUNTS_LISTING)
    return EcbSources(
        annual_inflation=EurostatInflation(eurostat, config.HICP_HEADLINE_ANNUAL, config.HICP_CORE_ANNUAL),
        adjusted_prices=EcbAdjustedPrices(ecb_data, config.HICP_HEADLINE_ADJUSTED, config.HICP_CORE_ADJUSTED),
        unemployment=EurostatUnemployment(eurostat, config.UNEMPLOYMENT),
        real_gdp=EurostatRealGdp(eurostat, config.REAL_GDP),
        policy_rate=rates,
        overnight_rate=rates,
        ois_curve=EurexOisCurve(http, config.EUREX_SETTLEMENT_PAGE, config.ESTR_CURVE_ID,
                                config.CURVE_TENORS_MONTHS, config.FORWARD_STEP_MONTHS,
                                config.FORWARD_HORIZON_MONTHS),
        inflation_swaps=EurexInflationSwaps(http, config.EUREX_SETTLEMENT_PAGE, config.HICP_SWAP_CURVE_ID,
                                            config.INFLATION_SWAP_TENORS_MONTHS, config.INFLATION_SWAP_LAG_MONTHS),
        calendar=website,
        texts=website,
        markets=(
            KalshiEcbMarkets(http, config.KALSHI_API, config.KALSHI_SERIES, config.KALSHI_PAGE),
            PolymarketEcbMarkets(http, config.POLYMARKET_API, config.POLYMARKET_QUERY,
                                 config.POLYMARKET_TITLE_PREFIX, config.POLYMARKET_EVENT_URL),
        ),
    )


def build_orchestrator(cache_directory: Path | None = None, budget_seconds: float | None = None,
                       http: HttpGateway | None = None, clock: Clock | None = None) -> OutlookOrchestrator:
    clock = clock or SystemClock()
    http = http or UrllibHttpGateway(config.HTTP_TIMEOUT_SECONDS, config.HTTP_RETRIES, config.HTTP_BACKOFF_SECONDS,
                                     config.HTTP_USER_AGENT)
    cache = JsonFileCache(cache_directory or default_cache_directory(), SEED_DIRECTORY)
    return OutlookOrchestrator(
        sources=build_sources(http, clock),
        refresher=SourceRefresher(cache, clock),
        clock=clock,
        policies=config.POLICIES,
        taylor_rule=TaylorRule(config.R_STAR_LOW, config.R_STAR_CENTRAL, config.R_STAR_HIGH,
                               config.INFLATION_TARGET, config.TREND_GROWTH),
        budget_seconds=config.REFRESH_BUDGET_SECONDS if budget_seconds is None else budget_seconds,
        notes=(config.COMPOSITION_NOTE, config.TAYLOR_NOTE, config.INFLATION_SWAPS_NOTE, config.MARKETS_NOTE),
    )


def build_daily_prediction(cache_directory: Path | None = None, http: JsonPoster | None = None,
                           clock: Clock | None = None) -> DailyPrediction:
    """La predicción del día. Sin KIMI_API_KEY se puede leer la guardada, pero no hacer una nueva."""
    api_key = os.environ.get("KIMI_API_KEY", "").strip()
    predictor = None
    if api_key:
        http = http or UrllibHttpGateway(config.KIMI_TIMEOUT_SECONDS, config.KIMI_RETRIES,
                                         config.HTTP_BACKOFF_SECONDS, config.HTTP_USER_AGENT)
        model = os.environ.get("KIMI_MODEL", "").strip() or config.KIMI_MODEL
        focus = SectionFocus(config.ACCOUNT_SECTIONS, config.ACCOUNT_HEADINGS, config.MAX_DOCUMENT_CHARS)
        predictor = PredictNextDecision(
            KimiChat(http, config.KIMI_API_BASE, api_key, model, config.KIMI_MAX_TOKENS,
                     config.KIMI_DEADLINE_SECONDS), focus)
    cache = JsonFileCache(cache_directory or default_cache_directory(), SEED_DIRECTORY)
    return DailyPrediction(predictor, cache, clock or SystemClock(), config.PREDICTION_MAX_AGE_DAYS)
