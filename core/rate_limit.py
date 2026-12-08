"""Si el enlace lo encuentra un bot (sesión 7): límite por IP y tope diario de llamadas al LLM.

En memoria: cada instancia serverless de Vercel lleva su cuenta. Es un freno, no una garantía; la garantía es el
límite de gasto del proveedor (Groq/Gemini gratis) y que la clave vive en las variables de entorno de Vercel.
"""

from __future__ import annotations

import os
import time
from collections import defaultdict, deque

PER_MINUTE = int(os.environ.get("RATE_LIMIT_PER_MINUTE", "6"))
PER_DAY = int(os.environ.get("RATE_LIMIT_PER_DAY", "300"))

_recent: dict[str, deque] = defaultdict(deque)
_day = {"date": "", "used": 0}


def allow(ip: str, now: float | None = None) -> tuple[bool, str]:
    """(True, "") si esta IP puede gastar una llamada más; (False, motivo) si no."""
    now = time.time() if now is None else now
    today = time.strftime("%Y-%m-%d", time.gmtime(now))
    if _day["date"] != today:
        _day.update(date=today, used=0)
    if _day["used"] >= PER_DAY:
        return False, "Se ha alcanzado el límite diario de preguntas. Vuelve mañana."
    queue = _recent[ip]
    while queue and now - queue[0] > 60:
        queue.popleft()
    if len(queue) >= PER_MINUTE:
        return False, f"Demasiadas preguntas seguidas: máximo {PER_MINUTE} por minuto."
    queue.append(now)
    _day["used"] += 1
    return True, ""


def reset() -> None:
    _recent.clear()
    _day.update(date="", used=0)
