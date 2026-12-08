"""El revisor: el segundo agente, el que revisa al analista antes de que la respuesta llegue al usuario.

Solo ve lo que le llega por A2A (`core/a2a_server.py`): la pregunta, la respuesta propuesta y las pruebas (cada
herramienta que usó el analista, con sus argumentos y su salida). Nunca el contexto del analista.

Versión 0, sin modelo: comprueba con código que cada cifra de la respuesta sale de alguna prueba (`core/verify.py`).
La versión con LLM (otro modelo, que además vigila las convenciones) llega en el siguiente PR.
"""

from __future__ import annotations

import json

from core import verify


def _as_text(value) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def check_numbers(proposal: dict) -> dict:
    """{verdict, objections}: una objeción por cada cifra de la respuesta que no sale ni de la pregunta ni de las pruebas."""
    sources = [str(proposal.get("question", ""))]
    for item in proposal.get("evidence") or []:
        sources.append(_as_text(item.get("output", "")) if isinstance(item, dict) else _as_text(item))
    unsupported = verify.unsupported_numbers(str(proposal.get("answer", "")), sources)
    objections = [{"claim": number, "reason": "Esta cifra no sale de ninguna herramienta"} for number in unsupported]
    return {"verdict": "objections" if objections else "approved", "objections": objections}


def review(proposal: dict) -> dict:
    """Lo que hace el revisor al recibir una propuesta. Hoy, solo `check_numbers`."""
    return check_numbers(proposal)
