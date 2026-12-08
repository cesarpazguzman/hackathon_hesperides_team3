"""El bucle: mira, decide, actúa, comprueba (sesión 2). El modelo es de todos; el arnés es nuestro (sesión 8).

    python agente.py "¿Qué día es hoy y cuánto es 17,5 % de 2.340?"

El modelo decide qué herramienta usar. El arnés decide cuántos pasos hay, qué herramientas existen y qué respuesta
vale: cada cifra tiene que venir de una herramienta (`verificar.py`). Todo lo que pasa queda en la traza que ve el
usuario: pasos, herramientas, tokens y segundos (lo que cuesta una ejecución, sesión 6).
"""

from __future__ import annotations

import json
import sys
import time
from typing import Callable

import herramientas
import modelos
import verificar

MAX_PASOS = 8          # presupuesto: si se acaba, se entrega lo que haya marcado como incompleto
MAX_REINTENTOS = 1     # veces que se devuelve una respuesta con cifras sin respaldo

SISTEMA = """Eres el asistente de este producto. Contestas en español, claro y breve, a alguien que no es experto.
Reglas:
- Los datos salen SOLO de las herramientas. No uses cifras que recuerdes.
- Toda cuenta, con la herramienta `calcular`. No calcules de cabeza.
- Si no sabes qué día es, usa `hoy`.
- Cada cifra lleva su unidad y, si la tiene, su fecha y su fuente.
- Si no puedes comprobar algo, dilo: «No he podido comprobar...».
- Ni consejos de inversión ni predicciones."""


def investigar(pregunta: str, conversar: Callable = modelos.conversar, max_pasos: int = MAX_PASOS) -> dict:
    """Responde a `pregunta` con el bucle de herramientas. `conversar` se inyecta para los tests (modelo de mentira)."""
    inicio = time.time()
    mensajes = [{"role": "system", "content": SISTEMA}, {"role": "user", "content": pregunta}]
    fuentes = [pregunta]          # lo que cuenta como respaldo de una cifra
    pasos: list[dict] = []
    tokens = {"entrada": 0, "salida": 0}
    reintentos = 0
    modelo = None

    for _ in range(max_pasos):
        vuelta = conversar(mensajes, herramientas.para_openai())
        modelo = vuelta["modelo"]
        tokens["entrada"] += vuelta["tokens_entrada"]
        tokens["salida"] += vuelta["tokens_salida"]
        mensaje = vuelta["mensaje"]
        llamadas = mensaje.get("tool_calls") or []

        if llamadas:  # actúa
            mensajes.append({"role": "assistant", "content": mensaje.get("content") or "", "tool_calls": llamadas})
            for llamada in llamadas:
                nombre = llamada["function"]["name"]
                try:
                    argumentos = json.loads(llamada["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    argumentos = {}
                salida = herramientas.ejecutar(nombre, argumentos)
                fuentes.append(salida)
                pasos.append({"tipo": "herramienta", "nombre": nombre, "argumentos": argumentos, "salida": salida})
                mensajes.append({"role": "tool", "tool_call_id": llamada.get("id", nombre), "content": salida})
            continue

        respuesta = (mensaje.get("content") or "").strip()
        fallan = verificar.sin_respaldo(respuesta, fuentes)  # comprueba
        pasos.append({"tipo": "respuesta", "texto": respuesta, "cifras_sin_respaldo": fallan})
        if not fallan or reintentos >= MAX_REINTENTOS:
            return _final(respuesta, not fallan, fallan, pasos, tokens, modelo, inicio)
        reintentos += 1
        mensajes.append({"role": "assistant", "content": respuesta})
        mensajes.append({"role": "user", "content": "Estas cifras no salen de ninguna herramienta: " + ", ".join(fallan)
                         + ". Obtenlas con una herramienta o quítalas, y vuelve a contestar."})

    return _final("No he terminado dentro del presupuesto de pasos.", False, [], pasos, tokens, modelo, inicio,
                  incompleta=True)


def _final(respuesta, verificada, fallan, pasos, tokens, modelo, inicio, incompleta=False) -> dict:
    return {"respuesta": respuesta, "verificada": verificada, "cifras_sin_respaldo": fallan,
            "incompleta": incompleta, "pasos": pasos, "tokens": tokens, "modelo": modelo,
            "segundos": round(time.time() - inicio, 2)}


if __name__ == "__main__":
    resultado = investigar(" ".join(sys.argv[1:]) or "¿Qué día es hoy?")
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
