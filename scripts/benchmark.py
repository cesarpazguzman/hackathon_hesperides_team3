"""Cuánto tardan los MENSAJES del protocolo, sin modelo (el extra de velocidad). Sin tokens.

    python -m scripts.benchmark                    levanta la app aquí mismo y la mide (http://127.0.0.1:<puerto>)
    python -m scripts.benchmark --url https://hackathonhesperidesteam3.vercel.app --label vercel
    python -m scripts.benchmark -n 100 --label local-100
    python -m scripts.benchmark --url https://hackathonhesperidesteam3.vercel.app --agent --label vercel-agent

Mide tres mensajes, cada uno `-n` veces seguidas:
    MCP tools/list                    lo que manda el analista al empezar cada pregunta
    MCP tools/call get_metric         una herramienta que solo lee (milisegundos de trabajo)
    A2A tasks/get                     el camino entero de /a2a (HTTP, token, JSON-RPC) SIN el modelo del revisor:
                                      `message/send` llamaría a un LLM y mediríamos el modelo, no el mensaje.
Y cada uno de dos maneras:
    new         una conexión nueva por mensaje (lo que hace hoy core/mcp_client.py con urllib)
    keepalive   la misma conexión para todos (el cambio candidato del extra de velocidad)

Da p50 y p95 de la latencia (ms) y mensajes por segundo (n / tiempo total, en serie). El primer mensaje de cada
serie es de calentamiento y no cuenta (en Vercel puede ser un arranque en frío); se apunta aparte.

/a2a: en local se arranca la app con un A2A_TOKEN de un solo uso (si no, cada mensaje gastaría el límite de
preguntas por IP). Contra Vercel hace falta A2A_TOKEN en el entorno; sin él, /a2a no se mide y se dice.
El resultado se guarda en evaluation/results/benchmark-<label>.json.

--agent mide otra cosa: una pregunta ENTERA del analista con un modelo de mentira (sin tokens) y el cliente MCP de
verdad (core/mcp_client.py): tools/list y seis tools/call, como en web/sample-answer.json. Da el `transport_seconds`
que vería el usuario, para comparar antes y después de tocar el cliente.
"""

from __future__ import annotations

import argparse
import http.client
import json
import math
import os
import secrets
import socket
import statistics
import threading
import time
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from core import a2a_server, llm, mcp_server   # core.llm carga el .env al importarse

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "evaluation" / "results"
TIMEOUT_SECONDS = 15
WARMUP = 1


# ---------- los mensajes ----------

def mcp_message(method: str, params: dict, request_id: int = 1) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}


MESSAGES = {
    "MCP tools/list": ("/mcp", mcp_message("tools/list", {})),
    "MCP tools/call get_metric": ("/mcp", mcp_message("tools/call", {"name": "get_metric",
                                                                      "arguments": {"key": "treasury_bill_12m"}})),
    "A2A tasks/get": ("/a2a", {"jsonrpc": "2.0", "id": 1, "method": "tasks/get", "params": {"id": "benchmark"}}),
}


def headers_for(path: str) -> dict:
    headers = {"Content-Type": "application/json", "User-Agent": "hackathon-team3-benchmark"}
    if path == "/mcp":
        headers.update({"Accept": "application/json, text/event-stream",
                        "MCP-Protocol-Version": mcp_server.PROTOCOL_VERSION})
        if os.environ.get("MCP_TOKEN"):
            headers["Authorization"] = f"Bearer {os.environ['MCP_TOKEN']}"
    if path == "/a2a" and os.environ.get("A2A_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['A2A_TOKEN']}"
    return headers


def check(path: str, status: int, body: bytes) -> None:
    """Que el mensaje haya llegado de verdad: si no, estaríamos midiendo un error rápido."""
    if status != 200:
        raise RuntimeError(f"{path} respondió {status}: {body[:200]!r}")
    response = json.loads(body)
    if path == "/mcp" and "result" not in response:
        raise RuntimeError(f"MCP sin result: {response.get('error')}")
    if path == "/a2a" and response.get("error", {}).get("code") != a2a_server.TASK_NOT_FOUND:   # llegó al servidor A2A
        raise RuntimeError(f"A2A inesperado: {response}")


# ---------- las dos maneras de mandar ----------

class Sender:
    """Manda un POST con JSON a `base`. keepalive=False abre y cierra una conexión por mensaje."""

    def __init__(self, base: str, keepalive: bool) -> None:
        parts = urlsplit(base)
        self._https = parts.scheme == "https"
        self._host = parts.netloc
        self._prefix = parts.path.rstrip("/")
        self._keepalive = keepalive
        self._connection: http.client.HTTPConnection | None = None

    def _connect(self) -> http.client.HTTPConnection:
        if self._https:
            return http.client.HTTPSConnection(self._host, timeout=TIMEOUT_SECONDS, context=llm.SSL_CONTEXT)
        return http.client.HTTPConnection(self._host, timeout=TIMEOUT_SECONDS)

    def send(self, path: str, body: dict) -> None:
        connection = self._connection if self._keepalive and self._connection else self._connect()
        try:
            connection.request("POST", self._prefix + path, json.dumps(body).encode("utf-8"), headers_for(path))
            response = connection.getresponse()
            payload = response.read()
        except (OSError, http.client.HTTPException):
            connection.close()
            self._connection = None
            raise
        if self._keepalive and not response.will_close:
            self._connection = connection
        else:
            connection.close()
            self._connection = None
        check(path, response.status, payload)

    def close(self) -> None:
        if self._connection:
            self._connection.close()
            self._connection = None


# ---------- las cuentas ----------

def percentile(values: list[float], p: float) -> float:
    """Percentil por rango más cercano: el valor que deja por debajo al menos el p % de las medidas."""
    ordered = sorted(values)
    return ordered[max(math.ceil(p / 100 * len(ordered)) - 1, 0)]


def summarize(latencies: list[float], wall_seconds: float, first_seconds: float) -> dict:
    return {"n": len(latencies),
            "p50_ms": round(percentile(latencies, 50) * 1000, 1),
            "p95_ms": round(percentile(latencies, 95) * 1000, 1),
            "mean_ms": round(statistics.fmean(latencies) * 1000, 1),
            "messages_per_second": round(len(latencies) / wall_seconds, 1) if wall_seconds > 0 else None,
            "first_ms": round(first_seconds * 1000, 1)}


def measure(send: Callable[[], None], n: int, clock: Callable[[], float] = time.perf_counter) -> dict:
    """Manda `WARMUP + n` mensajes en serie; el primero no cuenta. Devuelve el resumen."""
    started = clock()
    send()
    first = clock() - started
    latencies = []
    wall_started = clock()
    for _ in range(n):
        started = clock()
        send()
        latencies.append(clock() - started)
    return summarize(latencies, clock() - wall_started, first)


def run(base: str, n: int, with_a2a: bool) -> list[dict]:
    rows = []
    for name, (path, body) in MESSAGES.items():
        if path == "/a2a" and not with_a2a:
            continue
        for mode, keepalive in (("new", False), ("keepalive", True)):
            sender = Sender(base, keepalive)
            try:
                rows.append({"message": name, "connection": mode, **measure(lambda: sender.send(path, body), n)})
            finally:
                sender.close()
            print(f"  {name} ({mode}): hecho", flush=True)
    return rows


AGENT_CALLS = [("get_metric", {"key": "treasury_bill_12m"}), ("get_metric", {"key": "deposit_12m"}),
               ("get_metric", {"key": "current_account"}),
               ("net_return", {"amount": 10000, "annual_rate_pct": 3.071, "days": 371, "day_count": 360}),
               ("net_return", {"amount": 10000, "annual_rate_pct": 2.39}),
               ("net_return", {"amount": 10000, "annual_rate_pct": 0.17})]


def scripted_chat() -> Callable:
    """Un modelo de mentira: pide las seis herramientas de una en una y contesta sin cifras."""
    queue = [{"content": "", "tool_calls": [{"id": f"c{i}", "type": "function",
                                             "function": {"name": name, "arguments": json.dumps(arguments)}}]}
             for i, (name, arguments) in enumerate(AGENT_CALLS)] + [{"content": "Hecho."}]

    def chat(_messages, _tools=None):
        return {"message": queue.pop(0), "model": "benchmark", "input_tokens": 0, "output_tokens": 0}
    return chat


def agent_rows(base: str, runs: int) -> list[dict]:
    """`runs` preguntas enteras del analista contra `base` por MCP. La primera es de calentamiento."""
    from core import agent

    os.environ["SELF_URL"] = base
    os.environ.pop("REVIEWER", None)
    results = [agent.run("benchmark", scripted_chat()) for _ in range(runs + WARMUP)]
    protocols = {d["protocol"] for r in results for d in r["dialogue"]}
    if protocols != {"MCP"}:
        raise RuntimeError(f"No todo fue por MCP: {protocols}")
    transport = [r["timing"]["transport_seconds"] for r in results[WARMUP:]]
    return [{"message": f"pregunta entera ({1 + len(AGENT_CALLS)} mensajes MCP)", "connection": "core/mcp_client.py",
             **summarize(transport, sum(transport), results[0]["timing"]["transport_seconds"]),
             "messages_per_second": round(runs * (1 + len(AGENT_CALLS)) / sum(transport), 1)}]


def table(rows: list[dict]) -> str:
    lines = ["| Mensaje | Conexión | p50 (ms) | p95 (ms) | media (ms) | mensajes/s | primero (ms) |",
             "|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['message']} | {r['connection']} | {r['p50_ms']} | {r['p95_ms']} | {r['mean_ms']} | "
                     f"{r['messages_per_second']} | {r['first_ms']} |")
    return "\n".join(lines)


# ---------- la app en local ----------

def start_local_app() -> str:
    """Arranca app.py en un hilo, en un puerto libre, con un A2A_TOKEN de un solo uso. Devuelve su URL."""
    import uvicorn

    os.environ["A2A_TOKEN"] = secrets.token_urlsafe(24)   # solo en este proceso; no se guarda ni se imprime
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config("app:app", host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    deadline = time.time() + 15
    while not server.started:
        if time.time() > deadline:
            raise RuntimeError("La app local no arranca")
        time.sleep(0.05)
    return f"http://127.0.0.1:{port}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Latencia de los mensajes MCP y A2A, sin modelo")
    parser.add_argument("--url", help="la app a medir; sin ella, se levanta aquí mismo")
    parser.add_argument("-n", type=int, default=50, help="mensajes por serie (más uno de calentamiento)")
    parser.add_argument("--label", help="nombre del resultado (por defecto, local o el host)")
    parser.add_argument("--agent", action="store_true", help="preguntas enteras con el cliente MCP de verdad")
    args = parser.parse_args()

    base = args.url.rstrip("/") if args.url else start_local_app()
    with_a2a = bool(os.environ.get("A2A_TOKEN"))
    label = args.label or ("local" if not args.url else urlsplit(base).netloc.split(".")[0])
    print(f"Midiendo {base} ({args.n} mensajes por serie)…", flush=True)
    rows = agent_rows(base, args.n) if args.agent else run(base, args.n, with_a2a)
    result = {"label": label, "url": base if args.url else "local", "n": args.n,
              "measured_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "rows": rows,
              "skipped": [] if with_a2a or args.agent else ["A2A tasks/get: falta A2A_TOKEN en el entorno"]}
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"benchmark-{label}.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("\n" + table(rows))
    for note in result["skipped"]:
        print(f"\nNo medido: {note}")
    print(f"\nGuardado en {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
