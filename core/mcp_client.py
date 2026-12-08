"""Cliente MCP: el analista usa las herramientas POR EL PROTOCOLO, no por dentro (el enunciado: «tiene que pasar
dentro del producto, cuando alguien lo usa»).

Cada pregunta manda dos tipos de mensaje JSON-RPC a `{SELF_URL}/mcp` (nuestro propio `core/mcp_server.py`):

    tools/list   una vez por pregunta: qué herramientas hay y con qué parámetros
    tools/call   una por cada herramienta que pida el modelo

Sin `SELF_URL` (tests, o en local si no la ponéis) se llama por dentro con `tools.run` y la traza lo dice
(`"protocol": "local"`). Si el mensaje MCP falla, también se cae a «por dentro», se apunta en la traza y el detalle
va a los logs: el usuario recibe su respuesta igual.

No mandamos `initialize`: nuestro servidor no guarda sesión y lo controlamos nosotros, así que nos ahorramos un viaje
de ida y vuelta por pregunta. Contra un servidor MCP de otro habría que empezar por ahí.

Cada llamada abre una conexión HTTP nueva (urllib). Es el «antes» del extra de velocidad: reutilizar la conexión es
un cambio candidato para medir otra vez.
"""

from __future__ import annotations

import itertools
import json
import os
import sys
import time

from core import llm, mcp_server, tools

_ids = itertools.count(1)
TIMEOUT_SECONDS = 10  # una herramienta tarda milisegundos; 10 s cubren un arranque en frío de Vercel


class MCPError(RuntimeError):
    """El servidor MCP ha contestado, pero con un error JSON-RPC (p. ej. herramienta desconocida)."""


def base_url() -> str | None:
    """La URL del despliegue al que hablamos por MCP, sin la barra final. None = por dentro."""
    return (os.environ.get("SELF_URL") or "").rstrip("/") or None


def post(url: str, body: dict, headers: dict) -> dict:
    """El transporte: un POST con JSON. Los tests lo sustituyen por el TestClient de FastAPI (sin red)."""
    return llm.post_json(url, body, headers, timeout=TIMEOUT_SECONDS)


def _send(method: str, params: dict) -> dict:
    """Un mensaje JSON-RPC a /mcp. Devuelve su `result`. MCPError si el servidor contesta con un error; RuntimeError
    si el mensaje no llega (red, 5xx, tiempo)."""
    headers = {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": mcp_server.PROTOCOL_VERSION}
    if os.environ.get("MCP_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['MCP_TOKEN']}"
    response = post(f"{base_url()}/mcp", {"jsonrpc": "2.0", "id": next(_ids), "method": method, "params": params},
                    headers)
    if "error" in response:
        raise MCPError(f"MCP {method}: {response['error'].get('message')}")
    return response["result"]


def _fallback(what: str, e: Exception) -> str:
    print(f"[mcp] {what} falla, se usa por dentro: {e}", file=sys.stderr, flush=True)
    return "local (MCP falló)"


def list_tools() -> dict:
    """Las herramientas en el formato de function calling. {"tools", "protocol", "seconds"}."""
    started = time.perf_counter()
    if base_url():
        try:
            listed = _send("tools/list", {})["tools"]
            schema = [{"type": "function", "function": {"name": t["name"], "description": t.get("description", ""),
                                                        "parameters": t.get("inputSchema", {"type": "object"})}}
                      for t in listed]
            return {"tools": schema, "protocol": "MCP", "seconds": round(time.perf_counter() - started, 3)}
        except (RuntimeError, KeyError, TypeError) as e:
            protocol = _fallback("tools/list", e)
    else:
        protocol = "local"
    return {"tools": tools.as_openai(), "protocol": protocol, "seconds": round(time.perf_counter() - started, 3)}


def call_tool(name: str, arguments: dict) -> dict:
    """Ejecuta una herramienta. {"output" (texto JSON, como tools.run), "protocol", "seconds"}."""
    started = time.perf_counter()
    if base_url():
        try:
            result = _send("tools/call", {"name": name, "arguments": arguments})
            return {"output": result["content"][0]["text"], "protocol": "MCP",
                    "seconds": round(time.perf_counter() - started, 3)}
        except MCPError as e:
            # El servidor ha contestado con un error: se lo devolvemos al modelo, como cualquier otro, para que corrija.
            return {"output": json.dumps({"error": str(e)}, ensure_ascii=False), "protocol": "MCP",
                    "seconds": round(time.perf_counter() - started, 3)}
        except (RuntimeError, KeyError, IndexError, TypeError) as e:
            protocol = _fallback("tools/call", e)
    else:
        protocol = "local"
    return {"output": tools.run(name, arguments), "protocol": protocol,
            "seconds": round(time.perf_counter() - started, 3)}
