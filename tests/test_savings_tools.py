"""Tests de las herramientas del problema (parte A): get_rate, net_return y real_return.

Los valores esperados están calculados a mano (o en Excel), NO con las mismas funciones: si un test usara la función
que prueba para sacar el resultado esperado, no cazaría un error de fórmula. Convenciones en docs/decisiones.md.
"""

import json

import pytest

from core import tools, verify


def call(name, **arguments):
    return json.loads(tools.run(name, arguments))


# ---------- la forma (el contrato con B y C) ----------

@pytest.mark.parametrize("product", ["treasury_bill_12m", "term_deposit_1y", "current_account"])
def test_get_rate_returns_rate_with_date_and_source(product):
    rate = call("get_rate", product=product)
    assert {"product", "rate_pct", "rate_type", "days", "data_date", "published", "source", "source_url"} <= set(rate)
    assert rate["rate_pct"] > 0.1  # en porcentaje, no en fracción


def test_get_rate_rejects_unknown_product():
    assert "error" in call("get_rate", product="bitcoin")


def test_net_return_has_the_agreed_keys():
    result = call("net_return", amount_eur=10000, product="term_deposit_1y")
    assert {"paid_eur", "gross_eur", "withholding_eur", "tax_eur", "tax_rate_pct", "net_eur", "net_pct",
            "annual_net_pct", "cash_at_maturity_eur", "days", "rate_source", "assumptions"} <= set(result)


# ---------- las cuentas, contra casos hechos a mano ----------

def test_treasury_bill_is_bought_at_a_discount_and_has_no_withholding():
    # 10.000 € de nominal al 3,071 % a 371 días: precio = 100 / (1 + 0,03071 · 371 / 360) = 96,932 % (3 decimales)
    # pagado 9.693,20 €; bruto 306,80 €; IRPF 19 % = 58,29 €; neto 248,51 €; al vencimiento se cobran 10.000 €.
    r = call("net_return", amount_eur=10000, product="treasury_bill_12m", rate_pct=3.071, days=371)
    assert r["price_pct"] == 96.932
    assert r["paid_eur"] == 9693.2
    assert r["gross_eur"] == 306.8
    assert r["withholding_eur"] == 0
    assert r["tax_eur"] == 58.29
    assert r["net_eur"] == 248.51
    assert r["cash_at_maturity_eur"] == 10000


def test_term_deposit_withholds_19_percent():
    # 10.000 € al 2 % a 365 días: bruto 200 €; retención 38 €; neto 162 €; al vencimiento 10.162 €.
    r = call("net_return", amount_eur=10000, product="term_deposit_1y", rate_pct=2)
    assert (r["gross_eur"], r["withholding_eur"], r["tax_eur"], r["net_eur"]) == (200, 38, 38, 162)
    assert r["cash_at_maturity_eur"] == 10162
    assert r["annual_net_pct"] == 1.62


def test_savings_tax_uses_the_brackets():
    # 10.000 € de rendimiento: 6.000 · 19 % + 4.000 · 21 % = 1.140 + 840 = 1.980 €
    assert tools.savings_tax(10000) == 1980
    assert tools.savings_tax(300) == 57


def test_real_return_uses_exact_fisher_not_subtraction():
    # (1,02 / 1,03 − 1) · 100 = −0,97 %  (la resta daría −1,00 %)
    assert call("real_return", net_pct=2, inflation_pct=3)["real_pct"] == -0.97


# ---------- los errores que el modelo comete y la herramienta le devuelve ----------

def test_rate_passed_as_fraction_is_rejected():
    assert "fracción" in call("net_return", amount_eur=10000, product="term_deposit_1y", rate_pct=0.02)["error"]


def test_treasury_bill_nominal_must_be_multiple_of_1000():
    assert "error" in call("net_return", amount_eur=10500, product="treasury_bill_12m")


def test_spanish_thousands_separator_is_not_a_decimal():
    # «10.000 €» en una respuesta son diez mil euros, no 10. En el JSON de las herramientas, «3.071» es 3,071.
    assert verify.extract_numbers("Cobras 10.000 € y 1.234.567,8 €", spanish=True) == ["10000", "1234567,8"]
    assert verify.extract_numbers('{"rate_pct": 3.071}') == ["3,071"]


def test_evaluation_counts_euros_with_thousands_separator_as_correct():
    from scripts.evaluate import is_correct
    assert is_correct("Al vencimiento cobras 10.162 €", 10162, 0.01)


def test_answer_built_from_tool_output_passes_verification():
    # Lo que el modelo suele repetir (19 %, 100.000 € del FGD, días) tiene que salir de una herramienta.
    outputs = [tools.run("net_return", {"amount_eur": 10000, "product": "term_deposit_1y", "rate_pct": 2}),
               tools.run("get_rate", {"product": "term_deposit_1y"})]
    answer = ("En el depósito ganas 200 € brutos a 365 días; el banco retiene el 19 % (38 €) y te quedan 162 €. "
              "Está cubierto por el Fondo de Garantía hasta 100.000 €.")
    assert verify.unsupported_numbers(answer, ["¿10.000 € a 1 año al 2 %?", *outputs]) == []
