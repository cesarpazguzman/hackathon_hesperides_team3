"""El bucle: mira, decide, actúa, comprueba (sesión 2). El modelo es de todos; el arnés es nuestro (sesión 8).

    python -m core.agent "¿Qué día es hoy y cuánto es 17,5 % de 2.340?"

El modelo decide qué herramienta usar. El arnés decide cuántos pasos hay, qué herramientas existen y qué respuesta
vale: cada cifra tiene que venir de una herramienta (`core/verify.py`). Todo lo que pasa queda en la traza que ve el
usuario: pasos, herramientas, tokens y segundos (lo que cuesta una ejecución, sesión 6).

Las herramientas se piden y se ejecutan por MCP (`core/mcp_client.py`). Cada mensaje entre piezas queda en
`dialogue`, y `timing` separa lo que tarda el modelo de lo que tardan los mensajes (el extra de velocidad).

Con REVIEWER=on, antes de entregar, el analista manda su respuesta y sus pruebas al revisor por A2A
(`core/a2a_client.py`). Si el revisor pone objeciones, el analista corrige UNA vez y se entrega lo que haya: una sola
revisión, para no doblar el tiempo (contrato en docs/decisiones.md, §2).
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from typing import Callable

from core import a2a_client, llm, mcp_client, tools, verify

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
- Antes de decir que no tienes un dato, búscalo: `get_metric()` sin clave te dice qué datos hay (Letras, depósitos,
  cuenta, IPC) y `ecb_outlook` tiene el BCE. Solo si de verdad no está, dilo: «No he podido comprobar...».
- Para usar una herramienta, llámala. Nunca escribas la llamada en el texto de la respuesta.
- Escribe texto plano: sin Markdown, ni negritas, ni listas, ni bloques de código.
- Para el BCE (tipo de depósito, próxima reunión, hacia dónde pueden ir los tipos), usa `ecb_outlook`. Su
  predicción y su resumen de los documentos los escribió otro modelo con datos de una fecha: dilo así, con esa fecha,
  y no los presentes como tuyos.
- Ni consejos de inversión ni predicciones propias."""


def written_tool_call(text: str) -> str | None:
    """El nombre de la herramienta si el modelo ha escrito su llamada en el texto en vez de hacerla."""
    return next((name for name in WRITTEN_TOOL_CALL.findall(text) if name in tools.TOOLS), None)


def reviewer_enabled() -> bool:
    return os.environ.get("REVIEWER", "off").strip().lower() == "on"


def run(question: str, chat: Callable | None = None, max_steps: int = MAX_STEPS,
        review: Callable | None = None) -> dict:
    """Responde a `question` con el bucle de herramientas. `chat` y `review` se inyectan para los tests (modelos de
    mentira). Sin `review`, se usa el revisor por A2A si REVIEWER=on.

    Sin `chat`, cada pregunta se hace ENTERA con un solo proveedor. Si falla a mitad, la pregunta empieza de cero con
    el siguiente: pasarle a Gemini una conversación a medias con las tool_calls de gpt-oss la rechaza (sin
    thought_signature), y entonces fallaban los dos."""
    if chat is not None:
        return _run(question, chat, max_steps, review)
    providers = llm.available_providers()
    if not providers:
        raise RuntimeError("No hay clave para ningún LLM. Mira .env.example.")
    errors = []
    for provider in providers:
        try:
            return _run(question, llm.pinned(provider), max_steps, review)
        except RuntimeError as e:
            errors.append(f"{provider}: {e}")
            print(f"[agent] {provider} falla, la pregunta empieza de cero con el siguiente: {e}", file=sys.stderr,
                  flush=True)
    raise RuntimeError("Ningún LLM contesta. " + " ".join(errors))


def _run(question: str, chat: Callable, max_steps: int, review: Callable | None) -> dict:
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
    review = review or (a2a_client.send_for_review if reviewer_enabled() else None)
    reviewed = None               # el veredicto del revisor, cuando lo haya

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
            if review and reviewed is None:  # otro agente revisa antes de entregar
                reviewed = _review(review, question, answer, steps, dialogue, tokens)
                model_seconds += reviewed["model_seconds"]
                if reviewed["verdict"] == "objections":
                    reviewed["corrected"] = True
                    messages.append({"role": "assistant", "content": answer})
                    messages.append({"role": "user", "content": "El revisor ha puesto estas objeciones:\n"
                                     + "\n".join(f"- {o['claim']}: {o['reason']}" for o in reviewed["objections"])
                                     + "\nCorrige la respuesta (con las herramientas si hace falta) y vuelve a "
                                     "contestar en texto plano. Lo que esté bien, mantenlo."})
                    continue
            return _result(answer, not unsupported and not written, unsupported, steps, tokens, model, started,
                           dialogue, model_seconds, reviewed)
        retries += 1
        messages.append({"role": "assistant", "content": answer})
        messages.append({"role": "user", "content": "Estas cifras no salen de ninguna herramienta: "
                         + ", ".join(unsupported) + ". Obtenlas con una herramienta o quítalas, y vuelve a contestar."})

    return _result("No he terminado dentro del presupuesto de pasos.", False, [], steps, tokens, model, started,
                   dialogue, model_seconds, reviewed, incomplete=True)


def _review(review: Callable, question: str, answer: str, steps: list, dialogue: list, tokens: dict) -> dict:
    """Manda la propuesta al revisor y apunta la ida y la vuelta en `steps` y `dialogue`."""
    evidence = [{"tool": s["name"], "arguments": s["arguments"], "output": _parse(s["output"])}
                for s in steps if s["type"] == "tool"]
    result = review({"question": question, "answer": answer, "evidence": evidence})
    tokens["input"] += result.get("tokens", {}).get("input", 0)
    tokens["output"] += result.get("tokens", {}).get("output", 0)
    reviewed = {"verdict": result.get("verdict"), "objections": result.get("objections", []),
                "checked_by": result.get("checked_by", []), "model": result.get("model"),
                "model_seconds": result.get("model_seconds", 0), "seconds": result.get("seconds", 0),
                "protocol": result.get("protocol", "local"), "corrected": False}
    steps.append({"type": "review", "verdict": reviewed["verdict"], "objections": reviewed["objections"]})
    dialogue.append({"from": "analyst", "to": "reviewer", "protocol": reviewed["protocol"], "method": "message/send",
                     "summary": f"Propuesta con {len(evidence)} pruebas", "seconds": reviewed["seconds"],
                     "model_seconds": reviewed["model_seconds"]})
    verdict = {"approved": "Aprobada", "objections": f"{len(reviewed['objections'])} objeciones"}.get(
        reviewed["verdict"], "Sin veredicto")
    dialogue.append({"from": "reviewer", "to": "analyst", "protocol": reviewed["protocol"], "method": "result",
                     "summary": verdict, "seconds": 0})
    return reviewed


def _parse(output: str):
    try:
        return json.loads(output)
    except (json.JSONDecodeError, TypeError):
        return output


def _compact(arguments: dict) -> str:
    return ", ".join(f"{k}={json.dumps(v, ensure_ascii=False)}" for k, v in arguments.items())


def _result(answer, verified, unsupported, steps, tokens, model, started, dialogue, model_seconds, reviewed=None,
            incomplete=False) -> dict:
    total = time.time() - started
    # Lo que tardan los mensajes MCP y A2A de ida y vuelta, SIN el modelo que haya detrás (el del revisor se resta).
    transport = sum(d["seconds"] - d.get("model_seconds", 0) for d in dialogue)
    harness = max(total - model_seconds - transport, 0.0)   # el resto: Python (verificar, preparar mensajes)
    return {"answer": answer, "verified": verified, "unsupported_numbers": unsupported,
            "incomplete": incomplete, "steps": steps, "tokens": tokens, "model": model,
            "seconds": round(total, 2), "review": reviewed, "dialogue": dialogue,
            "timing": {"model_seconds": round(model_seconds, 3), "transport_seconds": round(transport, 3),
                       "harness_seconds": round(harness, 3), "total_seconds": round(total, 3),
                       "shares_pct": time_shares(model_seconds, transport, harness)}}


def time_shares(model: float, transport: float, harness: float) -> dict:
    """Qué parte del tiempo es modelo, mensajes (MCP y A2A) y el resto, en % que suman 100. La web solo lo pinta."""
    total = model + transport + harness
    if total <= 0:
        return {"model": 0.0, "transport": 0.0, "harness": 0.0}
    model_pct, transport_pct = round(model / total * 100, 1), round(transport / total * 100, 1)
    # + 0.0: 100 - 97,4 - 2,6 da -1e-14, que redondeado es -0.0 y la web pintaba «-0 %».
    return {"model": model_pct, "transport": transport_pct,
            "harness": round(100 - model_pct - transport_pct, 1) + 0.0}


if __name__ == "__main__":
    result = run(" ".join(sys.argv[1:]) or "¿Qué día es hoy?")
    print(json.dumps(result, ensure_ascii=False, indent=2))
