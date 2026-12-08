"""Tests de la caché en archivos (ida y vuelta a JSON, semilla) y de la vista que verá el agente."""

import json
from datetime import date, datetime, timezone

from test_ecb_application import FakeSources, orchestrator

from core.ecb.application.ports import CacheEntry
from core.ecb.domain.models import InflationSwapCurve, MeetingMarket, OisCurve, Series, Status
from core.ecb.infrastructure.file_cache import JsonFileCache
from core.ecb.interface.presenter import SCHEMA_VERSION, present

NOW = datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc)


def test_cache_round_trip_keeps_every_type(tmp_path):
    fake = FakeSources()
    cache = JsonFileCache(tmp_path)
    for key, value, value_type in (("s", fake.headline_annual_rate(), Series),
                                   ("c", fake.estr_ois_curve(), OisCurve),
                                   ("i", fake.hicp_inflation_swap_curve(), InflationSwapCurve),
                                   ("m", fake.ecb_meetings(), tuple[MeetingMarket, ...])):
        cache.save(key, CacheEntry(value, NOW))
        loaded = cache.load(key, value_type)
        assert loaded.value == value and loaded.fetched_at == NOW


def test_cache_falls_back_to_the_seed(tmp_path):
    seed, live = tmp_path / "seed", tmp_path / "live"
    JsonFileCache(seed).save("s", CacheEntry(FakeSources().estr(), NOW))
    loaded = JsonFileCache(live, seed_directory=seed).load("s", Series)
    assert loaded.value.latest().value == 2.445
    assert JsonFileCache(live).load("s", Series) is None


def test_presented_outlook_is_json_and_every_number_has_unit_period_and_source():
    view = present(orchestrator(FakeSources()).build())
    json.dumps(view, ensure_ascii=False)
    assert view["schema_version"] == SCHEMA_VERSION and view["notes"] == ["nota"]
    measures = [view["policy"]["deposit_facility_rate"], *view["inflation"]["headline"].values(),
                *view["unemployment"].values(), *view["growth"].values()]
    for m in measures:
        assert m is not None and {"value", "unit", "period", "status", "source", "url"} <= set(m)
    assert view["policy"]["next_meetings"] == ["2026-12-17", "2027-02-04"]
    hike = view["prediction_markets"][0]["outcomes"][0]
    assert hike["outcome"] == "hike_25bp" and hike["probability_pct"] == 96.0   # 0,96 / (0,96 + 0,04)


def test_presented_inflation_swaps_carry_unit_period_and_source():
    swaps = present(orchestrator(FakeSources()).build())["inflation_swaps"]
    assert swaps["base_index"] == {"period": "2026-09", "value": 100.0} and swaps["inflation_target_pct"] == 2.0
    (one_year,) = swaps["tenors"]
    assert one_year["tenor"] == "1Y" and one_year["maturity"] == "2027-12-07"
    implied, loss = one_year["implied_inflation"], one_year["quadratic_loss"]
    assert implied["value"] == 3.0 and implied["unit"] == "%" and implied["period"] == "2026-09/2027-09"
    assert loss["value"] == 1.0 and loss["unit"] == "pp²" and {"source", "url", "status"} <= set(loss)


def test_presented_outlook_marks_missing_sources():
    view = present(orchestrator(FakeSources(fail={"gdp"})).build())
    assert view["growth"] is None
    gdp = next(s for s in view["sources"] if s["key"] == "real_gdp")
    assert gdp["status"] == Status.MISSING.value and view["warnings"]


def test_central_bank_texts_are_summarised_for_the_agent():
    view = present(orchestrator(FakeSources()).build())
    account = view["central_bank_texts"]["account"]
    assert account["published"] == date(2026, 11, 26).isoformat() and account["meeting"] == "28-29 October 2026"
    assert len(account["excerpt"]) <= 600
