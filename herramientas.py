"""Las herramientas: lo que el LLM no sabe hacer solo (sesión 1: no calcula, no recuerda, no sabe qué día es).

Un único registro sirve a los dos lados del producto:
  - el bucle de `agente.py` se las ofrece al modelo con *function calling*;
  - `mcp.py` las publica con el protocolo MCP en /mcp para que cualquier agente (Claude Code, Codex...) las use.

Añadir una herramienta = una función con el decorador `@herramienta`. Nada más.
Las tres de abajo son genéricas y valen para cualquier enunciado; las del problema se añaden al leerlo.
"""

from __future__ import annotations

import ast
import json
import operator
from datetime import date
from pathlib import Path
from typing import Callable

AQUI = Path(__file__).resolve().parent
DATOS = AQUI / "datos"

HERRAMIENTAS: dict[str, dict] = {}


def herramienta(descripcion: str, parametros: dict[str, dict] | None = None, requeridos: list[str] | None = None):
    """Registra una función como herramienta, con su esquema JSON (el mismo para function calling y para MCP)."""
    def registrar(funcion: Callable) -> Callable:
        HERRAMIENTAS[funcion.__name__] = {
            "nombre": funcion.__name__,
            "descripcion": descripcion,
            "esquema": {"type": "object", "properties": parametros or {},
                        "required": requeridos if requeridos is not None else list(parametros or {})},
            "funcion": funcion,
        }
        return funcion
    return registrar


def ejecutar(nombre: str, argumentos: dict) -> str:
    """Ejecuta una herramienta y devuelve SIEMPRE texto (JSON). Los errores también son texto: el modelo los ve."""
    if nombre not in HERRAMIENTAS:
        return json.dumps({"error": f"No existe la herramienta {nombre!r}. Hay: {', '.join(HERRAMIENTAS)}"})
    try:
        resultado = HERRAMIENTAS[nombre]["funcion"](**argumentos)
    except Exception as e:  # noqa: BLE001 - el error vuelve al modelo para que corrija
        return json.dumps({"error": f"{type(e).__name__}: {e}"}, ensure_ascii=False)
    return json.dumps(resultado, ensure_ascii=False, default=str)


def para_openai() -> list[dict]:
    """El registro en el formato `tools` de la API de OpenAI (Groq y Gemini lo aceptan)."""
    return [{"type": "function", "function": {"name": h["nombre"], "description": h["descripcion"],
                                              "parameters": h["esquema"]}} for h in HERRAMIENTAS.values()]


def para_mcp() -> list[dict]:
    """El registro en el formato de `tools/list` de MCP."""
    return [{"name": h["nombre"], "description": h["descripcion"], "inputSchema": h["esquema"]}
            for h in HERRAMIENTAS.values()]


# ---------- herramientas genéricas ----------

@herramienta("La fecha de hoy (AAAA-MM-DD). El modelo no sabe qué día es: pregúntalo aquí.")
def hoy() -> dict:
    return {"hoy": date.today().isoformat()}


OPERACIONES = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
               ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos, ast.Mod: operator.mod}


def _evaluar(nodo: ast.AST) -> float:
    if isinstance(nodo, ast.Constant) and isinstance(nodo.value, (int, float)):
        return nodo.value
    if isinstance(nodo, ast.BinOp) and type(nodo.op) in OPERACIONES:
        return OPERACIONES[type(nodo.op)](_evaluar(nodo.left), _evaluar(nodo.right))
    if isinstance(nodo, ast.UnaryOp) and type(nodo.op) in OPERACIONES:
        return OPERACIONES[type(nodo.op)](_evaluar(nodo.operand))
    raise ValueError("Solo números y + - * / ** % y paréntesis.")


@herramienta("Calcula una expresión aritmética exacta, p. ej. '(105.2 - 98.7) / 98.7 * 100'. Úsala para TODA cuenta.",
             {"expresion": {"type": "string", "description": "Expresión con números, + - * / ** % y paréntesis"}})
def calcular(expresion: str) -> dict:
    valor = _evaluar(ast.parse(expresion, mode="eval").body)
    return {"expresion": expresion, "resultado": round(valor, 6)}


@herramienta("Lee un dato ya calculado por Python (datos/panel.json). Sin 'clave' devuelve la lista de claves.",
             {"clave": {"type": "string", "description": "Nombre del dato; vacío para listar"}}, requeridos=[])
def dato(clave: str = "") -> dict:
    panel = json.loads((DATOS / "panel.json").read_text(encoding="utf-8"))
    cifras = {c["clave"]: c for c in panel.get("cifras", [])}
    if not clave:
        return {"claves": list(cifras)}
    if clave not in cifras:
        return {"error": f"No hay {clave!r}. Hay: {', '.join(cifras)}"}
    return cifras[clave]
