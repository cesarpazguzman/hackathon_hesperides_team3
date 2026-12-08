"""Tests de scripts/evaluate.py (C): el resumen separa modelo y mensajes, y la tabla aguanta resultados viejos."""

import json

from scripts import evaluate


def row(**changes):
    base = {"correct": True, "verified": True, "incomplete": False, "tokens": 100, "seconds": 4.0,
            "model_seconds": 3.0, "transport_seconds": 0.5, "model": "m"}
    return base | changes


def test_summary_averages_model_and_transport_time():
    summary = evaluate.summarize([row(), row(model_seconds=5.0, transport_seconds=0.3, correct=False)])
    assert summary["correct"] == "1/2"
    assert summary["avg_model_seconds"] == 4.0 and summary["avg_transport_seconds"] == 0.4


def test_compare_shows_a_dash_for_metrics_an_old_result_did_not_have(tmp_path, monkeypatch):
    monkeypatch.setattr(evaluate, "RESULTS", tmp_path)
    (tmp_path / "old.json").write_text(json.dumps({"summary": {"questions": 15}}))
    (tmp_path / "new.json").write_text(json.dumps({"summary": {"questions": 15, "avg_transport_seconds": 0.4}}))
    table = evaluate.compare("old", "new")
    assert "| avg_transport_seconds | — | 0.4 |" in table
