"""El bucle: mira, decide, actúa, comprueba (sesión 2). El modelo es de todos; el arnés es nuestro (sesión 8).

    python -m core.agent "¿Qué día es hoy y cuánto es 17,5 % de 2.340?"

El modelo decide qué herramienta usar. El arnés decide cuántos pasos hay, qué herramientas existen y qué respuesta
vale: cada cifra tiene que venir de una herramienta (`core/verify.py`). Todo lo que pasa queda en la traza que ve el
usuario: pasos, herramientas, tokens y segundos (lo que cuesta una ejecución, sesión 6).
"""

from __future__ import annotations

import json
import re
import sys
import time
from typing import Callable

from core import llm, tools, verify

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

    for _ in range(max_steps):
        turn = chat(messages, tools.as_openai())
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
                output = tools.run(name, arguments)
                sources.append(output)
                steps.append({"type": "tool", "name": name, "arguments": arguments, "output": output})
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
            return _result(answer, not unsupported and not written, unsupported, steps, tokens, model, started)
        retries += 1
        messages.append({"role": "assistant", "content": answer})
        messages.append({"role": "user", "content": "Estas cifras no salen de ninguna herramienta: "
                         + ", ".join(unsupported) + ". Obtenlas con una herramienta o quítalas, y vuelve a contestar."})

    return _result("No he terminado dentro del presupuesto de pasos.", False, [], steps, tokens, model, started,
                   incomplete=True)


def _result(answer, verified, unsupported, steps, tokens, model, started, incomplete=False) -> dict:
    return {"answer": answer, "verified": verified, "unsupported_numbers": unsupported,
            "incomplete": incomplete, "steps": steps, "tokens": tokens, "model": model,
            "seconds": round(time.time() - started, 2)}


if __name__ == "__main__":
    result = run(" ".join(sys.argv[1:]) or "¿Qué día es hoy?")
    print(json.dumps(result, ensure_ascii=False, indent=2))
