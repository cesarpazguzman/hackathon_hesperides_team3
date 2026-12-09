"""Tests del dominio del módulo BCE: Python puro, sin red ni archivos.

Los valores esperados están calculados a mano (o vienen de una fuente independiente, como el tipo cero que publica
Eurex), nunca con la función que se prueba.
"""

import math
from datetime import date, datetime

import pytest

from core.ecb.domain.breakeven import implied_inflation, inflation_expectations, quadratic_loss
from core.ecb.domain.curve import tenor_points, zero_rate_from_discount_factor
from core.ecb.domain.freshness import FreshnessPolicy
from core.ecb.domain.growth import growth_measures
from core.ecb.domain.inflation import inflation_measures
from core.ecb.domain.labour import unemployment_measures
from core.ecb.domain.models import (
    InflationSwapCurve, InflationSwapPoint, MeetingMarket, Observation, Outcome, OutcomeQuote, Provenance, Series,
)
from core.ecb.domain.odds import meeting_odds
from core.ecb.domain.periods import add_months, last_complete_quarter, period_end, shift_month, shift_quarter
from core.ecb.domain.reports import Measure
from core.ecb.domain.taylor import TaylorRule

SOURCE = Provenance("prueba", "https://example.invalid")


def series(values: dict[str, float], unit: str = "%") -> Series:
    return Series("test", "Serie de prueba", unit, tuple(Observation(p, v) for p, v in values.items()), SOURCE)


def months(first: str, count: int) -> list[str]:
    return [shift_month(first, k) for k in range(count)]


# ---------- periodos ----------

def test_periods_cross_year_boundaries():
    assert shift_month("2026-01", -1) == "2025-12"
    assert shift_month("2025-11", 12) == "2026-11"
    assert shift_quarter("2026-Q1", -1) == "2025-Q4"


def test_last_complete_quarter_needs_its_three_months():
    assert last_complete_quarter("2026-10") == "2026-Q3"   # octubre: el cuarto trimestre aún no está completo
    assert last_complete_quarter("2026-09") == "2026-Q3"


def test_period_end_and_add_months():
    assert period_end("2026-02") == date(2026, 2, 28)
    assert period_end("2026-Q3") == date(2026, 9, 30)
    assert period_end("2026-12-08") == date(2026, 12, 8)
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)


def test_series_are_sorted_and_cannot_be_empty():
    s = series({"2026-02": 2.0, "2026-01": 1.0})
    assert s.latest().period == "2026-02"
    with pytest.raises(ValueError):
        Series("x", "x", "%", (), SOURCE)


# ---------- inflación ----------

def test_inflation_annual_rate_and_its_changes():
    # Interanual 2,1 % hace 12 meses, 3,2 % hace 3 meses y 3,7 % ahora: +0,5 pp y +1,6 pp.
    rates = series({"2025-11": 2.1, "2026-08": 3.2, "2026-11": 3.7})
    m = inflation_measures(rates, None)
    assert m.annual_rate.value == 3.7 and m.annual_rate.period == "2026-11"
    assert m.annual_rate_change_3m.value == pytest.approx(0.5)
    assert m.annual_rate_change_12m.value == pytest.approx(1.6)
    assert m.annualized_3m is None   # sin índice desestacionalizado no se calcula


def test_inflation_annualized_3m_is_compounded():
    # Índice 100 -> 101 en tres meses: (1,01)^4 - 1 = 4,060401 %. El trimestre anterior, 100 -> 100: 0 %.
    index = series({"2026-05": 100.0, "2026-08": 100.0, "2026-11": 101.0}, unit="índice")
    m = inflation_measures(series({"2026-11": 3.7}), index)
    assert m.annualized_3m.value == pytest.approx(4.060401)
    assert m.annualized_3m_change.value == pytest.approx(4.060401)
    assert m.annual_rate_change_3m is None   # falta el dato de hace 3 meses: no se inventa


# ---------- paro ----------

def test_unemployment_quarter_and_annual_averages():
    # 6,0 % hasta marzo de 2026; 6,3 % en el segundo trimestre; 6,6 % en el tercero; octubre 6,7 %.
    values = {p: 6.0 for p in months("2024-10", 18)}                       # oct-2024 .. mar-2026
    values |= {p: 6.3 for p in months("2026-04", 3)} | {p: 6.6 for p in months("2026-07", 3)}
    values["2026-10"] = 6.7
    m = unemployment_measures(series(values))
    assert (m.latest_month.value, m.latest_month.period) == (6.7, "2026-10")
    assert (m.quarter_average.value, m.quarter_average.period) == (pytest.approx(6.6), "2026-Q3")
    assert m.quarter_change.value == pytest.approx(0.3)        # 6,6 frente a 6,3
    assert m.quarter_change_year.value == pytest.approx(0.6)   # 6,6 frente a 6,0
    # Oct-2025 .. sep-2026: (6 · 6,0 + 3 · 6,3 + 3 · 6,6) / 12 = 74,7 / 12 = 6,225; los 12 anteriores, 6,0.
    assert m.annual_average.value == pytest.approx(6.225)
    assert m.annual_change.value == pytest.approx(0.225)


def test_unemployment_does_not_average_over_gaps():
    m = unemployment_measures(series({"2026-07": 6.5, "2026-09": 6.6}))   # falta agosto
    assert m.quarter_average is None and m.annual_average is None


# ---------- PIB ----------

def test_growth_is_annualized_from_levels():
    # 100 -> 101: 1 % en el trimestre; (1,01)^4 - 1 = 4,060401 % anualizado; frente al 1,5 %: +2,560401 pp.
    m = growth_measures(series({"2026-Q2": 100.0, "2026-Q3": 101.0}, unit="MEUR"), trend_growth_pct=1.5)
    assert m.quarter_on_quarter.value == pytest.approx(1.0)
    assert m.annualized.value == pytest.approx(4.060401)
    assert m.gap_to_trend.value == pytest.approx(2.560401)


def test_growth_needs_two_consecutive_quarters():
    assert growth_measures(series({"2026-Q1": 100.0, "2026-Q3": 101.0}), trend_growth_pct=1.5) is None


# ---------- Taylor ----------

def test_taylor_band_by_hand():
    # r* -0,5 / 0 / 0,5; π = 3; g = 2,5 -> 0 + 3 + 0,5 · (3 - 2) + 0,5 · (2,5 - 1,5) = 4,0 en el centro.
    rule = TaylorRule(-0.5, 0.0, 0.5)
    band = rule.band(Measure(3.0, "%", "2026-11"), Measure(2.5, "%", "2026-Q3"), "headline", "annual",
                     policy_rate=2.5)
    assert (band.low, band.central, band.high) == pytest.approx((3.5, 4.0, 4.5))
    assert band.distance_to_policy_rate == pytest.approx(1.5)


def test_taylor_rejects_an_unordered_band():
    with pytest.raises(ValueError):
        TaylorRule(0.5, 0.0, -0.5)


# ---------- curva ----------

def test_zero_rate_matches_the_one_eurex_publishes():
    # Archivo de Eurex del 2026-12-07, EUR.ESTR.1D a 365 días: DF 0,97142284 y Z publicado 2,8596 %.
    assert zero_rate_from_discount_factor(0.97142284, 365) == pytest.approx(2.8596, abs=1e-4)


def test_tenor_points_prefer_z_and_fall_back_to_the_discount_factor():
    value_date = date(2026, 12, 7)   # 3M -> 2027-03-07 (90 días); 6M -> 2027-06-07 (182 días)
    points = tenor_points(value_date, {"3M": 3, "6M": 6, "1Y": 12},
                          zero_rates={90: 0.0266}, discount_factors={182: 0.98617050})
    by_tenor = {p.tenor: p for p in points}
    assert by_tenor["3M"].days == 90 and by_tenor["3M"].zero_rate_pct == pytest.approx(2.66)
    assert by_tenor["6M"].zero_rate_pct == pytest.approx(2.7546, abs=1e-4)   # Z de Eurex a 182 días
    assert "1Y" not in by_tenor   # sin dato para ese día: se omite, no se interpola


# ---------- swaps de inflación ----------

def test_implied_inflation_is_continuously_compounded():
    # Base 100 e índice 100·e^0,03 a 1 año -> ln(e^0,03) / 1 = 3 %. A 6 meses, 100·e^0,01 -> 0,01 / 0,5 = 2 %.
    assert implied_inflation(100.0, 100.0 * math.exp(0.03), 1.0) == pytest.approx(3.0)
    assert implied_inflation(100.0, 100.0 * math.exp(0.01), 0.5) == pytest.approx(2.0)
    # Archivo de Eurex del 2026-12-07: 104,29 (sep-26) -> 106,49964 (sep-27). ln(1,021187) = 0,020966.
    assert implied_inflation(104.29, 106.499644375, 1.0) == pytest.approx(2.0966, abs=1e-4)
    with pytest.raises(ValueError):
        implied_inflation(0.0, 101.0, 1.0)


def test_quadratic_loss_is_symmetric_around_the_target():
    assert quadratic_loss(2.5, 2.0) == pytest.approx(0.25)
    assert quadratic_loss(1.5, 2.0) == pytest.approx(0.25)
    assert quadratic_loss(2.0, 2.0) == 0.0


def test_inflation_expectations_by_tenor():
    # 6M: 100·e^0,01 -> 2 %, distancia 0, pérdida 0. 2Y: 100·e^0,05 -> 0,05 / 2 = 2,5 %, distancia +0,5,
    # pérdida 0,25.
    curve = InflationSwapCurve("EUR.HICPXT.0D", date(2026, 12, 7), date(2026, 9, 1), 100.0, (
        InflationSwapPoint("6M", 6, date(2027, 6, 7), 100.0 * math.exp(0.01)),
        InflationSwapPoint("2Y", 24, date(2028, 12, 7), 100.0 * math.exp(0.05)),
    ), SOURCE)
    six, two = inflation_expectations(curve, target_pct=2.0)
    assert (six.tenor, six.years, six.implied.value) == ("6M", 0.5, pytest.approx(2.0))
    assert six.gap_to_target.value == pytest.approx(0.0, abs=1e-12) and six.loss.value == pytest.approx(0.0)
    assert six.implied.period == "2026-09/2027-03"   # índices de sep-26 y mar-27, no de hoy
    assert two.implied.value == pytest.approx(2.5) and two.gap_to_target.value == pytest.approx(0.5)
    assert two.loss.value == pytest.approx(0.25) and two.loss.unit == "pp²"
    assert two.gap_to_target.unit == "pp" and two.implied.period == "2026-09/2028-09"


# ---------- mercados de predicción ----------

def test_odds_use_the_mid_price_and_are_normalized():
    # Mantener 0,016/0,026 -> 0,021; subir 0,962/0,974 -> 0,968; bajar sin horquilla, último 0,0025.
    # Suma 0,9915: mantener = 0,021 / 0,9915 = 0,021180...
    market = MeetingMarket("test", date(2026, 12, 17), (
        OutcomeQuote(Outcome.HOLD, 0.016, 0.026, 0.02, 100),
        OutcomeQuote(Outcome.HIKE_25, 0.962, 0.974, 0.97, 100),
        OutcomeQuote(Outcome.CUT_25, None, 0.003, 0.0025, 10),
    ), SOURCE)
    odds = {p.outcome: p for p in meeting_odds(market).probabilities}
    assert odds[Outcome.HOLD].price == pytest.approx(0.021)
    assert odds[Outcome.HOLD].probability == pytest.approx(0.021 / 0.9915)
    assert sum(p.probability for p in odds.values()) == pytest.approx(1.0)


def test_odds_without_any_price_are_none():
    market = MeetingMarket("test", date(2026, 12, 17), (OutcomeQuote(Outcome.HOLD, None, None, None, 0),), SOURCE)
    assert meeting_odds(market) is None


# ---------- frescura ----------

def test_refresh_once_per_calendar_day():
    policy = FreshnessPolicy(max_age_days=5)
    now = datetime(2026, 12, 8, 9, 0)
    assert not policy.needs_refresh(datetime(2026, 12, 8, 0, 1), now)
    assert policy.needs_refresh(datetime(2026, 12, 7, 23, 59), now)
    assert policy.needs_refresh(None, now)


def test_outdated_counts_days_from_the_end_of_the_period():
    policy = FreshnessPolicy(max_age_days=45)
    assert not policy.is_outdated(period_end("2026-11"), date(2026, 12, 8))
    assert policy.is_outdated(period_end("2026-09"), date(2026, 12, 8))   # 69 días
