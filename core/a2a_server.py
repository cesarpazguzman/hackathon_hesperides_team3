"""Servidor A2A propio: cómo habla un agente (el analista) con otro (el revisor). Punto 2 del enunciado.

A2A (Agent2Agent) es JSON-RPC 2.0 sobre HTTP, como MCP, pero el otro lado no es una herramienta: es un agente que
decide él cómo hace el trabajo. Quien le llama no ve sus herramientas ni su prompt, solo:

    GET  /.well-known/agent-card.json   la tarjeta: quién es, dónde está y qué sabe hacer (skills)
    POST /a2a   message/send            le pasa un mensaje y recibe una Task con su estado y sus artifacts

Implementamos lo mínimo (contrato en docs/decisiones.md, §2):
  - Solo `message/send`, y la tarea vuelve ya terminada (`completed` o `failed`): sin streaming ni notificaciones.
  - Sin estado: no guardamos tareas, así que `tasks/get` contesta «no existe» (Vercel no guarda nada entre peticiones).
  - El mensaje lleva una parte `data` con {question, answer, evidence}; la respuesta, otra con {verdict, objections}.
    Datos estructurados, no texto: el revisor no tiene que adivinar qué cifras son las pruebas.
Por qué a mano y no con el SDK oficial (`a2a-sdk`): lo mismo que con MCP, unas pocas funciones sin dependencias que
podemos explicar mensaje a mensaje.
"""

from __future__ import annotations

import sys
import uuid
from datetime import datetime, timezone
from typing import Callable

PROTOCOL_VERSION = "0.3.0"
TASK_NOT_FOUND = -32001  # código de error propio de A2A


def agent_card(base_url: str) -> dict:
    """La tarjeta del revisor. Otro agente la lee para saber cómo hablarle."""
    return {
        "protocolVersion": PROTOCOL_VERSION,
        "name": "Revisor del equipo 3",
        "description": "Revisa la respuesta de otro agente antes de que la vea el usuario: comprueba que cada cifra "
                       "sale de una herramienta y que se respetan las convenciones (bruto/neto, TAE, fecha del dato).",
        "url": f"{base_url.rstrip('/')}/a2a",
        "preferredTransport": "JSONRPC",
        "version": "0.1.0",
        "capabilities": {"streaming": False, "pushNotifications": False},
        "defaultInputModes": ["application/json"],
        "defaultOutputModes": ["application/json"],
        "skills": [{
            "id": "review_answer",
            "name": "Revisar una respuesta",
            "description": "Recibe {question, answer, evidence} en una parte `data` y devuelve "
                           "{verdict: approved | objections, objections: [{claim, reason}]}.",
            "tags": ["review", "finance"],
        }],
    }


def _result(request_id, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def error(request_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def proposal_from(message: dict) -> dict | None:
    """La parte `data` del mensaje con la propuesta del analista, o None si no viene."""
    for part in message.get("parts") or []:
        data = part.get("data") if isinstance(part, dict) and part.get("kind") == "data" else None
        if isinstance(data, dict) and "question" in data and "answer" in data:
            return data
    return None


def _task(message: dict, state: str, data: dict | None = None, text: str | None = None) -> dict:
    task = {"kind": "task", "id": str(uuid.uuid4()), "contextId": message.get("contextId") or str(uuid.uuid4()),
            "status": {"state": state, "timestamp": datetime.now(timezone.utc).isoformat()}}
    if text:
        task["status"]["message"] = {"kind": "message", "role": "agent", "messageId": str(uuid.uuid4()),
                                     "parts": [{"kind": "text", "text": text}]}
    if data is not None:
        task["artifacts"] = [{"artifactId": str(uuid.uuid4()), "name": "review",
                              "parts": [{"kind": "data", "data": data}]}]
    return task


def handle(message: dict, review: Callable[[dict], dict]) -> dict | None:
    """Un mensaje JSON-RPC de entrada -> su respuesta, o None si es una notificación. `review` hace el trabajo."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or "method" not in message:
        return error(message.get("id") if isinstance(message, dict) else None, -32600, "Petición no válida")
    if "id" not in message:
        return None
    method, request_id, params = message["method"], message["id"], message.get("params") or {}

    if method == "message/send":
        incoming = params.get("message") or {}
        proposal = proposal_from(incoming)
        if proposal is None:
            return error(request_id, -32602, "Falta una parte `data` con {question, answer, evidence}")
        try:
            verdict = review(proposal)
        except RuntimeError as e:
            # El detalle (p. ej. del proveedor del LLM) va a los logs, no al mensaje.
            print(f"[a2a] el revisor falla: {e}", file=sys.stderr, flush=True)
            return _result(request_id, _task(incoming, "failed", text=f"El revisor no ha podido contestar: "
                                                                     f"{type(e).__name__}"))
        return _result(request_id, _task(incoming, "completed", data=verdict))
    if method == "tasks/get":
        return error(request_id, TASK_NOT_FOUND, "No guardamos tareas: cada una vuelve terminada en message/send")
    return error(request_id, -32601, f"Método no encontrado: {method}")
