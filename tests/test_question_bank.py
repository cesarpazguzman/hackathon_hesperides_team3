"""El banco de preguntas de evaluation/questions.json (parte A), congelado para la tabla de antes y después.

Las respuestas esperadas están calculadas a mano (ver «note» de cada pregunta). Aquí se comprueba:
  1. que el banco tiene la forma que espera scripts/evaluate.py;
  2. que el camino del agente (datos del panel + net_return + real_return) llega a cada respuesta. Si no llega, o la
     pregunta está mal o la herramienta: cualquiera de los dos estropearía la medición.
"""

import json
from pathlib import Path

import pytest

from core import tools

BANK = json.loads((Path(__file__).resolve().parent.parent / "evaluation" / "questions.json").read_text(
    encoding="utf-8"))
QUESTIONS = {q["id"]: q for q in BANK}


def metric(key):
    return json.loads(tools.run("get_metric", {"key": key}))


def net(**arguments):
    return json.loads(tools.run("net_return", arguments))


def test_bank_shape():
    assert len(BANK) == 15 and len(QUESTIONS) == 15
    assert all(q["question"] and q["note"] and "expected" in q for q in BANK)
    # Al menos una donde lo correcto es decir «no se puede saber».
    assert any(q["expected"] is None for q in BANK)
    # evaluate.py no lee el signo menos: ninguna respuesta esperada puede ser negativa.
    assert all(q["expected"] is None or q["expected"] >= 0 for q in BANK)


def close(qid, value):
    q = QUESTIONS[qid]
    assert abs(value - q["expected"]) <= q.get("tolerance", 0.01), f"{qid}: {value} frente a {q['expected']}"


def test_panel_answers_the_data_questions():
    bill = metric("treasury_bill_12m")
    close("q01", bill["value"])
    close("q02", bill["days"])
    close("q03", bill["tae_pct"])
    close("q04", metric("cpi_yoy")["value"])
    close("q05", metric("deposit_12m")["value"])


@pytest.mark.parametrize("qid, arguments, field", [
    ("q06", {"amount": 10000, "annual_rate_pct": 2.39}, "gross"),
    ("q07", {"amount": 10000, "annual_rate_pct": 2.39}, "net"),
    ("q08", {"amount": 10000, "annual_rate_pct": 0.17}, "net"),
    ("q10", {"amount": 9693.10, "annual_rate_pct": 3.071, "days": 371, "day_count": 360}, "gross"),
    ("q11", {"amount": 9693.10, "annual_rate_pct": 3.071, "days": 371, "day_count": 360}, "net"),
    ("q12", {"amount": 10000, "annual_rate_pct": 2.75}, "tax"),
    ("q13", {"amount": 20000, "annual_rate_pct": 2.39, "days": 182}, "gross"),
])
def test_tools_reach_the_expected_answer(qid, arguments, field):
    close(qid, net(**arguments)[field])


def test_price_paid_for_ten_bills():
    close("q09", 10 * 1000 * metric("treasury_bill_12m")["price_pct"] / 100)


def test_purchasing_power_lost_with_the_average_deposit():
    deposit = net(amount=10000, annual_rate_pct=metric("deposit_12m")["value"])
    real = json.loads(tools.run("real_return", {"net_pct": deposit["net_pct"],
                                                "inflation_pct": metric("cpi_yoy")["value"]}))
    close("q14", -real["real_pct"])
