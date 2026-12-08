"""Lo que está calculado DE ANTEMANO (pregunta 4 del tribunal). Python, sin modelo, sin tokens (sesión 6).

    python -m scripts.precompute   descarga/lee los datos del problema, calcula y escribe data/panel.json

La web y el agente solo LEEN data/panel.json; no recalculan nada de esto en cada visita.
Cada cifra lleva key, name, value, unit, date y source (regla de AGENTS.md).

PLANTILLA: hoy escribe cifras de ejemplo. Al leer el enunciado, cambiad `metrics()` por el cálculo real.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "data" / "panel.json"


def metrics() -> list[dict]:
    """Las cifras del panel. Sustituir por el cálculo real del problema."""
    return [
        {"key": "example_a", "name": "Cifra de ejemplo A", "value": 105.2, "unit": "puntos",
         "date": "2026-11-30", "source": "Plantilla (sustituir)"},
        {"key": "example_b", "name": "Cifra de ejemplo B", "value": 98.7, "unit": "puntos",
         "date": "2026-10-31", "source": "Plantilla (sustituir)"},
    ]


def build() -> dict:
    return {"title": "Plantilla del equipo 3", "subtitle": "Sustituir cuando salga el enunciado",
            "generated": date.today().isoformat(), "metrics": metrics()}


if __name__ == "__main__":
    OUTPUT.write_text(json.dumps(build(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Escrito {OUTPUT.relative_to(ROOT)}")
