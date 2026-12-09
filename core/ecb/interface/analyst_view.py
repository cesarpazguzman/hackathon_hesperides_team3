"""Lo que recibe el analista con la herramienta `ecb_outlook` (data/ecb/analyst.json). Lo monta Python.

- Los DATOS, tal cual: el mismo paquete que recibió Kimi (sin tiempos de descarga ni extractos). Ninguna cifra pasa
  por el modelo.
- Los textos del BCE, RESUMIDOS: de cada documento queda su título, fecha y enlace, y en lugar de los textos, el
  resumen de 5 a 10 líneas que escribió Kimi (`documents_summary`).
- La PREDICCIÓN de Kimi: dirección, probabilidades (en tanto por uno y en %) y sus razones en 5 a 10 líneas (`rationale`), con su estado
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
    """La de `present`, sin lo que es para auditar (rutas de evidencia, notas de validación): eso gasta tokens.

    Con las probabilidades y la confianza también en %: el analista escribe «94 %» y el verificador de cifras
    (core/verify.py) no lo reconocía en «0.94», así que lo quitaba y citaba los mercados en su lugar (09/12/2026)."""
    full = prediction_section(view)
    keep = ("status", "warnings", "note", "as_of", "made_at", "model", "meeting_date", "direction", "confidence",
            "probabilities", "rationale", "unverified_numbers")
    prediction = {key: full[key] for key in keep if key in full}
    if full.get("probabilities"):
        prediction["probabilities_pct"] = {key: round(value * 100, 1) for key, value in full["probabilities"].items()}
        prediction["confidence_pct"] = round(full["confidence"] * 100, 1)
    return prediction


def analyst_document(outlook: Outlook, view: PredictionView) -> dict[str, Any]:
    document = predictor_package(outlook)
    document["notes"] = [ANALYST_NOTE, *document["notes"]]
    texts = document["central_bank_texts"]
    document["central_bank_texts"] = {**texts, "summary": _summary(view)}
    document["prediction"] = _prediction(view)
    return document


# ---------- lo que devuelve la herramienta `ecb_outlook` ----------
# El documento entero son unos 30.000 caracteres (~10.000 tokens) y el analista lo reenvía al modelo en cada vuelta:
# Groq lo rechaza por tamaño. Por eso la herramienta da lo esencial y el detalle de cada parte cuando se pide.
DETAIL_SECTIONS = ("ois_curve", "inflation_swaps", "inflation", "unemployment", "growth", "taylor",
                   "prediction_markets", "sources", "notes")
MAX_BRIEF_CHARS = 9000   # unos 3.000 tokens: cabe con holgura en una vuelta del analista (hay test)


def _markets_by_direction(document: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"venue": m["venue"], "meeting_date": m["meeting_date"], "normalized": m.get("normalized"),
             "direction_probability_pct": m["direction_probability_pct"]}
            for m in document.get("prediction_markets") or []]


def tool_view(document: dict[str, Any], section: str = "") -> dict[str, Any]:
    """Sin `section`: lo esencial (predicción y razones, resumen de los documentos, tipos y reuniones, mercados por
    dirección). Con `section`: esa parte del documento, con las notas fijas que hacen falta para leerla."""
    if not section:
        return {"generated_at": document["generated_at"], "notes": document["notes"][:1],
                "warnings": document["warnings"], "policy": document["policy"],
                "prediction": document["prediction"], "central_bank_texts": document["central_bank_texts"],
                "prediction_markets_by_direction": _markets_by_direction(document),
                "more_detail": {"sections": list(DETAIL_SECTIONS),
                                "how": "Llama otra vez a ecb_outlook con section=<una de estas> si la necesitas."}}
    if section not in DETAIL_SECTIONS:
        return {"error": f"No hay la sección {section!r}. Hay: {', '.join(DETAIL_SECTIONS)}."}
    if section == "notes":
        return {"generated_at": document["generated_at"], "notes": document["notes"]}
    return {"generated_at": document["generated_at"], "notes": document["notes"], section: document[section]}
