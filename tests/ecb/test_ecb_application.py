"""Tests de la aplicación: el refresco de cada fuente y el orquestador, con fakes (sin red, sin archivos)."""

import math
import time
from datetime import date, datetime, timedelta, timezone

import pytest
from conftest import FixedClock

from core.ecb.application.orchestrator import EcbSources, OutlookOrchestrator, SourceKey
from core.ecb.application.ports import CacheEntry
from core.ecb.application.refresh import SourceRefresher, SourceSpec
from core.ecb.domain.freshness import FreshnessPolicy
from core.ecb.domain.models import (
    CentralBankText, CurvePoint, ForwardPoint, InflationSwapCurve, InflationSwapPoint, MeetingCalendar, MeetingMarket, Observation,
    OisCurve, Outcome, OutcomeQuote, Provenance, Series, Status, TextKind,
)
from core.ecb.domain.periods import shift_month, shift_quarter
from core.ecb.domain.taylor import TaylorRule

SOURCE = Provenance("prueba", "https://example.invalid")
NOW = datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc)


class DictCache:
    def __init__(self) -> None:
        self.entries: dict[str, CacheEntry] = {}

    def load(self, key, value_type):
        return self.entries.get(key)

    def save(self, key, entry):
        self.entries[key] = entry


def series(key: str, values: dict[str, float]) -> Series:
    return Series(key, key, "%", tuple(Observation(p, v) for p, v in values.items()), SOURCE)


def spec(fetch, max_age_days=45, as_of=lambda s: date(2026, 11, 30)) -> SourceSpec:
    return SourceSpec("x", "Dato de prueba", fetch, Series, as_of, FreshnessPolicy(max_age_days))


# ---------- refresco de una fuente ----------

def test_a_source_is_asked_once_per_day():
    cache, calls = DictCache(), []
    refresher = SourceRefresher(cache, FixedClock(NOW))
    fetch = lambda: calls.append(1) or series("x", {"2026-11": 1.0})
    first, second = refresher.refresh(spec(fetch)), refresher.refresh(spec(fetch))
    assert len(calls) == 1
    assert (first.status, first.from_cache) == (Status.OK, False)
    assert (second.status, second.from_cache) == (Status.OK, True)


def test_a_copy_from_yesterday_is_refreshed():
    cache = DictCache()
    cache.save("x", CacheEntry(series("x", {"2026-10": 1.0}), NOW - timedelta(days=1)))
    result = SourceRefresher(cache, FixedClock(NOW)).refresh(spec(lambda: series("x", {"2026-11": 2.0})))
    assert result.value.latest().value == 2.0 and not result.from_cache
    assert cache.entries["x"].fetched_at == NOW


def test_a_failing_source_falls_back_to_the_last_copy_and_says_so():
    cache = DictCache()
    cache.save("x", CacheEntry(series("x", {"2026-11": 1.0}), NOW - timedelta(days=2)))

    def down():
        raise TimeoutError("sin respuesta")
    result = SourceRefresher(cache, FixedClock(NOW)).refresh(spec(down))
    assert result.status is Status.STALE and result.value.latest().value == 1.0
    assert "TimeoutError" in result.warnings[0] and "2026-12-06" in result.warnings[0]


def test_a_failing_source_without_copy_is_missing_not_invented():
    def down():
        raise ValueError("formato inesperado")
    result = SourceRefresher(DictCache(), FixedClock(NOW)).refresh(spec(down))
    assert result.status is Status.MISSING and result.value is None and result.warnings


def test_old_data_is_flagged_even_if_the_source_answers():
    result = SourceRefresher(DictCache(), FixedClock(NOW)).refresh(
        spec(lambda: series("x", {"2026-08": 1.0}), max_age_days=45, as_of=lambda s: date(2026, 8, 31)))
    assert result.status is Status.STALE and "2026-08-31" in result.warnings[0]


def test_an_unreadable_cache_counts_as_no_cache():
    class BrokenCache(DictCache):
        def load(self, key, value_type):
            raise ValueError("JSON roto")
    result = SourceRefresher(BrokenCache(), FixedClock(NOW)).refresh(spec(lambda: series("x", {"2026-11": 1.0})))
    assert result.status is Status.OK


# ---------- orquestador con fuentes de mentira ----------

class FakeSources:
    """Una sola clase que hace de todos los puertos, con datos pequeños hechos a mano."""

    venue = "fake"

    def __init__(self, fail: set[str] = frozenset(), slow: set[str] = frozenset()) -> None:
        self.fail, self.slow = fail, slow

    def _guard(self, name: str) -> None:
        if name in self.slow:
            time.sleep(1.0)
        if name in self.fail:
            raise ConnectionError(f"{name} caída")

    def headline_annual_rate(self):
        self._guard("headline")
        return series("h", {"2025-11": 2.1, "2026-08": 3.2, "2026-11": 3.7})

    def core_annual_rate(self):
        return series("c", {"2025-11": 2.4, "2026-08": 2.4, "2026-11": 2.4})

    def headline_adjusted_index(self):
        return series("hi", {"2026-05": 100.0, "2026-08": 100.0, "2026-11": 101.0})

    def core_adjusted_index(self):
        return series("ci", {"2026-05": 100.0, "2026-08": 100.0, "2026-11": 100.5})

    def unemployment_rate(self):
        return series("u", {shift_month("2024-05", k): 6.5 for k in range(30)})

    def real_gdp_levels(self):
        self._guard("gdp")
        return series("g", {shift_quarter("2025-Q4", k): 100.0 + k for k in range(4)})

    def deposit_facility_rate(self):
        return series("dfr", {"2026-12-08": 2.5})

    def estr(self):
        return series("estr", {"2026-12-07": 2.445})

    def estr_ois_curve(self):
        return OisCurve("EUR.ESTR.1D", date(2026, 12, 7),
                        (CurvePoint("1Y", date(2027, 12, 7), 365, 2.8596),), SOURCE,
                        (ForwardPoint("9M-12M", date(2027, 9, 7), date(2027, 12, 7), 274, 365, 2.9775),))

    def hicp_inflation_swap_curve(self):
        self._guard("swaps")
        return InflationSwapCurve("EUR.HICPXT.0D", date(2026, 12, 7), date(2026, 9, 1), 100.0,
                                  (InflationSwapPoint("1Y", 12, date(2027, 12, 7), 100.0 * math.exp(0.03)),), SOURCE)

    def meeting_calendar(self):
        return MeetingCalendar((date(2026, 10, 29), date(2026, 12, 17), date(2027, 2, 4)), SOURCE)

    def latest_statement(self):
        return CentralBankText(TextKind.STATEMENT, "Monetary policy decisions", date(2026, 10, 29),
                               "https://example.invalid/mp", "The Governing Council decided...")

    def latest_account(self):
        return CentralBankText(TextKind.ACCOUNT, "Meeting of 28-29 October 2026", date(2026, 11, 26),
                               "https://example.invalid/mg", "Account...", "28-29 October 2026")

    def ecb_meetings(self):
        self._guard("markets")
        quotes = (OutcomeQuote(Outcome.HIKE_25, 0.95, 0.97, 0.96, 100), OutcomeQuote(Outcome.HOLD, 0.03, 0.05, 0.04, 50))
        return (MeetingMarket("fake", date(2026, 12, 17), quotes, SOURCE),
                MeetingMarket("fake", date(2026, 10, 29), quotes, SOURCE))   # ya pasada: no debe salir


def orchestrator(sources: FakeSources, budget: float = 5.0, cache=None) -> OutlookOrchestrator:
    policies = {k: FreshnessPolicy(400) for k in vars(SourceKey).values() if isinstance(k, str)}
    clock = FixedClock(NOW)
    return OutlookOrchestrator(
        EcbSources(sources, sources, sources, sources, sources, sources, sources, sources, sources, sources,
                   (sources,)),
        SourceRefresher(cache or DictCache(), clock), clock, policies, TaylorRule(-0.5, 0.0, 0.5), budget,
        notes=("nota",))


def test_orchestrator_builds_every_section_from_the_sources():
    outlook = orchestrator(FakeSources()).build()
    assert outlook.inflation.headline.annual_rate.value == 3.7
    assert outlook.unemployment.quarter_average.value == pytest.approx(6.5)
    # PIB 102 -> 103: (103/102)^4 - 1 = 3,9999...% ; Taylor central con la general interanual:
    # 0 + 3,7 + 0,5·1,7 + 0,5·(g - 1,5)
    g = ((103 / 102) ** 4 - 1) * 100
    headline_annual = next(b for b in outlook.taylor_bands if (b.inflation_measure, b.inflation_horizon)
                           == ("headline", "annual"))
    assert headline_annual.central == pytest.approx(3.7 + 0.85 + 0.5 * (g - 1.5))
    assert headline_annual.distance_to_policy_rate == pytest.approx(headline_annual.central - 2.5)
    assert len(outlook.taylor_bands) == 4   # general/subyacente x interanual/trimestral anualizada
    assert outlook.next_meetings == (date(2026, 12, 17), date(2027, 2, 4))
    assert [o.meeting_date for o in outlook.market_odds] == [date(2026, 12, 17)]
    assert all(s.status is Status.OK for s in outlook.sources) and not outlook.warnings()


def test_orchestrator_measures_inflation_swaps_against_the_target():
    # 1Y: base 100 -> 100·e^0,03: 3 % continuo; objetivo 2 % (el de la regla de Taylor) -> +1 pp, pérdida 1 pp².
    (one_year,) = orchestrator(FakeSources()).build().inflation_expectations
    assert one_year.implied.value == pytest.approx(3.0)
    assert one_year.gap_to_target.value == pytest.approx(1.0) and one_year.loss.value == pytest.approx(1.0)
    outlook = orchestrator(FakeSources(fail={"swaps"})).build()
    assert outlook.inflation_expectations == () and outlook.inflation_swaps is None
    assert outlook.source(SourceKey.INFLATION_SWAPS).status is Status.MISSING


def test_one_source_down_does_not_break_the_rest():
    outlook = orchestrator(FakeSources(fail={"gdp", "markets"})).build()
    assert outlook.growth is None and outlook.taylor_bands == () and outlook.market_odds == ()
    assert outlook.inflation.headline is not None
    assert outlook.source(SourceKey.REAL_GDP).status is Status.MISSING
    assert len(outlook.warnings()) == 2


def test_a_slow_source_does_not_hold_the_answer_and_its_copy_is_used():
    cache = DictCache()
    cache.save(SourceKey.HEADLINE_ANNUAL, CacheEntry(series("h", {"2026-10": 3.9}), NOW - timedelta(days=1)))
    started = time.perf_counter()
    outlook = orchestrator(FakeSources(slow={"headline"}), budget=0.3, cache=cache).build()
    assert time.perf_counter() - started < 0.9    # no esperó al segundo que tarda la fuente lenta
    result = outlook.source(SourceKey.HEADLINE_ANNUAL)
    assert result.status is Status.STALE and result.value.latest().value == 3.9
    assert any("no respondió" in w for w in outlook.warnings())
