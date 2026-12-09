"""Tests de los adaptadores con respuestas reales grabadas el 2026-12-08 (tests/ecb/fixtures), sin red.

Los valores esperados se han leído a mano en las respuestas grabadas o en las fuentes oficiales de ese día.
"""

from datetime import date, datetime, timezone

import pytest
from conftest import FixedClock, FixtureHttp

from core.ecb import config
from core.ecb.domain.models import Outcome, TextKind
from core.ecb.domain.odds import meeting_odds
from core.ecb.infrastructure.ecb_data import EcbAdjustedPrices, EcbDataClient, EcbMonetaryRates
from core.ecb.infrastructure.ecb_website import EcbWebsite
from core.ecb.infrastructure.eurex import EurexInflationSwaps, EurexOisCurve
from core.ecb.infrastructure.eurostat import EurostatClient, EurostatInflation, EurostatRealGdp, EurostatUnemployment
from core.ecb.infrastructure.kalshi import KalshiEcbMarkets
from core.ecb.infrastructure.polymarket import PolymarketEcbMarkets

ROUTES = {
    "coicop18=TOTAL": "eurostat_hicp_headline.json",
    "coicop18=TOT_X_NRG_FOOD": "eurostat_hicp_core.json",
    "une_rt_m": "eurostat_unemployment.json",
    "namq_10_gdp": "eurostat_gdp.json",
    "DFR.LEV": "ecb_dfr.csv",
    "EST/": "ecb_estr.csv",
    "HICP/M.U2.Y.000000": "ecb_hicp_sa_headline.csv",
    "HICP/M.U2.Y.XEF000": "ecb_hicp_sa_core.csv",
    "settlement-prices_": "eurex_curves.csv",
    "eurex-otc-clear/settlement-prices": "eurex_page.html",
    "kalshi": "kalshi_markets.json",
    "polymarket": "polymarket_search.json",
    "calendars/mgcgc": "ecb_calendar.html",
    "govcdec/mopo/2026": "ecb_statements_2026.html",
    "accounts/2026/html/index_include": "ecb_accounts_2026.html",
    "ecb.mp261029": "ecb_statement.html",
    "ecb.mg261126": "ecb_account.html",
}


def _get_with_params(http):
    """Eurostat y el BCE pasan los filtros como parámetros: los añadimos a la URL para poder enrutar."""
    original = http.get

    def get(url, params=()):
        return original(url + "?" + "&".join(f"{k}={v}" for k, v in params), params)
    http.get = get
    return http


@pytest.fixture
def http():
    return _get_with_params(FixtureHttp(ROUTES))


# ---------- Eurostat ----------

def test_eurostat_inflation_reads_the_flash_estimate(http):
    source = EurostatInflation(EurostatClient(http, config.EUROSTAT_API), config.HICP_HEADLINE_ANNUAL,
                               config.HICP_CORE_ANNUAL)
    headline, core = source.headline_annual_rate(), source.core_annual_rate()
    assert (headline.latest().period, headline.latest().value, headline.latest().provisional) == ("2026-11", 3.7, True)
    assert headline.get("2025-11").value == 2.1 and not headline.get("2025-11").provisional
    assert core.latest().value == 2.4
    assert "prc_hicp_minr" in headline.provenance.source and "coicop18=TOTAL" in headline.provenance.url


def test_eurostat_unemployment_and_gdp(http):
    client = EurostatClient(http, config.EUROSTAT_API)
    rate = EurostatUnemployment(client, config.UNEMPLOYMENT).unemployment_rate()
    assert (rate.latest().period, rate.latest().value) == ("2026-10", 6.6)
    assert len(rate.observations) == 30 and "geo=EA21" in rate.provenance.source
    gdp = EurostatRealGdp(client, config.REAL_GDP).real_gdp_levels()
    assert gdp.latest().period == "2026-Q3"
    assert gdp.latest().value / gdp.get("2026-Q2").value - 1 == pytest.approx(0.0039139, abs=1e-6)


# ---------- portal de datos del BCE ----------

def test_ecb_rates_and_adjusted_indices(http):
    client = EcbDataClient(http, config.ECB_DATA_API)
    rates = EcbMonetaryRates(client, config.DEPOSIT_FACILITY_RATE, config.ESTR)
    assert (rates.deposit_facility_rate().latest().period, rates.deposit_facility_rate().latest().value) == (
        "2026-12-08", 2.5)
    assert rates.estr().latest().value == 2.445
    prices = EcbAdjustedPrices(client, config.HICP_HEADLINE_ADJUSTED, config.HICP_CORE_ADJUSTED)
    assert prices.core_adjusted_index().latest().value == pytest.approx(103.25, abs=0.01)
    assert prices.headline_adjusted_index().get("2026-08").value == pytest.approx(103.52, abs=0.01)


# ---------- Eurex ----------

def test_eurex_takes_the_csv_linked_today_and_reads_only_the_estr_block(http):
    curve = EurexOisCurve(http, config.EUREX_SETTLEMENT_PAGE, config.ESTR_CURVE_ID, config.CURVE_TENORS_MONTHS,
                          config.FORWARD_STEP_MONTHS, config.FORWARD_HORIZON_MONTHS)
    result = curve.estr_ois_curve()
    assert result.value_date == date(2026, 12, 7)
    assert "settlement-prices_20261207.csv" in result.provenance.url
    points = {p.tenor: p for p in result.points}
    # Z publicado por Eurex en el archivo del 2026-12-07 (en tanto por uno, x 100).
    assert points["1Y"].days == 365 and points["1Y"].zero_rate_pct == pytest.approx(2.85963, abs=1e-4)
    assert points["2Y"].days == 731   # 2028 es bisiesto
    forwards = {f.period: f for f in result.forwards}
    assert len(forwards) == 12 and forwards["33M-36M"].end_days == 1096
    # 0-3M: con DF(0) = 1, el forward es el tipo cero que publica Eurex a 90 días (2,6593 %).
    assert forwards["0M-3M"].forward_rate_pct == pytest.approx(2.65927, abs=1e-4)
    # 9M-12M: ln(DF(274) / DF(365)) / (91 / 360) con los DF del archivo.
    assert forwards["9M-12M"].forward_rate_pct == pytest.approx(2.9775, abs=1e-4)
    total_lines = sum(1 for _ in (http._file(result.provenance.url)).open())
    assert http.lines_read < total_lines   # dejó de leer al terminar el bloque de la curva


def inflation_swaps(http, lag_months: int = config.INFLATION_SWAP_LAG_MONTHS) -> EurexInflationSwaps:
    return EurexInflationSwaps(http, config.EUREX_SETTLEMENT_PAGE, config.HICP_SWAP_CURVE_ID,
                               config.INFLATION_SWAP_TENORS_MONTHS, lag_months)


def test_eurex_inflation_swaps_take_the_base_index_and_the_level_of_each_payment_date(http):
    curve = inflation_swaps(http).hicp_inflation_swap_curve()
    # Archivo del 2026-12-07: base = índice de sep-26 (104,29, publicado); pagos a 182, 365 y 731 días.
    assert (curve.value_date, curve.base_month, curve.base_level) == (date(2026, 12, 7), date(2026, 9, 1), 104.29)
    points = {p.tenor: p for p in curve.points}
    assert points["6M"].maturity == date(2027, 6, 7) and points["6M"].index_level == 105.53185542799206
    assert points["1Y"].index_level == 106.499644375 and points["2Y"].index_level == 108.70020046313127
    assert "HICPXT" in curve.provenance.source and "settlement-prices_20261207.csv" in curve.provenance.url
    total_lines = sum(1 for _ in (http._file(curve.provenance.url)).open())
    assert http.lines_read < total_lines   # dejó de leer al terminar el bloque de la curva


def test_eurex_inflation_swaps_fail_if_the_lag_convention_changes(http):
    with pytest.raises(ValueError, match="convención"):
        inflation_swaps(http, lag_months=2).hicp_inflation_swap_curve()


# ---------- mercados de predicción ----------

def test_kalshi_groups_outcomes_by_meeting(http):
    meetings = KalshiEcbMarkets(http, config.KALSHI_API, config.KALSHI_SERIES, config.KALSHI_PAGE).ecb_meetings()
    assert [m.meeting_date for m in meetings] == [date(2026, 12, 17)]
    quotes = {q.outcome: q for q in meetings[0].quotes}
    assert set(quotes) == set(Outcome)
    assert (quotes[Outcome.HIKE_25].bid, quotes[Outcome.HIKE_25].ask) == (0.95, 0.96)


def test_polymarket_keeps_only_rate_decision_events(http):
    meetings = PolymarketEcbMarkets(http, config.POLYMARKET_API, config.POLYMARKET_QUERY,
                                    config.POLYMARKET_TITLE_PREFIX, config.POLYMARKET_EVENT_URL).ecb_meetings()
    assert [m.meeting_date for m in meetings] == [date(2026, 12, 17), date(2027, 2, 4), date(2027, 3, 18),
                                                   date(2027, 4, 29)]   # sin «Next ECB President?»
    hold = {q.outcome: q for q in meetings[1].quotes}[Outcome.HOLD]
    assert (hold.bid, hold.ask, hold.last) == (0.88, 0.9, 0.89)   # febrero, «No Change»


def test_polymarket_bid_falls_back_to_ask_minus_spread():
    from core.ecb.infrastructure.polymarket import _quote
    quote = _quote({"groupItemTitle": "No change", "bestAsk": 0.9, "spread": 0.02, "outcomePrices": '["0.89", "0.11"]'})
    assert quote.bid == pytest.approx(0.88)
    assert _quote({"groupItemTitle": "Next ECB President", "outcomePrices": '["0.5", "0.5"]'}) is None


@pytest.mark.parametrize("make", [
    lambda http: KalshiEcbMarkets(http, config.KALSHI_API, config.KALSHI_SERIES, config.KALSHI_PAGE),
    lambda http: PolymarketEcbMarkets(http, config.POLYMARKET_API, config.POLYMARKET_QUERY,
                                      config.POLYMARKET_TITLE_PREFIX, config.POLYMARKET_EVENT_URL),
])
def test_every_prediction_market_honours_the_same_contract(http, make):
    """Sustitución de Liskov: cualquier PredictionMarketSource se usa igual."""
    source = make(http)
    meetings = source.ecb_meetings()
    assert meetings and isinstance(source.venue, str)
    for meeting in meetings:
        assert meeting.venue == source.venue
        outcomes = [q.outcome for q in meeting.quotes]
        assert len(outcomes) == len(set(outcomes))
        for quote in meeting.quotes:
            assert all(p is None or 0 <= p <= 1 for p in (quote.bid, quote.ask, quote.last))
        assert sum(p.probability for p in meeting_odds(meeting).probabilities) == pytest.approx(1.0)


# ---------- web del BCE ----------

def _website(http, now=datetime(2026, 12, 8, tzinfo=timezone.utc)):
    return EcbWebsite(http, FixedClock(now), config.ECB_WEBSITE, config.ECB_CALENDAR_PATH,
                      config.ECB_STATEMENTS_LISTING, config.ECB_ACCOUNTS_LISTING)


def test_calendar_keeps_decision_days_only(http):
    dates = _website(http).meeting_calendar().decision_dates
    assert dates[:2] == (date(2026, 12, 17), date(2027, 2, 4))
    assert date(2026, 12, 16) not in dates   # «Day 1»: no hay decisión ese día


def test_latest_statement_and_account_use_the_publication_date(http):
    website = _website(http)
    statement = website.latest_statement()
    assert (statement.kind, statement.published) == (TextKind.STATEMENT, date(2026, 10, 29))
    assert "keep the three key ECB interest rates unchanged" in statement.text
    account = website.latest_account()
    assert (account.published, account.meeting) == (date(2026, 11, 26), "28-29 October 2026")
    assert account.url.endswith("ecb.mg261126~ccf28c8071.en.html")


def test_in_january_the_previous_year_listing_is_used(http):
    # En enero de 2027 el listado de 2027 aún no existe (404): se usa el de 2026.
    statement = _website(http, now=datetime(2027, 1, 10, tzinfo=timezone.utc)).latest_statement()
    assert statement.published == date(2026, 10, 29)
