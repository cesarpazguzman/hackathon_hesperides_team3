"""Si el enlace lo encuentra un bot (sesión 7): límite por IP y tope diario de llamadas al LLM.

En memoria: cada instancia serverless de Vercel lleva su cuenta. Es un freno, no una garantía; la garantía es el
límite de gasto del proveedor (Groq/Gemini gratis) y que la clave vive en las variables de entorno de Vercel.
"""

from __future__ import annotations

import os
import time
from collections import defaultdict, deque

POR_MINUTO = int(os.environ.get("LIMITE_POR_MINUTO", "6"))
POR_DIA = int(os.environ.get("LIMITE_DIARIO", "300"))

_recientes: dict[str, deque] = defaultdict(deque)
_dia = {"fecha": "", "usadas": 0}


def permitir(ip: str, ahora: float | None = None) -> tuple[bool, str]:
    """(True, "") si esta IP puede gastar una llamada más; (False, motivo) si no."""
    ahora = time.time() if ahora is None else ahora
    hoy = time.strftime("%Y-%m-%d", time.gmtime(ahora))
    if _dia["fecha"] != hoy:
        _dia.update(fecha=hoy, usadas=0)
    if _dia["usadas"] >= POR_DIA:
        return False, "Se ha alcanzado el límite diario de preguntas. Vuelve mañana."
    cola = _recientes[ip]
    while cola and ahora - cola[0] > 60:
        cola.popleft()
    if len(cola) >= POR_MINUTO:
        return False, f"Demasiadas preguntas seguidas: máximo {POR_MINUTO} por minuto."
    cola.append(ahora)
    _dia["usadas"] += 1
    return True, ""


def reiniciar() -> None:
    _recientes.clear()
    _dia.update(fecha="", usadas=0)
