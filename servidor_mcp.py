"""Servidor MCP propio (tema del hackathon: cómo habla un agente con una herramienta).

MCP es JSON-RPC 2.0. Con el transporte «Streamable HTTP» en modo sin estado, cada mensaje del cliente es un POST a
/mcp y la respuesta es JSON. Implementamos solo lo necesario para que un agente descubra y use nuestras herramientas:

    initialize                -> quiénes somos y qué sabemos hacer (capabilities: tools)
    notifications/initialized -> sin respuesta (HTTP 202)
    ping                      -> {}
    tools/list                -> el registro de herramientas.py
    tools/call                -> ejecuta una y devuelve su salida como texto

Probarlo desde Claude Code:  claude mcp add --transport http equipo3 https://<app>.vercel.app/mcp
Por qué a mano y no con el SDK oficial: son ~60 líneas, sin dependencias, sin sesión (encaja con Vercel serverless)
y podemos explicar cada mensaje en la defensa. El SDK sería la opción si hiciera falta streaming o recursos.
"""

from __future__ import annotations

import herramientas

VERSION_PROTOCOLO = "2025-06-18"
SERVIDOR = {"name": "hackathon-team3", "version": "0.1.0"}


def _resultado(id_, resultado: dict) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "result": resultado}


def _error(id_, codigo: int, mensaje: str) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": codigo, "message": mensaje}}


def atender(mensaje: dict) -> dict | None:
    """Un mensaje JSON-RPC de entrada -> su respuesta, o None si es una notificación (no lleva id)."""
    if not isinstance(mensaje, dict) or mensaje.get("jsonrpc") != "2.0" or "method" not in mensaje:
        return _error(mensaje.get("id") if isinstance(mensaje, dict) else None, -32600, "Petición no válida")
    metodo, id_, params = mensaje["method"], mensaje.get("id"), mensaje.get("params") or {}
    if "id" not in mensaje:
        return None  # notificación: no se contesta

    if metodo == "initialize":
        return _resultado(id_, {
            "protocolVersion": params.get("protocolVersion", VERSION_PROTOCOLO),
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVIDOR,
            "instructions": "Herramientas del equipo 3. Usa `dato` para cifras ya calculadas y `calcular` para cuentas.",
        })
    if metodo == "ping":
        return _resultado(id_, {})
    if metodo == "tools/list":
        return _resultado(id_, {"tools": herramientas.para_mcp()})
    if metodo == "tools/call":
        nombre = params.get("name")
        if nombre not in herramientas.HERRAMIENTAS:
            return _error(id_, -32602, f"Herramienta desconocida: {nombre}")
        salida = herramientas.ejecutar(nombre, params.get("arguments") or {})
        return _resultado(id_, {"content": [{"type": "text", "text": salida}],
                                "isError": salida.startswith('{"error"')})
    return _error(id_, -32601, f"Método no encontrado: {metodo}")
