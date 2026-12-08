"""Cliente A2A: el analista le pasa su propuesta al revisor POR EL PROTOCOLO (`message/send` a `{SELF_URL}/a2a`).

El analista no importa al revisor ni ve su prompt: solo conoce su tarjeta y el formato del mensaje (contrato en
docs/decisiones.md, §2). Mismas reglas que `core/mcp_client.py`:
  - Sin `SELF_URL`, se construye el mismo mensaje A2A y se entrega por dentro (`a2a_server.handle`); la traza dice
    `"protocol": "local"`.
  - Si el mensaje no llega, también por dentro, y la traza dice `local (A2A falló)`.
  - Con `A2A_TOKEN`, se manda en la cabecera: /a2a solo deja pasar a nuestro analista.
"""

from __future__ import annotations

import os
import sys
import time
import uuid

from core import a2a_server, llm, reviewer

TIMEOUT_SECONDS = 45  # el revisor es otro LLM, con alguna herramienta: más que un mensaje MCP


def post(url: str, body: dict, headers: dict) -> dict:
    """El transporte: un POST con JSON. Los tests lo sustituyen por el TestClient de FastAPI (sin red)."""
    return llm.post_json(url, body, headers, timeout=TIMEOUT_SECONDS)


def build_message(proposal: dict) -> dict:
    """El mensaje JSON-RPC `message/send` con la propuesta en una parte `data`."""
    return {"jsonrpc": "2.0", "id": str(uuid.uuid4()), "method": "message/send", "params": {"message": {
        "role": "user", "kind": "message", "messageId": str(uuid.uuid4()),
        "parts": [{"kind": "text", "text": "Revisa esta respuesta antes de que la vea el usuario."},
                  {"kind": "data", "data": proposal}]}}}


def verdict_from(response: dict) -> dict:
    """El veredicto de la Task que devuelve el revisor. RuntimeError si no hay uno."""
    if "error" in response:
        raise RuntimeError(f"A2A error {response['error'].get('code')}: {response['error'].get('message')}")
    task = response["result"]
    if task["status"]["state"] != "completed":
        raise RuntimeError(f"La tarea del revisor terminó en {task['status']['state']}")
    return task["artifacts"][0]["parts"][0]["data"]


def send_for_review(proposal: dict) -> dict:
    """Manda la propuesta al revisor. El veredicto ({verdict, objections, checked_by, model, model_seconds, tokens})
    más "protocol" y "seconds" (ida y vuelta del mensaje, con el revisor dentro). Si no hay veredicto, verdict=None."""
    started = time.perf_counter()
    message = build_message(proposal)
    base = (os.environ.get("SELF_URL") or "").rstrip("/")
    protocol = "local"
    if base:
        headers = {"Authorization": f"Bearer {os.environ['A2A_TOKEN']}"} if os.environ.get("A2A_TOKEN") else {}
        try:
            verdict = verdict_from(post(f"{base}/a2a", message, headers))
            return {**verdict, "protocol": "A2A", "seconds": round(time.perf_counter() - started, 3)}
        except (RuntimeError, KeyError, IndexError, TypeError) as e:
            print(f"[a2a] message/send falla, se revisa por dentro: {e}", file=sys.stderr, flush=True)
            protocol = "local (A2A falló)"
    try:
        verdict = verdict_from(a2a_server.handle(message, reviewer.review))
    except (RuntimeError, KeyError, IndexError, TypeError) as e:
        print(f"[a2a] el revisor no da veredicto: {e}", file=sys.stderr, flush=True)
        verdict = {"verdict": None, "objections": [], "checked_by": [], "model": None, "model_seconds": 0,
                   "tokens": {"input": 0, "output": 0}}
    return {**verdict, "protocol": protocol, "seconds": round(time.perf_counter() - started, 3)}
