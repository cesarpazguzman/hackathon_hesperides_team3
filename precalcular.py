"""Lo que está calculado DE ANTEMANO (pregunta 4 del tribunal). Python, sin modelo, sin tokens (sesión 6).

    python precalcular.py      descarga/lee los datos del problema, calcula y escribe datos/panel.json

La web y el agente solo LEEN datos/panel.json; no recalculan nada de esto en cada visita.
Cada cifra lleva clave, nombre, valor, unidad, fecha y fuente (regla de AGENTS.md).

PLANTILLA: hoy escribe cifras de ejemplo. Al leer el enunciado, cambiad `cifras()` por el cálculo real.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SALIDA = AQUI / "datos" / "panel.json"


def cifras() -> list[dict]:
    """Las cifras del panel. Sustituir por el cálculo real del problema."""
    return [
        {"clave": "ejemplo_a", "nombre": "Cifra de ejemplo A", "valor": 105.2, "unidad": "puntos",
         "fecha": "2026-11-30", "fuente": "Plantilla (sustituir)"},
        {"clave": "ejemplo_b", "nombre": "Cifra de ejemplo B", "valor": 98.7, "unidad": "puntos",
         "fecha": "2026-10-31", "fuente": "Plantilla (sustituir)"},
    ]


def construir() -> dict:
    return {"titulo": "Plantilla del equipo 3", "subtitulo": "Sustituir cuando salga el enunciado",
            "generado": date.today().isoformat(), "cifras": cifras()}


if __name__ == "__main__":
    SALIDA.write_text(json.dumps(construir(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Escrito {SALIDA.relative_to(AQUI)}")
