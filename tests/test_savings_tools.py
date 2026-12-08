"""Tests de la parte A: los datos del panel y las herramientas net_return y real_return (forma: el contrato de
docs/decisiones.md; cuentas: «Convenciones del problema»).

Los valores esperados están calculados a mano (o en Excel), NO con las mismas funciones: si un test usara la función
que prueba para sacar el resultado esperado, no cazaría un error de fórmula.
"""

import json

import pytest

from core import tools, verify


def call(name, **arguments):
    return json.loads(tools.run(name, arguments))


# ---------- la forma (el contrato con B y C) ----------

@pytest.mark.parametrize("key", ["treasury_bill_12m", "deposit_12m", "cpi_yoy"])
def test_panel_has_the_agreed_metrics_with_date_and_source(key):
    metric = call("get_metric", key=key)
    assert {"key", "name", "value", "unit", "date", "source", "url"} <= set(metric)
    assert metric["value"] > 0.1  # en porcentaje, no en fracción


def test_net_return_has_the_agreed_keys():
    assert {"amount", "annual_rate_pct", "days", "gross", "tax", "net", "net_pct", "unit"} <= set(
        call("net_return", amount=10000, annual_rate_pct=2))


def test_real_return_has_the_agreed_keys():
    assert {"net_pct", "inflation_pct", "real_pct", "formula"} <= set(call("real_return", net_pct=2,
                                                                            inflation_pct=3))


def test_get_rate_is_gone_because_data_comes_from_get_metric():
    assert "get_rate" not in tools.TOOLS


# ---------- las cuentas, contra casos hechos a mano ----------

def test_term_deposit_at_2_percent_for_a_year():
    # 10.000 € al 2 % a 365 días, base 365: bruto 200 €; IRPF 19 % = 38 €; neto 162 € (1,62 %).
    r = call("net_return", amount=10000, annual_rate_pct=2)
    assert (r["gross"], r["tax"], r["net"], r["net_pct"], r["unit"]) == (200, 38, 162, 1.62, "EUR")


def test_treasury_bill_with_base_360_equals_the_discount():
    # Subasta del 1-12-2026: 10 letras a 96,932 % = 9.693,20 € pagados, al 3,071 % y 371 días, base 360:
    # bruto = 9.693,20 · 0,03071 · 371 / 360 = 306,77 € (el descuento es 306,80; la diferencia es el redondeo del
    # precio a 3 decimales). IRPF 19 % = 58,29 €; neto 248,48 € (2,56 %).
    r = call("net_return", amount=9693.20, annual_rate_pct=3.071, days=371, day_count=360)
    assert (r["gross"], r["tax"], r["net"], r["net_pct"]) == (306.77, 58.29, 248.48, 2.56)


def test_base_365_earns_less_than_base_360():
    # Mismo tipo y días: con base 365 se gana menos (200 · 360 / 365 = 197,26 €).
    assert call("net_return", amount=10000, annual_rate_pct=2, days=360, day_count=365)["gross"] == 197.26


def test_real_return_uses_exact_fisher_not_subtraction():
    # (1,02 / 1,03 − 1) · 100 = −0,97 %  (la resta daría −1,00 %)
    assert call("real_return", net_pct=2, inflation_pct=3)["real_pct"] == -0.97


# ---------- los errores que el modelo comete y la herramienta le devuelve como texto ----------

def test_rate_passed_as_fraction_is_rejected():
    assert "fracción" in call("net_return", amount=10000, annual_rate_pct=0.02)["error"]


def test_unknown_day_count_is_rejected():
    assert "error" in call("net_return", amount=10000, annual_rate_pct=2, day_count=366)


# ---------- que la verificación de cifras no tumbe respuestas buenas ----------

def test_spanish_thousands_separator_is_not_a_decimal():
    # «10.000 €» en una respuesta son diez mil euros, no 10. En el JSON de las herramientas, «3.071» es 3,071.
    assert verify.extract_numbers("Cobras 10.000 € y 1.234.567,8 €", spanish=True) == ["10000", "1234567,8"]
    assert verify.extract_numbers('{"rate_pct": 3.071}') == ["3,071"]


def test_evaluation_counts_euros_with_thousands_separator_as_correct():
    from scripts.evaluate import is_correct
    assert is_correct("Al vencimiento cobras 10.162 €", 10162, 0.01)


def test_answer_built_from_tool_output_passes_verification():
    # Lo que el modelo suele repetir (el 19 %, los días) tiene que salir de una herramienta.
    outputs = [tools.run("net_return", {"amount": 10000, "annual_rate_pct": 2})]
    answer = "Con 10.000 € al 2 % ganas 200 € brutos en 365 días; Hacienda se lleva el 19 % (38 €) y te quedan 162 €."
    assert verify.unsupported_numbers(answer, ["¿Dónde dejo 10.000 € a 12 meses?", *outputs]) == []
