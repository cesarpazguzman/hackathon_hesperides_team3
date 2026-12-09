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
# La forma es la del contrato de docs/decisiones.md; las convenciones, las de «Convenciones del problema».
# Los datos (Letras, depósitos, IPC) NO tienen herramienta propia: se leen con `get_metric` del panel.
# Tipos SIEMPRE en porcentaje: 3.071 es un 3,071 %.

def _check_rate(name: str, value: float) -> None:
    if 0 < abs(value) < 0.1:
        raise ValueError(f"{name}={value} parece una fracción. Pásalo en porcentaje: 3.071 es un 3,071 %.")


@tool("Cuánto se gana en euros con un importe a un tipo anual durante unos días: bruto, impuesto y neto. "
      "Interés simple. Letras del Tesoro: amount es lo que se paga, annual_rate_pct el tipo de la subasta y "
      "day_count 360. Depósito o cuenta: day_count 365. Tipos en porcentaje (3.071 = 3,071 %).",
      {"amount": {"type": "number", "description": "Euros que se invierten (en Letras, lo que se paga)"},
       "annual_rate_pct": {"type": "number", "description": "Tipo anual en porcentaje"},
       "days": {"type": "integer", "description": "Días hasta el vencimiento (por defecto 365)"},
       "tax_pct": {"type": "number", "description": "IRPF del ahorro en porcentaje (por defecto 19)"},
       "day_count": {"type": "integer", "description": "Base: 360 en Letras, 365 en depósitos (por defecto 365)"}},
      required=["amount", "annual_rate_pct"])
def net_return(amount: float, annual_rate_pct: float, days: int = 365, tax_pct: float = 19,
               day_count: int = 365) -> dict:
    if amount <= 0 or days <= 0:
        raise ValueError("amount y days tienen que ser mayores que 0")
    if day_count not in (360, 365):
        raise ValueError("day_count es 360 (Letras) o 365 (depósitos y cuentas)")
    _check_rate("annual_rate_pct", annual_rate_pct)
    gross = round(amount * annual_rate_pct / 100 * days / day_count, 2)
    tax = round(gross * tax_pct / 100, 2) if gross > 0 else 0.0   # con pérdidas no hay cuota
    net = round(gross - tax, 2)
    return {"amount": amount, "annual_rate_pct": annual_rate_pct, "days": days, "day_count": day_count,
            "tax_pct": tax_pct, "gross": gross, "tax": tax, "net": net, "net_pct": round(net / amount * 100, 2),
            "unit": "EUR"}


@tool("Rentabilidad real: la neta descontada la inflación, con la fórmula de Fisher exacta (no la resta). "
      "Los dos en porcentaje; la inflación sale de get_metric('cpi_yoy').",
      {"net_pct": {"type": "number", "description": "Rentabilidad neta en porcentaje (net_pct de net_return)"},
       "inflation_pct": {"type": "number", "description": "Inflación anual en porcentaje"}})
def real_return(net_pct: float, inflation_pct: float) -> dict:
    # Sin control de fracción aquí: una inflación del 0,05 % es posible.
    real = ((1 + net_pct / 100) / (1 + inflation_pct / 100) - 1) * 100
    return {"net_pct": net_pct, "inflation_pct": inflation_pct, "real_pct": round(real, 2),
            "formula": "(1 + net) / (1 + inflation) - 1"}


# ---------- el BCE (parte C, módulo core/ecb) ----------

@tool("El Banco Central Europeo hoy, precalculado una vez al día por Python. Sin 'section': lo esencial (tipo de "
      "depósito y €STR, próximas reuniones, la predicción de un modelo (Kimi) para la próxima reunión con sus razones, "
      "un resumen del último comunicado y de las actas, lo que descuentan los mercados de predicción y los datos en "
      "los que se basa: inflación, paro, PIB, regla de Taylor, swaps de inflación y forwards OIS). Con "
      "'section', una parte entera con enlaces y convenciones: ois_curve (curva OIS y tipos forward), inflation_swaps, inflation, "
      "unemployment, growth, taylor, prediction_markets, sources o notes. Úsala si la pregunta toca el BCE o hacia "
      "dónde pueden ir los tipos de interés.",
      {"section": {"type": "string", "description": "Parte con detalle; vacío para lo esencial"}}, required=[])
def ecb_outlook(section: str = "") -> dict:
    path = DATA_DIR / "ecb" / "analyst.json"   # lo escribe scripts/precompute_ecb.py
    if not path.exists():
        return {"error": "No hay foto del BCE precalculada (falta data/ecb/analyst.json)."}
    from core.ecb.interface.analyst_view import tool_view
    return tool_view(json.loads(path.read_text(encoding="utf-8")), section)
