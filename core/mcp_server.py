"""Servidor MCP propio (tema del hackathon: cómo habla un agente con una herramienta).

MCP es JSON-RPC 2.0. Con el transporte «Streamable HTTP» en modo sin estado, cada mensaje del cliente es un POST a
/mcp y la respuesta es JSON. Implementamos solo lo necesario para que un agente descubra y use nuestras herramientas:

    initialize                -> quiénes somos y qué sabemos hacer (capabilities: tools)
    notifications/initialized -> sin respuesta (HTTP 202)
    ping                      -> {}
    tools/list                -> el registro de core/tools.py
    tools/call                -> ejecuta una y devuelve su salida como texto

Probarlo desde Claude Code:  claude mcp add --transport http equipo3 https://<app>.vercel.app/mcp
Por qué a mano y no con el SDK oficial: son ~60 líneas, sin dependencias, sin sesión (encaja con Vercel serverless)
y podemos explicar cada mensaje en la defensa. El SDK sería la opción si hiciera falta streaming o recursos.
"""

from __future__ import annotations

from core import tools

PROTOCOL_VERSION = "2025-06-18"
SERVER_INFO = {"name": "hackathon-team3", "version": "0.1.0"}


def _result(request_id, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def error(request_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def handle(message: dict) -> dict | None:
    """Un mensaje JSON-RPC de entrada -> su respuesta, o None si es una notificación (no lleva id)."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or "method" not in message:
        return error(message.get("id") if isinstance(message, dict) else None, -32600, "Petición no válida")
    method, request_id, params = message["method"], message.get("id"), message.get("params") or {}
    if "id" not in message:
        return None  # notificación: no se contesta

    if method == "initialize":
        return _result(request_id, {
            "protocolVersion": params.get("protocolVersion", PROTOCOL_VERSION),
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
            "instructions": "Herramientas del equipo 3. Usa `get_metric` para cifras ya calculadas y `calculate` "
                            "para cuentas.",
        })
    if method == "ping":
        return _result(request_id, {})
    if method == "tools/list":
        return _result(request_id, {"tools": tools.as_mcp()})
    if method == "tools/call":
        name = params.get("name")
        if name not in tools.TOOLS:
            return error(request_id, -32602, f"Herramienta desconocida: {name}")
        output = tools.run(name, params.get("arguments") or {})
        return _result(request_id, {"content": [{"type": "text", "text": output}],
                                    "isError": output.startswith('{"error"')})
    return error(request_id, -32601, f"Método no encontrado: {method}")
