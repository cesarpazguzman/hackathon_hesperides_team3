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
MAX_BRIEF_CHARS = 12000  # unos 4.000 tokens: cabe en una vuelta del analista (hay test); el documento entero, no
# Los datos que van en lo esencial, compactos: el analista los necesita para explicar la predicción (Taylor, paro,
# inflación, swaps, forwards) y casi nunca pedía las secciones. Cada cifra conserva valor, unidad y periodo; la fuente
# va una vez por sección y la URL, en section=sources.
DATA_SECTIONS = ("inflation", "unemployment", "growth", "taylor", "inflation_swaps", "ois_curve")
COMPUTED_SOURCE = "Cálculo de Python con la inflación y el PIB de esta misma foto (sin fuente externa propia)"
_DROPPED = {"source", "url", "convention", "forward_convention", "curve_id", "base_index", "index_level", "maturity",
            "days", "years", "start", "end", "quadratic_loss", "points", "minus_estr_pp"}


def _compact(value: Any) -> Any:
    """Quita lo repetido o de auditoría (fuentes, URLs, convenciones, fechas de cálculo) y los estados normales."""
    if isinstance(value, list):
        return [_compact(item) for item in value]
    if not isinstance(value, dict):
        return value
    return {key: _compact(item) for key, item in value.items() if key not in _DROPPED
            and not (key == "provisional" and item is False) and not (key == "status" and item == "ok")}


def _sources(value: Any, found: list[str]) -> list[str]:
    """Las fuentes distintas de una sección, sin los parámetros de la consulta («Eurostat, une_rt_m»)."""
    if isinstance(value, dict):
        if isinstance(value.get("source"), str):
            name = value["source"].split(" (")[0]
            if name not in found:
                found.append(name)
        for item in value.values():
            _sources(item, found)
    elif isinstance(value, list):
        for item in value:
            _sources(item, found)
    return found


def _data(document: dict[str, Any]) -> dict[str, Any]:
    data = {section: _compact(document[section]) for section in DATA_SECTIONS if document.get(section) is not None}
    data["sources"] = {section: _sources(document[section], []) or [COMPUTED_SOURCE] for section in DATA_SECTIONS
                       if document.get(section) is not None}
    return data


def _markets_by_direction(document: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"venue": m["venue"], "meeting_date": m["meeting_date"], "normalized": m.get("normalized"),
             "direction_probability_pct": m["direction_probability_pct"]}
            for m in document.get("prediction_markets") or []]


def tool_view(document: dict[str, Any], section: str = "") -> dict[str, Any]:
    """Sin `section`: lo esencial (predicción y razones, resumen de los documentos, tipos y reuniones, mercados por
    dirección y los datos compactos). Con `section`: esa parte entera (fuentes, URLs, convenciones), con las notas
    fijas que hacen falta para leerla."""
    if not section:
        return {"generated_at": document["generated_at"], "notes": document["notes"][:1],
                "warnings": document["warnings"], "policy": document["policy"],
                "prediction": document["prediction"], "central_bank_texts": document["central_bank_texts"],
                "prediction_markets_by_direction": _markets_by_direction(document),
                "data": _data(document),
                "more_detail": {"sections": list(DETAIL_SECTIONS),
                                "how": "Llama otra vez a ecb_outlook con section=<una de estas> para una parte entera "
                                       "(enlaces, convenciones, curva completa, mercados por resultado)."}}
    if section not in DETAIL_SECTIONS:
        return {"error": f"No hay la sección {section!r}. Hay: {', '.join(DETAIL_SECTIONS)}."}
    if section == "notes":
        return {"generated_at": document["generated_at"], "notes": document["notes"]}
    return {"generated_at": document["generated_at"], "notes": document["notes"], section: document[section]}
