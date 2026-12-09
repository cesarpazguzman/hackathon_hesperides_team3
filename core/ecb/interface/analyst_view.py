"""Lo que recibe el analista con la herramienta `ecb_outlook` (data/ecb/analyst.json). Lo monta Python.

- Los DATOS, tal cual: el mismo paquete que recibió Kimi (sin tiempos de descarga ni extractos). Ninguna cifra pasa
  por el modelo.
- Los textos del BCE, RESUMIDOS: de cada documento queda su título, fecha y enlace, y en lugar de los textos, el
  resumen de 5 a 10 líneas que escribió Kimi (`documents_summary`).
- La PREDICCIÓN de Kimi: dirección, probabilidades y sus razones en 5 a 10 líneas (`rationale`), con su estado
  (ok, stale o missing) y el aviso de que es la opinión de un modelo.
"""

from __future__ import annotations

from typing import Any

from core.ecb.application.daily_prediction import PredictionView
from core.ecb.application.outlook import Outlook
from core.ecb.interface.predictor_package import predictor_package
from core.ecb.interface.presenter import prediction_section

ANALYST_NOTE = ("Datos calculados por Python, cada uno con su fecha, su fuente y su estado (ok, stale o missing). "
                "«central_bank_texts.summary» y «prediction» los escribió un modelo (Kimi) con los datos de su "
                "«as_of»: son opinión, no dato ni consejo. Si citas una cifra, que sea de los datos.")
SUMMARY_NOTE = "Resumen de un modelo; el texto completo de cada documento está en su «url»."


def _summary(view: PredictionView) -> dict[str, Any] | None:
    p = view.prediction
    if p is None or not p.documents_summary:
        return None
    return {"text": p.documents_summary, "written_by": p.model, "as_of": p.as_of.isoformat(), "note": SUMMARY_NOTE}


def _prediction(view: PredictionView) -> dict[str, Any]:
    """La de `present`, sin lo que es para auditar (rutas de evidencia, notas de validación): eso gasta tokens."""
    full = prediction_section(view)
    keep = ("status", "warnings", "note", "as_of", "made_at", "model", "meeting_date", "direction", "confidence",
            "probabilities", "rationale", "unverified_numbers")
    return {key: full[key] for key in keep if key in full}


def analyst_document(outlook: Outlook, view: PredictionView) -> dict[str, Any]:
    document = predictor_package(outlook)
    document["notes"] = [ANALYST_NOTE, *document["notes"]]
    texts = document["central_bank_texts"]
    document["central_bank_texts"] = {**texts, "summary": _summary(view)}
    document["prediction"] = _prediction(view)
    return document
