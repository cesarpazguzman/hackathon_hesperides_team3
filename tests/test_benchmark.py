"""Tests de scripts/benchmark.py (C): las cuentas y que los mensajes que manda los acepta nuestro servidor. Sin red."""

import json

import pytest
from fastapi.testclient import TestClient

from app import app
from scripts import benchmark

client = TestClient(app)


def test_percentile_is_nearest_rank():
    values = [0.1 * i for i in range(1, 21)]          # 0,1 ... 2,0
    assert benchmark.percentile(values, 50) == pytest.approx(1.0)   # el 10.º de 20
    assert benchmark.percentile(values, 95) == pytest.approx(1.9)   # el 19.º de 20
    assert benchmark.percentile([0.3], 95) == 0.3


def test_measure_skips_the_warmup_and_counts_messages_per_second():
    # Reloj de mentira: el calentamiento tarda 1 s y cada mensaje después, 0,1 s.
    ticks = iter([0.0, 1.0, 1.0, 1.0, 1.1, 1.1, 1.2, 1.2, 1.3, 1.3, 1.4, 1.4])
    result = benchmark.measure(lambda: None, 4, clock=lambda: next(ticks))
    assert result["n"] == 4 and result["first_ms"] == 1000.0
    assert result["p50_ms"] == pytest.approx(100.0) and result["messages_per_second"] == pytest.approx(10.0)


@pytest.mark.parametrize("name", list(benchmark.MESSAGES))
def test_our_server_accepts_every_benchmark_message(name, monkeypatch):
    monkeypatch.setenv("A2A_TOKEN", "t")
    path, body = benchmark.MESSAGES[name]
    response = client.post(path, json=body, headers=benchmark.headers_for(path))
    benchmark.check(path, response.status_code, response.content)   # no lanza: el mensaje llegó de verdad


def test_a_fast_error_is_not_measured_as_a_message():
    with pytest.raises(RuntimeError):
        benchmark.check("/a2a", 401, b'{"error": "Falta el token"}')
    with pytest.raises(RuntimeError):
        benchmark.check("/mcp", 200, json.dumps({"jsonrpc": "2.0", "id": 1, "error": {"code": -32601}}).encode())
