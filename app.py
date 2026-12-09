"""La app: FastAPI en Vercel (como en la sesión 7). Vercel detecta `app` en app.py de la raíz; no hace falta vercel.json.
Por eso este archivo se queda en la raíz y la lógica vive en `core/`.

    python -m scripts.serve   en tu ordenador, http://127.0.0.1:8000
    git push                  Vercel la vuelve a publicar

Rutas:
    GET  /api/health        ¿está viva? ¿hay clave de LLM? (sin gastar tokens)
    GET  /api/panel         lo PRECALCULADO por Python (data/panel.json, lo genera scripts/precompute.py)
    GET  /api/compare       las tres opciones para un importe (?amount=), con las herramientas del analista
    GET  /api/ecb           el BCE en una tarjeta (data/ecb/analyst.json)
    POST /api/ask           lo que se calcula AL USARLO: el bucle del agente con herramientas y verificación
    POST /mcp               las mismas herramientas por MCP, para otros agentes
    GET  /.well-known/agent-card.json   la tarjeta A2A del revisor
    POST /a2a               el revisor por A2A (message/send): el analista le pasa su propuesta
    /                       la página (web/), y /presentation.html las diapositivas de la defensa
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from core import a2a_server, agent, llm, mcp_server, overview, rate_limit, reviewer, tools

ROOT = Path(__file__).resolve().parent
MAX_QUESTION_CHARS = 500

app = FastAPI(title="Hackathon equipo 3", docs_url=None, redoc_url=None, openapi_url=None)


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[0].strip() or (request.client.host if request.client else "unknown")


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "llm": llm.available_providers(), "tools": list(tools.TOOLS)}


@app.get("/api/panel")
def panel() -> JSONResponse:
    data = json.loads((ROOT / "data" / "panel.json").read_text(encoding="utf-8"))
    return JSONResponse(data, headers={"Cache-Control": "no-cache",
                                       "Vercel-CDN-Cache-Control": "max-age=3600, stale-while-revalidate=14400"})


@app.get("/api/compare")
def compare(amount: float = 10_000) -> JSONResponse:
    """Las tres opciones para un importe: cuentas de Python con las herramientas del analista, sin modelo."""
    try:
        return JSONResponse(overview.compare(amount), headers={"Cache-Control": "no-cache"})
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)


@app.get("/api/ecb")
def ecb() -> JSONResponse:
    """El BCE en una tarjeta (precalculado una vez al día por scripts/precompute_ecb.py)."""
    return JSONResponse(overview.ecb_card(), headers={"Cache-Control": "no-cache"})


@app.post("/api/ask")
async def ask(request: Request) -> JSONResponse:
    try:
        question = str((await request.json()).get("question", "")).strip()
    except (json.JSONDecodeError, AttributeError):
        question = ""
    if not question:
        return JSONResponse({"error": "Falta la pregunta."}, status_code=400)
    if len(question) > MAX_QUESTION_CHARS:
        return JSONResponse({"error": f"La pregunta pasa de {MAX_QUESTION_CHARS} caracteres."}, status_code=400)
    allowed, reason = rate_limit.allow(client_ip(request))
    if not allowed:
        return JSONResponse({"error": reason}, status_code=429)
    try:
        # En un hilo aparte: el agente se llama a sí mismo por /mcp (y /a2a). Si corriera aquí, bloquearía el bucle de
        # eventos y esta misma instancia no podría contestar esos mensajes: cada uno esperaría hasta agotar el tiempo.
        result = await run_in_threadpool(agent.run, question)
        return JSONResponse(result, headers={"Cache-Control": "no-store"})
    except RuntimeError as e:
        # El detalle del proveedor va a los logs; al usuario, un mensaje que entienda.
        print(f"[ask] {e}", file=sys.stderr, flush=True)
        return JSONResponse({"error": "Ahora mismo ningún modelo contesta. Prueba otra vez en un minuto."},
                            status_code=503)


@app.post("/mcp")
async def mcp(request: Request) -> Response:
    token = os.environ.get("MCP_TOKEN")
    if token and request.headers.get("authorization") != f"Bearer {token}":
        return JSONResponse({"error": "Falta el token"}, status_code=401)
    try:
        message = await request.json()
    except json.JSONDecodeError:
        return JSONResponse(mcp_server.error(None, -32700, "JSON no válido"), status_code=400)
    response = mcp_server.handle(message)
    if response is None:
        return Response(status_code=202)
    return JSONResponse(response)


@app.get("/mcp")
def mcp_get() -> Response:
    # Sin estado: no abrimos un canal SSE de servidor a cliente. La especificación permite responder 405.
    return Response(status_code=405, headers={"Allow": "POST"})


@app.get("/.well-known/agent-card.json")
def agent_card(request: Request) -> JSONResponse:
    base = os.environ.get("SELF_URL") or str(request.base_url)
    return JSONResponse(a2a_server.agent_card(base))


@app.post("/a2a")
async def a2a(request: Request) -> Response:
    # El revisor gasta tokens. Con A2A_TOKEN (en Vercel), solo entra quien lo lleva: nuestro analista. No vale el
    # límite por IP de /api/ask porque, cuando llama el analista desde Vercel, todas las peticiones traen la misma IP.
    # Sin A2A_TOKEN (en local), límite por IP.
    token = os.environ.get("A2A_TOKEN")
    if token:
        if request.headers.get("authorization") != f"Bearer {token}":
            return JSONResponse({"error": "Falta el token"}, status_code=401)
    else:
        allowed, reason = rate_limit.allow(client_ip(request))
        if not allowed:
            return JSONResponse({"error": reason}, status_code=429)
    try:
        message = await request.json()
    except json.JSONDecodeError:
        return JSONResponse(a2a_server.error(None, -32700, "JSON no válido"), status_code=400)
    response = await run_in_threadpool(a2a_server.handle, message, reviewer.review)  # el revisor llama a /mcp
    if response is None:
        return Response(status_code=202)
    return JSONResponse(response)


app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
