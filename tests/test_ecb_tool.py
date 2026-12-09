"""La herramienta `ecb_outlook` (C): lee data/ecb/analyst.json y llega al analista por MCP. Sin red ni tokens.

Sin `section` da lo esencial, que tiene que caber en una vuelta del analista: el documento entero (~30.000
caracteres) hizo que Groq rechazara la petición en producción (09/12/2026). Con `section`, el detalle de esa parte.
"""

import json

import pytest
from fastapi.testclient import TestClient

from app import app
from core import tools
from core.ecb.interface.analyst_view import DETAIL_SECTIONS, MAX_BRIEF_CHARS

client = TestClient(app)
DOCUMENT = json.loads((tools.DATA_DIR / "ecb" / "analyst.json").read_text(encoding="utf-8"))


def call(**arguments) -> dict:
    return json.loads(tools.run("ecb_outlook", arguments))


def test_the_essentials_are_small_and_carry_kimi_s_prediction_and_summary():
    raw = tools.run("ecb_outlook", {})
    assert len(raw) < MAX_BRIEF_CHARS
    brief = json.loads(raw)
    assert brief["prediction"] == DOCUMENT["prediction"] and brief["prediction"]["rationale"]
    assert brief["central_bank_texts"]["summary"]["text"] and brief["policy"] == DOCUMENT["policy"]
    assert brief["prediction_markets_by_direction"][0]["direction_probability_pct"] == \
        DOCUMENT["prediction_markets"][0]["direction_probability_pct"]
    assert "outcomes" not in json.dumps(brief) and "ois_curve" not in brief   # el detalle, aparte


@pytest.mark.parametrize("section", [s for s in DETAIL_SECTIONS if s != "notes"])
def test_every_section_comes_whole_with_the_notes(section):
    detail = call(section=section)
    assert detail[section] == DOCUMENT[section] and detail["notes"] == DOCUMENT["notes"]


def test_an_unknown_section_says_which_ones_exist():
    assert "ois_curve" in call(section="tipos")["error"]


def test_without_the_document_the_model_gets_an_error_it_can_read(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "DATA_DIR", tmp_path)
    assert "analyst.json" in call()["error"]


def test_ecb_outlook_is_published_over_mcp():
    listed = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).json()
    schema = next(t for t in listed["result"]["tools"] if t["name"] == "ecb_outlook")["inputSchema"]
    assert "section" in schema["properties"] and schema["required"] == []
    called = client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                                       "params": {"name": "ecb_outlook", "arguments": {}}}).json()
    assert "prediction" in called["result"]["content"][0]["text"]


def test_the_analyst_can_quote_kimi_s_probabilities_as_percentages():
    # El 09/12/2026 el verificador tachó «94 %» porque la herramienta solo daba «0.94», y el analista acabó citando
    # los mercados en vez de la predicción de Kimi.
    from core import verify
    prediction = DOCUMENT["prediction"]
    hike, confidence = prediction["probabilities_pct"]["hike"], prediction["confidence_pct"]
    answer = f"Kimi da un {hike:g} % a una subida, con una confianza del {confidence:g} %."
    assert verify.unsupported_numbers(answer, [tools.run("ecb_outlook", {})]) == []


def test_the_essentials_carry_the_data_kimi_used_compact_and_with_their_sources():
    # El analista tiene que poder explicar la predicción con Taylor, paro, inflación, swaps y forwards sin pedir
    # cada sección: van compactos (valor, unidad y periodo) y la fuente, una vez por sección.
    data = call()["data"]
    assert data["unemployment"]["latest_month"]["value"] == DOCUMENT["unemployment"]["latest_month"]["value"]
    assert data["unemployment"]["latest_month"]["period"] == DOCUMENT["unemployment"]["latest_month"]["period"]
    assert [b["rate_central_pct"] for b in data["taylor"]["bands"]] == \
        [b["rate_central_pct"] for b in DOCUMENT["taylor"]["bands"]]
    assert [t["implied_inflation"]["value"] for t in data["inflation_swaps"]["tenors"]] == \
        [t["implied_inflation"]["value"] for t in DOCUMENT["inflation_swaps"]["tenors"]]
    assert data["ois_curve"]["forwards"][0]["forward_rate_pct"] == DOCUMENT["ois_curve"]["forwards"][0]["forward_rate_pct"]
    assert "url" not in json.dumps(data)                                   # las URLs, en section=sources
    assert data["sources"]["unemployment"] == ["Eurostat, une_rt_m"] and data["sources"]["taylor"]


def test_the_analyst_can_quote_the_compact_data():
    from core import verify
    band = DOCUMENT["taylor"]["bands"][2]
    unemployment = DOCUMENT["unemployment"]["latest_month"]["value"]
    answer = f"La regla de Taylor con la subyacente da un {band['rate_central_pct']:g} % y el paro está en el {unemployment:g} %."
    assert verify.unsupported_numbers(answer, [tools.run("ecb_outlook", {})]) == []
