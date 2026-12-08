"""El bucle: mira, decide, actúa, comprueba (sesión 2). El modelo es de todos; el arnés es nuestro (sesión 8).

    python -m core.agent "¿Qué día es hoy y cuánto es 17,5 % de 2.340?"

El modelo decide qué herramienta usar. El arnés decide cuántos pasos hay, qué herramientas existen y qué respuesta
vale: cada cifra tiene que venir de una herramienta (`core/verify.py`). Todo lo que pasa queda en la traza que ve el
usuario: pasos, herramientas, tokens y segundos (lo que cuesta una ejecución, sesión 6).

Las herramientas se piden y se ejecutan por MCP (`core/mcp_client.py`). Cada mensaje entre piezas queda en
`dialogue`, y `timing` separa lo que tarda el modelo de lo que tardan los mensajes (el extra de velocidad).
"""

from __future__ import annotations

import json
import re
import sys
import time
from typing import Callable

from core import llm, mcp_client, tools, verify

MAX_STEPS = 8      # presupuesto: si se acaba, se entrega lo que haya marcado como incompleto
MAX_RETRIES = 1    # veces que se devuelve una respuesta con cifras sin respaldo
# Una llamada a herramienta escrita como texto en vez de hecha: {"tool": "today", ...}. gpt-oss lo hizo en Vercel.
WRITTEN_TOOL_CALL = re.compile(r'"(?:tool|tool_name|name|function)"\s*:\s*"(\w+)"')

SYSTEM_PROMPT = """Eres el asistente de este producto. Contestas en español, claro y breve, a alguien que no es experto.
Reglas:
- Los datos salen SOLO de las herramientas. No uses cifras que recuerdes.
- Toda cuenta, con la herramienta `calculate`. No calcules de cabeza.
- Si no sabes qué día es, usa `today`.
- Cada cifra lleva su unidad y, si la tiene, su fecha y su fuente.
- Si no puedes comprobar algo, dilo: «No he podido comprobar...».
- Para usar una herramienta, llámala. Nunca escribas la llamada en el texto de la respuesta.
- Escribe texto plano: sin Markdown, ni negritas, ni listas, ni bloques de código.
- Ni consejos de inversión ni predicciones."""


def written_tool_call(text: str) -> str | None:
    """El nombre de la herramienta si el modelo ha escrito su llamada en el texto en vez de hacerla."""
    return next((name for name in WRITTEN_TOOL_CALL.findall(text) if name in tools.TOOLS), None)


def run(question: str, chat: Callable = llm.chat, max_steps: int = MAX_STEPS) -> dict:
    """Responde a `question` con el bucle de herramientas. `chat` se inyecta para los tests (modelo de mentira)."""
    started = time.time()
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": question}]
    sources = [question]          # lo que cuenta como respaldo de una cifra
    steps: list[dict] = []
    tokens = {"input": 0, "output": 0}
    retries = 0
    warned = False                # ya se le ha devuelto una llamada escrita como texto
    model = None
    dialogue: list[dict] = []     # los mensajes entre piezas, para que se vea qué se dicen
    model_seconds = 0.0

    listed = mcp_client.list_tools()
    dialogue.append({"from": "analyst", "to": "tools", "protocol": listed["protocol"], "method": "tools/list",
                     "summary": f"{len(listed['tools'])} herramientas", "seconds": listed["seconds"]})

    for _ in range(max_steps):
        model_started = time.perf_counter()
        turn = chat(messages, listed["tools"])
        model_seconds += time.perf_counter() - model_started
        model = turn["model"]
        tokens["input"] += turn["input_tokens"]
        tokens["output"] += turn["output_tokens"]
        message = turn["message"]
        tool_calls = message.get("tool_calls") or []

        if tool_calls:  # actúa
            # Las tool_calls se reenvían TAL CUAL: Gemini 3 mete en ellas una thought_signature que hay que devolver.
            messages.append({"role": "assistant", "content": message.get("content") or "", "tool_calls": tool_calls})
            for tool_call in tool_calls:
                name = tool_call["function"]["name"]
                try:
                    arguments = json.loads(tool_call["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    arguments = {}
                called = mcp_client.call_tool(name, arguments)
                output = called["output"]
                sources.append(output)
                steps.append({"type": "tool", "name": name, "arguments": arguments, "output": output,
                              "protocol": called["protocol"], "seconds": called["seconds"]})
                dialogue.append({"from": "analyst", "to": "tools", "protocol": called["protocol"],
                                 "method": "tools/call", "summary": f"{name}({_compact(arguments)})",
                                 "seconds": called["seconds"]})
                messages.append({"role": "tool", "tool_call_id": tool_call.get("id", name), "content": output})
            continue

        answer = (message.get("content") or "").strip()
        written = written_tool_call(answer)
        if written and not warned:  # comprueba que no se ha saltado una herramienta
            warned = True
            steps.append({"type": "warning", "text": f"Escribió la llamada a `{written}` en vez de hacerla"})
            messages.append({"role": "assistant", "content": answer})
            messages.append({"role": "user", "content": f"Has escrito la llamada a `{written}` en el texto. No la "
                             "escribas: llámala como herramienta y después contesta en texto plano."})
            continue
        unsupported = verify.unsupported_numbers(answer, sources)  # comprueba
        steps.append({"type": "answer", "text": answer, "unsupported_numbers": unsupported})
        if not unsupported or retries >= MAX_RETRIES:
            return _result(answer, not unsupported and not written, unsupported, steps, tokens, model, started,
                           dialogue, model_seconds)
        retries += 1
        messages.append({"role": "assistant", "content": answer})
        messages.append({"role": "user", "content": "Estas cifras no salen de ninguna herramienta: "
                         + ", ".join(unsupported) + ". Obtenlas con una herramienta o quítalas, y vuelve a contestar."})

    return _result("No he terminado dentro del presupuesto de pasos.", False, [], steps, tokens, model, started,
                   dialogue, model_seconds, incomplete=True)


def _compact(arguments: dict) -> str:
    return ", ".join(f"{k}={json.dumps(v, ensure_ascii=False)}" for k, v in arguments.items())


def _result(answer, verified, unsupported, steps, tokens, model, started, dialogue, model_seconds,
            incomplete=False) -> dict:
    total = time.time() - started
    # Lo que tardan los mensajes MCP de ida y vuelta (con la herramienta dentro, que no usa modelo).
    transport = sum(d["seconds"] for d in dialogue)
    return {"answer": answer, "verified": verified, "unsupported_numbers": unsupported,
            "incomplete": incomplete, "steps": steps, "tokens": tokens, "model": model,
            "seconds": round(total, 2), "review": None, "dialogue": dialogue,
            "timing": {"model_seconds": round(model_seconds, 3), "transport_seconds": round(transport, 3),
                       "total_seconds": round(total, 3)}}


if __name__ == "__main__":
    result = run(" ".join(sys.argv[1:]) or "¿Qué día es hoy?")
    print(json.dumps(result, ensure_ascii=False, indent=2))
