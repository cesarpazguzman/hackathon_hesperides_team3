"""Las herramientas: lo que el LLM no sabe hacer solo (sesión 1: no calcula, no recuerda, no sabe qué día es).

Un único registro sirve a los dos lados del producto:
  - el bucle de `core/agent.py` se las ofrece al modelo con *function calling*;
  - `core/mcp_server.py` las publica con el protocolo MCP en /mcp para que cualquier agente las use.

Añadir una herramienta = una función con el decorador `@tool`. Nada más.
Las tres de abajo son genéricas y valen para cualquier enunciado; las del problema se añaden al leerlo.
"""

from __future__ import annotations

import ast
import json
import operator
from datetime import date
from pathlib import Path
from typing import Callable

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

TOOLS: dict[str, dict] = {}


def tool(description: str, parameters: dict[str, dict] | None = None, required: list[str] | None = None):
    """Registra una función como herramienta, con su esquema JSON (el mismo para function calling y para MCP)."""
    def register(function: Callable) -> Callable:
        TOOLS[function.__name__] = {
            "name": function.__name__,
            "description": description,
            "schema": {"type": "object", "properties": parameters or {},
                       "required": required if required is not None else list(parameters or {})},
            "function": function,
        }
        return function
    return register


def run(name: str, arguments: dict) -> str:
    """Ejecuta una herramienta y devuelve SIEMPRE texto (JSON). Los errores también son texto: el modelo los ve."""
    if name not in TOOLS:
        return json.dumps({"error": f"No existe la herramienta {name!r}. Hay: {', '.join(TOOLS)}"})
    try:
        result = TOOLS[name]["function"](**arguments)
    except Exception as e:  # noqa: BLE001 - el error vuelve al modelo para que corrija
        return json.dumps({"error": f"{type(e).__name__}: {e}"}, ensure_ascii=False)
    return json.dumps(result, ensure_ascii=False, default=str)


def as_openai() -> list[dict]:
    """El registro en el formato `tools` de la API de OpenAI (Groq y Gemini lo aceptan)."""
    return [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                              "parameters": t["schema"]}} for t in TOOLS.values()]


def as_mcp() -> list[dict]:
    """El registro en el formato de `tools/list` de MCP."""
    return [{"name": t["name"], "description": t["description"], "inputSchema": t["schema"]}
            for t in TOOLS.values()]


# ---------- herramientas genéricas ----------

@tool("La fecha de hoy (AAAA-MM-DD). El modelo no sabe qué día es: pregúntalo aquí.")
def today() -> dict:
    return {"today": date.today().isoformat()}


OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
             ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos, ast.Mod: operator.mod}


def _evaluate(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](_evaluate(node.left), _evaluate(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](_evaluate(node.operand))
    raise ValueError("Solo números y + - * / ** % y paréntesis.")


@tool("Calcula una expresión aritmética exacta, p. ej. '(105.2 - 98.7) / 98.7 * 100'. Úsala para TODA cuenta.",
      {"expression": {"type": "string", "description": "Expresión con números, + - * / ** % y paréntesis"}})
def calculate(expression: str) -> dict:
    value = _evaluate(ast.parse(expression, mode="eval").body)
    return {"expression": expression, "result": round(value, 6)}


@tool("Lee un dato ya calculado por Python (data/panel.json). Sin 'key' devuelve la lista de claves.",
      {"key": {"type": "string", "description": "Nombre del dato; vacío para listar"}}, required=[])
def get_metric(key: str = "") -> dict:
    panel = json.loads((DATA_DIR / "panel.json").read_text(encoding="utf-8"))
    metrics = {m["key"]: m for m in panel.get("metrics", [])}
    if not key:
        return {"keys": list(metrics)}
    if key not in metrics:
        return {"error": f"No hay {key!r}. Hay: {', '.join(metrics)}"}
    return metrics[key]


# ---------- herramientas del problema: ¿dónde dejo mis ahorros a 12 meses? (parte A) ----------
# Convenciones en docs/decisiones.md. Tipos SIEMPRE en porcentaje (3.071 = 3,071 %).
# Los datos salen de data/panel.json (claves "rates" e "inflation", las escribe scripts/precompute.py). Mientras no
# estén, se usan los valores de mentira de abajo, marcados como «pendiente»: la forma es la definitiva, los números no.

PRODUCTS = ("treasury_bill_12m", "term_deposit_1y", "current_account")
DEPOSIT_GUARANTEE_EUR = 100_000      # Fondo de Garantía de Depósitos, por titular y entidad
WITHHOLDING_PCT = 19                 # retención a cuenta en depósitos y cuentas; las Letras no llevan
# Escala del IRPF del ahorro: (hasta, tipo %). Pendiente de confirmar el último tramo en la Agencia Tributaria.
SAVINGS_TAX_BRACKETS = [(6_000, 19), (50_000, 21), (200_000, 23), (300_000, 27), (float("inf"), 30)]

PENDING = {"data_date": "pendiente", "published": "pendiente", "source": "pendiente (dato de mentira)",
           "source_url": ""}
PLACEHOLDER = {
    "rates": {
        "treasury_bill_12m": {"rate_pct": 2.5, "rate_type": "tipo medio de subasta, interés simple base 360",
                              "days": 364, "price_pct": None, **PENDING},
        "term_deposit_1y": {"rate_pct": 2.0, "rate_type": "tipo efectivo medio de depósitos nuevos de hogares "
                            "hasta 1 año", "days": 365, **PENDING},
        "current_account": {"rate_pct": 0.5, "rate_type": "tipo efectivo medio de depósitos a la vista de hogares",
                            "days": 365, **PENDING},
    },
    "inflation": {"inflation_pct": 2.5, **PENDING},
}


def _data() -> dict:
    """Los datos del problema: los de data/panel.json si ya están; si no, los de mentira."""
    panel = json.loads((DATA_DIR / "panel.json").read_text(encoding="utf-8"))
    return {"rates": panel.get("rates") or PLACEHOLDER["rates"],
            "inflation": panel.get("inflation") or PLACEHOLDER["inflation"]}


def _check_rate(rate_pct: float) -> None:
    if 0 < rate_pct < 0.1:
        raise ValueError(f"rate_pct={rate_pct} parece una fracción. Pásalo en porcentaje: 3.071 es un 3,071 %.")


def savings_tax(gross_eur: float) -> float:
    """Cuota del IRPF del ahorro sobre `gross_eur`, por tramos (simplificación: es el único rendimiento del año)."""
    tax, lower = 0.0, 0.0
    for upper, pct in SAVINGS_TAX_BRACKETS:
        if gross_eur > lower:
            tax += (min(gross_eur, upper) - lower) * pct / 100
        lower = upper
    return round(tax, 2)


@tool("El tipo de hoy de una opción de ahorro, con su fecha y su fuente. product: treasury_bill_12m (Letras del "
      "Tesoro a 12 meses), term_deposit_1y (depósito a 1 año) o current_account (cuenta). rate_pct va en porcentaje.",
      {"product": {"type": "string", "enum": list(PRODUCTS)}})
def get_rate(product: str) -> dict:
    if product not in PRODUCTS:
        raise ValueError(f"product debe ser uno de {', '.join(PRODUCTS)}")
    rate = {"product": product, **_data()["rates"][product]}
    if product != "treasury_bill_12m":
        rate["guarantee_eur"] = DEPOSIT_GUARANTEE_EUR
    return rate


@tool("Cuánto se gana con una opción de ahorro, en euros: lo que se paga, bruto, retención, impuesto, neto y lo que "
      "se cobra al vencimiento. Sin rate_pct usa el tipo oficial de get_rate; con rate_pct (en porcentaje, p. ej. "
      "2.75) usa el que da el usuario. En Letras, amount_eur es el nominal, en múltiplos de 1.000.",
      {"amount_eur": {"type": "number", "description": "Importe en euros (en Letras, el nominal)"},
       "product": {"type": "string", "enum": list(PRODUCTS)},
       "rate_pct": {"type": "number", "description": "Tipo anual en porcentaje. Opcional"},
       "days": {"type": "integer", "description": "Días hasta el vencimiento. Opcional"}},
      required=["amount_eur", "product"])
def net_return(amount_eur: float, product: str, rate_pct: float | None = None, days: int | None = None) -> dict:
    official = get_rate(product)
    if amount_eur <= 0:
        raise ValueError("amount_eur tiene que ser mayor que 0")
    rate = official["rate_pct"] if rate_pct is None else rate_pct
    _check_rate(rate)
    days = days or official["days"]
    assumptions = ["El rendimiento se trata como el único del ahorro en el año (IRPF del ahorro: 19 % hasta "
                   "6.000 €)."]

    if product == "treasury_bill_12m":
        if amount_eur % 1000:
            raise ValueError("En Letras, amount_eur es el nominal y va en múltiplos de 1.000 €")
        if rate_pct is None and official.get("price_pct"):
            price_pct = official["price_pct"]          # el precio medio publicado manda
        else:
            price_pct = round(100 / (1 + rate / 100 * days / 360), 3)
            assumptions.append("Precio calculado con interés simple base 360 a partir del tipo.")
        paid = round(amount_eur * price_pct / 100, 2)
        gross = round(amount_eur - paid, 2)
        withholding = 0.0
        cash_at_maturity = round(amount_eur, 2)
        assumptions.append("Las Letras no llevan retención: el impuesto se paga en la declaración del año en que "
                           "vencen.")
    else:
        price_pct = None
        paid = round(amount_eur, 2)
        gross = round(amount_eur * rate / 100 * days / 365, 2)
        withholding = round(gross * WITHHOLDING_PCT / 100, 2)
        cash_at_maturity = round(paid + gross - withholding, 2)
        assumptions.append(f"El banco retiene un {WITHHOLDING_PCT} % al pagar los intereses, a cuenta del IRPF.")

    tax = savings_tax(gross)
    net = round(gross - tax, 2)
    return {"product": product, "amount_eur": amount_eur, "rate_pct": rate, "days": days, "price_pct": price_pct,
            "paid_eur": paid, "gross_eur": gross, "withholding_eur": withholding, "tax_eur": tax,
            "tax_rate_pct": round(tax / gross * 100, 2) if gross else 0, "net_eur": net,
            "net_pct": round(net / paid * 100, 2),
            "annual_net_pct": round(((1 + net / paid) ** (365 / days) - 1) * 100, 2),
            "cash_at_maturity_eur": cash_at_maturity,
            "rate_source": official["source"] if rate_pct is None else "tipo dado por el usuario",
            "rate_date": official["data_date"] if rate_pct is None else None, "assumptions": assumptions}


@tool("Rentabilidad real: la neta anual descontada la inflación (Fisher exacta). Sin inflation_pct usa el último IPC "
      "interanual del INE. Todo en porcentaje.",
      {"net_pct": {"type": "number", "description": "Rentabilidad neta anual en porcentaje (annual_net_pct)"},
       "inflation_pct": {"type": "number", "description": "Inflación anual en porcentaje. Opcional"}},
      required=["net_pct"])
def real_return(net_pct: float, inflation_pct: float | None = None) -> dict:
    official = _data()["inflation"]
    inflation = official["inflation_pct"] if inflation_pct is None else inflation_pct
    real = ((1 + net_pct / 100) / (1 + inflation / 100) - 1) * 100
    return {"net_pct": net_pct, "inflation_pct": inflation, "real_pct": round(real, 2),
            "inflation_date": official["data_date"] if inflation_pct is None else None,
            "inflation_source": official["source"] if inflation_pct is None else "dada por el usuario",
            "source_url": official["source_url"] if inflation_pct is None else ""}
