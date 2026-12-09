"""Caso de uso: la predicción de la próxima decisión del BCE a partir del paquete del día.

1. Corte (control de fugas): solo se predicen reuniones POSTERIORES a la fecha de corte. El mismo día de una
   reunión, su resultado puede estar ya publicado (comunicado, mercados al 99 %): esa reunión y sus mercados salen
   del paquete y el objetivo pasa a ser la siguiente. Solo entran los documentos publicados hasta la fecha de corte y
   antes de la reunión que se predice; los que no, salen también del paquete (ni siquiera su fecha o su título).
2. Comprobaciones previas en Python (sin gastar tokens): sin próxima reunión o sin tipo de depósito vigente y al día,
   la respuesta es «insufficient_data» y no se llama al modelo.
3. Llamada al modelo y validación estricta de su respuesta (`PredictionParser`).
"""

from __future__ import annotations

import copy
from dataclasses import replace
from datetime import date, datetime
from typing import Any

from core.ecb.application.evidence import NumberIndex
from core.ecb.application.ports import LanguageModel
from core.ecb.application.prediction_parser import PredictionParser
from core.ecb.application.prediction_prompt import SYSTEM_PROMPT, user_message
from core.ecb.domain.models import CentralBankText, Direction, Status, TextKind
from core.ecb.domain.prediction import Prediction
from core.ecb.domain.texts import SectionFocus

PYTHON_MODEL = "python"


def missing_inputs(package: dict[str, Any]) -> tuple[str, ...]:
    """Lo que impide predecir. Vacío si se puede llamar al modelo."""
    policy = package.get("policy") or {}
    reasons = []
    if not policy.get("next_meetings"):
        reasons.append("No hay fecha de la próxima reunión (policy.next_meetings).")
    deposit = policy.get("deposit_facility_rate")
    if deposit is None:
        reasons.append("No hay tipo de depósito vigente (policy.deposit_facility_rate).")
    elif deposit.get("status") != Status.OK.value:
        reasons.append(f"El tipo de depósito no está al día (status «{deposit.get('status')}», periodo "
                       f"{deposit.get('period')}).")
    return tuple(reasons)


def admissible_documents(documents: tuple[CentralBankText, ...], as_of: date,
                         meeting_date: date) -> tuple[tuple[CentralBankText, ...], tuple[str, ...]]:
    """Solo textos publicados hasta la fecha de corte y antes de la reunión que se predice."""
    kept, notes = [], []
    for doc in documents:
        if doc.published <= as_of and doc.published < meeting_date:
            kept.append(doc)
        else:
            notes.append(f"Documento excluido por fecha («{doc.title}», publicado el {doc.published.isoformat()}; "
                         f"corte {as_of.isoformat()}, reunión {meeting_date.isoformat()}).")
    return tuple(kept), tuple(notes)


def cut_off(package: dict[str, Any], as_of: date) -> dict[str, Any]:
    """Copia del paquete sin las reuniones (ni sus mercados) de la fecha de corte o anteriores."""
    cut = copy.deepcopy(package)
    policy = cut.get("policy") or {}
    policy["next_meetings"] = [m for m in policy.get("next_meetings") or [] if date.fromisoformat(m) > as_of]
    cut["prediction_markets"] = [m for m in cut.get("prediction_markets") or []
                                 if date.fromisoformat(m["meeting_date"]) > as_of]
    return cut


def _drop_excluded_texts(package: dict[str, Any], documents: tuple[CentralBankText, ...],
                         kept: tuple[CentralBankText, ...]) -> None:
    texts = package.get("central_bank_texts") or {}
    for doc in documents:
        if doc not in kept:
            texts[doc.kind.value] = None


class PredictNextDecision:
    def __init__(self, model: LanguageModel, account_focus: SectionFocus | None = None) -> None:
        self._model = model
        self._account_focus = account_focus

    def _focus(self, documents: tuple[CentralBankText, ...]) -> tuple[tuple[CentralBankText, ...], tuple[str, ...]]:
        if self._account_focus is None:
            return documents, ()
        focused, notes = [], []
        for doc in documents:
            if doc.kind is TextKind.ACCOUNT:
                text, note = self._account_focus.apply(doc.text)
                focused.append(replace(doc, text=text))
                notes.append(f"Actas enviadas al modelo: {note}.")
            else:
                focused.append(doc)
        return tuple(focused), tuple(notes)

    def execute(self, package: dict[str, Any], documents: tuple[CentralBankText, ...], as_of: date,
                generated_at: datetime) -> Prediction:
        package = cut_off(package, as_of)
        reasons = missing_inputs(package)
        if reasons:
            return _insufficient(reasons, as_of, generated_at, package)
        meeting_date = date.fromisoformat(package["policy"]["next_meetings"][0])
        kept, notes = admissible_documents(documents, as_of, meeting_date)
        _drop_excluded_texts(package, documents, kept)
        kept, focus_notes = self._focus(kept)
        notes = notes + focus_notes
        raw = self._model.complete_json(SYSTEM_PROMPT, user_message(as_of, package, kept))
        parser = PredictionParser(package, NumberIndex([package, *(d.text for d in kept)]))
        return parser.parse(raw, meeting_date, as_of, generated_at, self._model.model, notes)


def _insufficient(reasons: tuple[str, ...], as_of: date, generated_at: datetime,
                  package: dict[str, Any]) -> Prediction:
    meetings = (package.get("policy") or {}).get("next_meetings") or []
    return Prediction(
        as_of=as_of, snapshot_generated_at=generated_at,
        meeting_date=date.fromisoformat(meetings[0]) if meetings else None,
        direction=Direction.INSUFFICIENT_DATA, confidence=None, probabilities=None,
        summary="No hay datos suficientes para estimar la próxima decisión: " + " ".join(reasons),
        drivers=(), counterarguments=(), market_comparison="No se ha llamado al modelo.",
        uncertainties=reasons, model=PYTHON_MODEL, rationale="\n".join(reasons))
