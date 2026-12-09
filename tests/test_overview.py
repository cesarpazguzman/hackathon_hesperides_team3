"""Lo que la web enseña sin modelo: las tres opciones (Python hace las cuentas) y el BCE. Sin red ni tokens."""

import pytest
from fastapi.testclient import TestClient

from app import app
from core import overview, tools

client = TestClient(app)


def test_compare_uses_the_analyst_tools_and_ranks_by_annual_net():
    data = overview.compare(10_000)
    letras = next(o for o in data["options"] if o["key"] == "treasury_bill_12m")
    # Lo mismo que daría net_return al analista: 10.000 € al tipo de la subasta, sus días y base 360.
    same = tools.net_return(10_000, letras["rate_pct"], letras["days"], 19, 360)
    assert letras["net_eur"] == same["net"]
    ranked = [o["annual_net_pct"] for o in data["options"]]
    assert ranked == sorted(ranked, reverse=True) and data["best"] == data["options"][0]["key"]


def test_compare_annualizes_before_comparing_different_terms():
    letras = next(o for o in overview.compare(10_000)["options"] if o["key"] == "treasury_bill_12m")
    period_pct = letras["net_eur"] / 10_000 * 100
    assert letras["days"] != 365 and letras["annual_net_pct"] != pytest.approx(period_pct, abs=0.005)


def test_real_return_flags_lost_purchasing_power():
    data = overview.compare(10_000)
    for option in data["options"]:
        assert option["loses_purchasing_power"] == (option["real_pct"] < 0)
    assert "inflación" in data["headline"]


def test_compare_endpoint_validates_the_amount():
    assert client.get("/api/compare?amount=10000").status_code == 200
    assert client.get("/api/compare?amount=5").status_code == 400


def test_ecb_card_has_dated_prediction_marked_as_opinion():
    card = client.get("/api/ecb").json()
    if not card["available"]:
        pytest.skip("Sin data/ecb/analyst.json")
    assert card["deposit_rate"]["value"] is not None and card["next_meeting"]
    if card["prediction"]:
        assert card["prediction"]["as_of"] and card["prediction"]["model"]
        assert sum(p["pct"] for p in card["prediction"]["probabilities_pct"]) == pytest.approx(100, abs=2)
