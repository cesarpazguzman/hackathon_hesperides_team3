"""La herramienta `ecb_outlook` (C): lee data/ecb/analyst.json y llega al analista por MCP. Sin red ni tokens."""

import json

from fastapi.testclient import TestClient

from app import app
from core import tools

client = TestClient(app)


def test_ecb_outlook_reads_the_precomputed_document(tmp_path, monkeypatch):
    (tmp_path / "ecb").mkdir()
    (tmp_path / "ecb" / "analyst.json").write_text(json.dumps({"prediction": {"direction": "hike"}}))
    monkeypatch.setattr(tools, "DATA_DIR", tmp_path)
    assert json.loads(tools.run("ecb_outlook", {}))["prediction"]["direction"] == "hike"


def test_without_the_document_the_model_gets_an_error_it_can_read(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "DATA_DIR", tmp_path)
    assert "analyst.json" in json.loads(tools.run("ecb_outlook", {}))["error"]


def test_ecb_outlook_is_published_over_mcp():
    listed = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).json()
    assert "ecb_outlook" in [t["name"] for t in listed["result"]["tools"]]
    called = client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                                       "params": {"name": "ecb_outlook", "arguments": {}}}).json()
    assert "result" in called and not called["result"].get("isError")
