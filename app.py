"""La app: FastAPI en Vercel (como en la sesión 7). Vercel detecta `app` en app.py solo; no hace falta vercel.json.

    python servir.py        en tu ordenador, http://127.0.0.1:8000
    git push                Vercel la vuelve a publicar

Rutas:
    GET  /api/salud         ¿está viva? ¿hay clave de LLM? (sin gastar tokens)
    GET  /api/panel         lo PRECALCULADO por Python (datos/panel.json, lo genera precalcular.py)
    POST /api/preguntar     lo que se calcula AL USARLO: el bucle del agente con herramientas y verificación
    POST /mcp               las mismas herramientas por MCP, para otros agentes
    /                       la página (web/), y /presentacion.html las diapositivas de la defensa
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

import agente
import herramientas
import limites
import modelos
import servidor_mcp

AQUI = Path(__file__).resolve().parent
MAX_PREGUNTA = 500  # caracteres

app = FastAPI(title="Hackathon equipo 3", docs_url=None, redoc_url=None, openapi_url=None)


def ip_de(request: Request) -> str:
    reenviada = request.headers.get("x-forwarded-for", "")
    return reenviada.split(",")[0].strip() or (request.client.host if request.client else "desconocida")


@app.get("/api/salud")
def salud() -> dict:
    return {"ok": True, "llm": modelos.proveedores(), "herramientas": list(herramientas.HERRAMIENTAS)}


@app.get("/api/panel")
def panel() -> JSONResponse:
    datos = json.loads((AQUI / "datos" / "panel.json").read_text(encoding="utf-8"))
    return JSONResponse(datos, headers={"Cache-Control": "no-cache",
                                        "Vercel-CDN-Cache-Control": "max-age=3600, stale-while-revalidate=14400"})


@app.post("/api/preguntar")
async def preguntar(request: Request) -> JSONResponse:
    try:
        pregunta = str((await request.json()).get("pregunta", "")).strip()
    except (json.JSONDecodeError, AttributeError):
        pregunta = ""
    if not pregunta:
        return JSONResponse({"error": "Falta la pregunta."}, status_code=400)
    if len(pregunta) > MAX_PREGUNTA:
        return JSONResponse({"error": f"La pregunta pasa de {MAX_PREGUNTA} caracteres."}, status_code=400)
    permitido, motivo = limites.permitir(ip_de(request))
    if not permitido:
        return JSONResponse({"error": motivo}, status_code=429)
    try:
        return JSONResponse(agente.investigar(pregunta), headers={"Cache-Control": "no-store"})
    except RuntimeError as e:
        # El detalle del proveedor va a los logs; al usuario, un mensaje que entienda.
        print(f"[preguntar] {e}", file=sys.stderr, flush=True)
        return JSONResponse({"error": "Ahora mismo ningún modelo contesta. Prueba otra vez en un minuto."},
                            status_code=503)


@app.post("/mcp")
async def mcp(request: Request) -> Response:
    token = os.environ.get("MCP_TOKEN")
    if token and request.headers.get("authorization") != f"Bearer {token}":
        return JSONResponse({"error": "Falta el token"}, status_code=401)
    try:
        mensaje = await request.json()
    except json.JSONDecodeError:
        return JSONResponse(servidor_mcp._error(None, -32700, "JSON no válido"), status_code=400)
    respuesta = servidor_mcp.atender(mensaje)
    if respuesta is None:
        return Response(status_code=202)
    return JSONResponse(respuesta)


@app.get("/mcp")
def mcp_get() -> Response:
    # Sin estado: no abrimos un canal SSE de servidor a cliente. La especificación permite responder 405.
    return Response(status_code=405, headers={"Allow": "POST"})


app.mount("/", StaticFiles(directory=AQUI / "web", html=True), name="web")
