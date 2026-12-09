"""Tests de lo que pinta la web (C): la conversación entre piezas y el reparto del tiempo. Sin red ni tokens.

La web no hace cuentas: los porcentajes los calcula `core/agent.py` y aquí se comprueba que llegan bien y que la
respuesta de mentira (`web/sample-answer.json`, la de `?sample`) tiene la misma forma que una de verdad.
"""

import json
import math
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import app
from core import agent, reviewer
from test_core import fake_reviewer, scripted, tool_call

ROOT = Path(__file__).resolve().parent.parent
client = TestClient(app)


@pytest.fixture(autouse=True)
def no_real_llm(monkeypatch):
    monkeypatch.setattr(reviewer, "default_chat", lambda: None)
    monkeypatch.delenv("REVIEWER", raising=False)
    monkeypatch.delenv("SELF_URL", raising=False)


def real_run() -> dict:
    return agent.run("¿Cuánto es 2 por 21?", scripted(
        tool_call("calculate", {"expression": "2*21"}), {"content": "Son 42."}),
        review=fake_reviewer({"verdict": "approved", "objections": []}, model_seconds=2.0, seconds=2.5))


def test_time_shares_add_up_to_100():
    # 6 s de modelo, 1,5 de mensajes y 0,5 de resto, sobre 8 s: 75 %, 18,75 % (-> 18,8) y lo que falta, 6,2 %.
    assert agent.time_shares(6.0, 1.5, 0.5) == {"model": 75.0, "transport": 18.8, "harness": 6.2}
    assert agent.time_shares(0.0, 0.0, 0.0) == {"model": 0.0, "transport": 0.0, "harness": 0.0}


def test_timing_has_the_three_parts_and_their_shares():
    # Un revisor que de verdad tarda lo que dice: 0,1 s de ida y vuelta, 0,06 de ellos su modelo.
    approve = fake_reviewer({"verdict": "approved", "objections": []}, model_seconds=0.06, seconds=0.1)

    def slow_review(proposal):
        time.sleep(0.1)
        return approve(proposal)
    timing = agent.run("¿Cuánto es 2 por 21?", scripted(
        tool_call("calculate", {"expression": "2*21"}), {"content": "Son 42."}), review=slow_review)["timing"]
    assert timing["model_seconds"] >= 0.06   # el modelo del revisor cuenta como modelo
    assert timing["transport_seconds"] == pytest.approx(0.04, abs=0.01)   # 0,1 s del A2A menos sus 0,06 de modelo
    parts = timing["model_seconds"] + timing["transport_seconds"] + timing["harness_seconds"]
    assert parts == pytest.approx(timing["total_seconds"], abs=2e-3)
    assert sum(timing["shares_pct"].values()) == pytest.approx(100, abs=0.11)


def test_sample_answer_has_the_shape_of_a_real_one():
    sample = json.loads((ROOT / "web" / "sample-answer.json").read_text(encoding="utf-8"))
    real = real_run()
    assert sample["sample"] is True   # la web lo enseña como «de mentira»
    assert set(sample) - {"sample"} == set(real)
    assert set(sample["timing"]) == set(real["timing"])
    assert set(sample["timing"]["shares_pct"]) == set(real["timing"]["shares_pct"])
    for message in sample["dialogue"]:
        assert {"from", "to", "protocol", "method", "summary", "seconds"} <= set(message)
    assert sum(sample["timing"]["shares_pct"].values()) == pytest.approx(100, abs=0.11)
    assert sample["verified"] and sample["unsupported_numbers"] == []


def test_page_has_the_conversation_and_the_timing_bar():
    page = client.get("/").text
    assert 'id="dialogue"' in page and 'id="timing-bar"' in page
    script = client.get("/app.js").text
    assert "renderDialogue" in script and "shares_pct" in script
    assert client.get("/sample-answer.json").status_code == 200


def test_time_shares_never_show_minus_zero():
    # 5,231 + 0,138 + 0,003 s: 100 - 97,4 - 2,6 daba -0.0 y la web pintaba «Código Python · -0 %».
    shares = agent.time_shares(5.231, 0.138, 0.003)
    assert math.copysign(1, shares["harness"]) == 1.0
