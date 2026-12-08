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

La conexión HTTP se reutiliza (keep-alive): una por hilo y por servidor. Antes se abría una nueva en cada mensaje
(urllib), con su negociación TLS: era el «antes» del extra de velocidad (docs/medicion.md). Si una conexión guardada
se ha cerrado por el otro lado, se repite el mensaje UNA vez con una nueva; las herramientas solo leen o calculan,
así que repetir un mensaje no cambia nada.
"""

from __future__ import annotations

import http.client
import itertools
import json
import os
import sys
import threading
import time
from urllib.parse import urlsplit

from core import llm, mcp_server, tools

_ids = itertools.count(1)
TIMEOUT_SECONDS = 10  # una herramienta tarda milisegundos; 10 s cubren un arranque en frío de Vercel


class MCPError(RuntimeError):
    """El servidor MCP ha contestado, pero con un error JSON-RPC (p. ej. herramienta desconocida)."""


def base_url() -> str | None:
    """La URL del despliegue al que hablamos por MCP, sin la barra final. None = por dentro."""
    return (os.environ.get("SELF_URL") or "").rstrip("/") or None


_connections = threading.local()   # una conexión por hilo: /api/ask corre cada pregunta en un hilo del pool


def _connection(scheme: str, host: str) -> http.client.HTTPConnection:
    pool = _connections.__dict__.setdefault("pool", {})
    if (scheme, host) not in pool:
        pool[(scheme, host)] = (
            http.client.HTTPSConnection(host, timeout=TIMEOUT_SECONDS, context=llm.SSL_CONTEXT) if scheme == "https"
            else http.client.HTTPConnection(host, timeout=TIMEOUT_SECONDS))
    return pool[(scheme, host)]


def _drop(scheme: str, host: str) -> None:
    connection = _connections.__dict__.get("pool", {}).pop((scheme, host), None)
    if connection:
        connection.close()


def post(url: str, body: dict, headers: dict) -> dict:
    """El transporte: un POST con JSON por una conexión reutilizada. Los tests lo sustituyen por el TestClient de
    FastAPI (sin red). Mismos errores que `llm.post_json`: ProviderUnavailable si no llega o hay 429/5xx."""
    parts = urlsplit(url)
    path = parts.path + (f"?{parts.query}" if parts.query else "")
    data = json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json", "User-Agent": "hackathon-team3", **headers}
    for attempt in (1, 2):
        connection = _connection(parts.scheme, parts.netloc)
        try:
            connection.request("POST", path, data, headers)
            response = connection.getresponse()
            payload = response.read()
        except (OSError, http.client.HTTPException) as e:
            _drop(parts.scheme, parts.netloc)
            if attempt == 2:
                raise llm.ProviderUnavailable(f"{parts.netloc} no responde: {e}") from None
            continue   # la conexión guardada estaba cerrada: otra vez con una nueva
        if response.will_close:
            _drop(parts.scheme, parts.netloc)
        if response.status >= 400:
            detail = payload.decode("utf-8", errors="replace")[:300]
            error = llm.ProviderUnavailable if response.status in (413, 429) or response.status >= 500 else RuntimeError
            raise error(f"{parts.netloc} respondió {response.status}: {detail}")
        return json.loads(payload)
    raise AssertionError("inalcanzable")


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
