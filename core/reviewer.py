"""El revisor: el segundo agente, el que revisa al analista antes de que la respuesta llegue al usuario.

Solo ve lo que le llega por A2A (`core/a2a_server.py`): la pregunta, la respuesta propuesta y las pruebas (cada
herramienta que usó el analista, con sus argumentos y su salida). Nunca el contexto del analista.

Revisa en dos capas:
  1. Código (`check_numbers`): cada cifra de la respuesta tiene que salir de la pregunta o de las pruebas. Siempre.
  2. Un LLM (`judge`), con OTRO modelo que el analista (REVIEWER_PROVIDER, por defecto Gemini) para no compartir
     sus sesgos: lo que el código no ve. Bruto o neto, nominal o TAE, nominal o real, fecha y fuente, si contesta a
     la pregunta. Puede recalcular con las mismas herramientas, por MCP.
Si el LLM no contesta o no devuelve un JSON válido, queda la revisión del código y se dice en `checked_by`.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from typing import Callable

from core import llm, mcp_client, verify

MAX_STEPS = 4  # vueltas del revisor: alguna herramienta y el veredicto

REVIEWER_PROMPT = """Eres el revisor financiero. Otro agente, el analista, ha preparado una respuesta para un usuario y tú decides si puede salir.
Recibes la pregunta, la respuesta y las pruebas: las herramientas que usó el analista, con sus argumentos y su salida. No ves nada más.
Comprueba:
- Que la respuesta contesta a la pregunta.
- Que cada cifra corresponde a lo que dicen las pruebas y no mezcla conceptos: bruto con neto, tipo nominal con TAE, rentabilidad nominal con real (después de inflación).
- Que cada cifra lleva su unidad y, si es un dato de mercado, su fecha y su fuente.
- Que no da consejos personalizados ni predicciones: compara las opciones, la decisión es del usuario.
Errores típicos de este problema (convenciones del equipo):
- La retención no es el impuesto: es un pago a cuenta. Las Letras del Tesoro no llevan retención, pero tributan igual.
- En Letras se paga menos hoy (el precio) y se cobra el nominal al vencimiento. En net_return, amount es lo que se paga y day_count es 360: así el bruto es exactamente el descuento. Con base 365 en Letras, el bruto sale mal.
- Con la inflación por encima del tipo neto, la rentabilidad real es negativa: decir «ganas dinero» en términos reales es un error.
- La rentabilidad real se calcula con (1 + neto) / (1 + inflación) - 1, no restando la inflación.
- Los tipos oficiales son medias (tipo medio de subasta, tipo medio de depósitos nuevos), no la mejor oferta del mercado.
Si dudas de una cuenta, recalcúlala con las herramientas. No inventes objeciones: si está bien, apruébala.
Contesta SOLO con un JSON, sin nada más:
{"verdict": "approved" o "objections", "objections": [{"claim": "lo que dice la respuesta", "reason": "por qué está mal, en una frase"}]}"""


def _as_text(value) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def check_numbers(proposal: dict) -> dict:
    """{verdict, objections}: una objeción por cada cifra de la respuesta que no sale ni de la pregunta ni de las pruebas."""
    sources = [str(proposal.get("question", ""))]
    for item in proposal.get("evidence") or []:
        sources.append(_as_text(item.get("output", "")) if isinstance(item, dict) else _as_text(item))
    unsupported = verify.unsupported_numbers(str(proposal.get("answer", "")), sources)
    objections = [{"claim": number, "reason": "Esta cifra no sale de ninguna herramienta"} for number in unsupported]
    return {"verdict": "objections" if objections else "approved", "objections": objections}


def parse_verdict(text: str) -> list[dict] | None:
    """Las objeciones del JSON que escribe el modelo, o None si no hay un JSON válido."""
    match = re.search(r"\{.*\}", text or "", re.DOTALL)
    try:
        data = json.loads(match.group(0)) if match else None
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or data.get("verdict") not in ("approved", "objections"):
        return None
    objections = [{"claim": str(o.get("claim", "")), "reason": str(o.get("reason", ""))}
                  for o in data.get("objections") or [] if isinstance(o, dict)]
    return [] if data["verdict"] == "approved" else objections


def judge(proposal: dict, chat: Callable) -> dict:
    """La revisión del LLM. {"objections" (None si no hay veredicto válido), "model", "model_seconds", "tokens"}."""
    listed = mcp_client.list_tools()
    spent = {"model_seconds": 0.0, "tokens": {"input": 0, "output": 0}}
    messages = [{"role": "system", "content": REVIEWER_PROMPT},
                {"role": "user", "content": json.dumps(proposal, ensure_ascii=False)}]
    model = None
    for _ in range(MAX_STEPS):
        started = time.perf_counter()
        turn = chat(messages, listed["tools"])
        spent["model_seconds"] += time.perf_counter() - started
        spent["tokens"]["input"] += turn.get("input_tokens", 0)
        spent["tokens"]["output"] += turn.get("output_tokens", 0)
        model = turn["model"]
        message = turn["message"]
        tool_calls = message.get("tool_calls") or []
        if not tool_calls:
            return {"objections": parse_verdict(message.get("content") or ""), "model": model, **spent}
        # Igual que en el analista: las tool_calls se reenvían tal cual (thought_signature de Gemini).
        messages.append({"role": "assistant", "content": message.get("content") or "", "tool_calls": tool_calls})
        for tool_call in tool_calls:
            try:
                arguments = json.loads(tool_call["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                arguments = {}
            output = mcp_client.call_tool(tool_call["function"]["name"], arguments)["output"]
            messages.append({"role": "tool", "tool_call_id": tool_call.get("id", ""), "content": output})
    return {"objections": None, "model": model, **spent}


def default_chat() -> Callable | None:
    """El chat del revisor, empezando por REVIEWER_PROVIDER. None si no hay ninguna clave (solo revisa el código)."""
    if not llm.available_providers():
        return None
    # Un solo proveedor por revisión (el revisor también llama a herramientas: no se puede cambiar a medias). Si
    # falla, review() se queda con la revisión del código y lo dice en checked_by.
    return llm.pinned(llm.available_providers(os.environ.get("REVIEWER_PROVIDER", "gemini"))[0])


def review(proposal: dict, chat: Callable | None = None) -> dict:
    """Lo que hace el revisor al recibir una propuesta: {verdict, objections, checked_by, model, model_seconds,
    tokens}. `model_seconds` deja separar, al otro lado de A2A, lo que tarda el modelo de lo que tarda el mensaje."""
    numbers = check_numbers(proposal)
    chat = chat or default_chat()
    judged = {"objections": None, "model": None, "model_seconds": 0.0, "tokens": {"input": 0, "output": 0}}
    if chat:
        try:
            judged = judge(proposal, chat)
        except RuntimeError as e:
            print(f"[reviewer] el LLM no contesta, solo revisa el código: {e}", file=sys.stderr, flush=True)
        if judged["objections"] is None:
            print("[reviewer] sin veredicto válido del LLM, solo revisa el código", file=sys.stderr, flush=True)
    objections = numbers["objections"] + (judged["objections"] or [])
    return {"verdict": "objections" if objections else "approved", "objections": objections,
            "checked_by": ["code", "llm"] if judged["objections"] is not None else ["code"],
            "model": judged["model"], "model_seconds": round(judged["model_seconds"], 3), "tokens": judged["tokens"]}
