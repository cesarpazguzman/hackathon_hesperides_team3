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


PENDING = {"date": "pendiente", "source": "Pendiente: dato de mentira hasta descargar la fuente oficial", "url": ""}


def metrics() -> list[dict]:
    """Las tres cifras del contrato (docs/decisiones.md). Hoy, de mentira; las reales llegan con sus fuentes."""
    return [
        {"key": "treasury_bill_12m", "name": "Letras del Tesoro a 12 meses: tipo medio de la última subasta",
         "value": 2.5, "unit": "%", **PENDING},
        {"key": "deposit_12m", "name": "Depósitos a plazo nuevos de hogares: tipo medio", "value": 2.0,
         "unit": "% TAE", **PENDING},
        {"key": "cpi_yoy", "name": "IPC: variación anual", "value": 2.5, "unit": "%", **PENDING},
    ]


def build() -> dict:
    return {"title": "¿Dónde dejo mis ahorros a 12 meses?",
            "subtitle": "Letras del Tesoro, depósito o cuenta: cuánto te queda neto y después de la inflación",
            "generated": date.today().isoformat(), "metrics": metrics()}


if __name__ == "__main__":
    # newline="\n": el mismo archivo en Windows, Mac y Linux (si no, Git lo ve entero cambiado)
    OUTPUT.write_text(json.dumps(build(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Escrito {OUTPUT.relative_to(ROOT)}")
