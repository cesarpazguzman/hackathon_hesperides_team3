"""De la respuesta del modelo a una `Prediction` validada. O sale entera y correcta, o lanza `InvalidPrediction`.

Lo que se comprueba (y no se deja al modelo):
- JSON válido, con las claves, tipos y valores permitidos; confianza en [0, 1]; probabilidades que suman 1 (con
  margen para sus redondeos: se aceptan y se normalizan para que sumen 1 exacto, y se apunta).
- La fecha de la reunión la pone Python. Si el modelo dio otra, se corrige y se apunta.
- Cada ruta de «evidence» existe en el paquete; las que no, se descartan y se apuntan. Un motivo sin ninguna ruta
  válida se descarta entero. Si no queda ningún motivo a favor, la predicción no vale.
- Cada cifra del texto está en el paquete o en los documentos; si no, se apunta en `unverified_numbers`.
- «documents_summary» y «rationale» (para el analista) son obligatorios. Si no tienen entre 5 y 10 líneas, se apunta
  pero no se rechaza: repetir la llamada cuesta minutos y dinero, y el texto sigue valiendo.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any

from core.ecb.application.evidence import NumberIndex, path_exists
from core.ecb.domain.models import Direction
from core.ecb.domain.prediction import Argument, DirectionProbabilities, Prediction

MAX_DRIVERS = 5
MAX_COUNTERARGUMENTS = 3
PROBABILITY_TOLERANCE = 0.011   # redondeos del modelo (0,33 + 0,33 + 0,33)
BRIEF_LINES = (5, 10)           # líneas de «documents_summary» y «rationale»


class InvalidPrediction(ValueError):
    """La respuesta del modelo no cumple el contrato: no se guarda nada (nunca una predicción a medias)."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise InvalidPrediction(message)


def _text(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    _require(isinstance(value, str) and value.strip() != "", f"«{key}» tiene que ser un texto no vacío")
    return value.strip()


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _probabilities(data: Any) -> DirectionProbabilities:
    _require(isinstance(data, dict) and set(data) == {"hike", "hold", "cut"},
             "«probabilities» tiene que tener exactamente hike, hold y cut")
    _require(all(_number(v) and 0 <= v <= 1 for v in data.values()), "cada probabilidad va de 0 a 1")
    total = sum(data.values())
    _require(abs(total - 1) <= PROBABILITY_TOLERANCE, "las probabilidades tienen que sumar 1")
    # 0,94 + 0,06 + 0,01 entra en el margen, pero la web enseñaría 101 %: se reparte en proporción.
    return DirectionProbabilities(*(float(data[key]) / total for key in ("hike", "hold", "cut")))


class PredictionParser:
    def __init__(self, package: dict[str, Any], known_numbers: NumberIndex) -> None:
        self._package = package
        self._numbers = known_numbers

    def parse(self, raw: str, meeting_date: date, as_of: date, generated_at: datetime, model: str,
              notes: tuple[str, ...] = ()) -> Prediction:
        try:
            data = json.loads(raw)
        except (TypeError, json.JSONDecodeError) as error:
            raise InvalidPrediction(f"La respuesta no es JSON: {error}") from None
        _require(isinstance(data, dict), "La respuesta tiene que ser un objeto JSON")
        notes_list = list(notes)

        try:
            direction = Direction(data.get("direction"))
        except ValueError:
            raise InvalidPrediction(f"Dirección no permitida: {data.get('direction')!r}") from None

        confidence, probabilities = data.get("confidence"), data.get("probabilities")
        if direction is Direction.INSUFFICIENT_DATA:
            _require(confidence is None and probabilities is None,
                     "Con «insufficient_data», «confidence» y «probabilities» van a null")
            parsed_probabilities = None
        else:
            _require(_number(confidence) and 0 <= confidence <= 1, "«confidence» tiene que ir de 0 a 1")
            parsed_probabilities = _probabilities(probabilities)
            total = sum(probabilities.values())
            if abs(total - 1) > 1e-9:
                notes_list.append(f"Las probabilidades sumaban {total:g}; se han normalizado para que sumen 1.")
            if parsed_probabilities.most_likely() is not direction:
                notes_list.append("La dirección elegida no es la más probable según las propias probabilidades "
                                  "del modelo.")

        if data.get("meeting_date") != meeting_date.isoformat():
            notes_list.append(f"El modelo dio la reunión {data.get('meeting_date')!r}; se usa la del calendario, "
                              f"{meeting_date.isoformat()}.")

        drivers = self._arguments(data.get("drivers"), "drivers", notes_list)
        counterarguments = self._arguments(data.get("counterarguments", []), "counterarguments", notes_list)
        _require(direction is Direction.INSUFFICIENT_DATA or len(drivers) >= 1,
                 "No queda ningún motivo a favor con evidencia del paquete")
        _require(len(drivers) <= MAX_DRIVERS and len(counterarguments) <= MAX_COUNTERARGUMENTS,
                 "Demasiados motivos o contraargumentos")

        uncertainties = data.get("uncertainties", [])
        _require(isinstance(uncertainties, list) and all(isinstance(u, str) for u in uncertainties),
                 "«uncertainties» tiene que ser una lista de textos")

        summary, comparison = _text(data, "summary"), _text(data, "market_comparison")
        documents_summary, rationale = _text(data, "documents_summary"), _text(data, "rationale")
        for key, value in (("documents_summary", documents_summary), ("rationale", rationale)):
            lines = sum(1 for line in value.splitlines() if line.strip())
            if not BRIEF_LINES[0] <= lines <= BRIEF_LINES[1]:
                notes_list.append(f"«{key}» tiene {lines} líneas; se pedían entre {BRIEF_LINES[0]} y {BRIEF_LINES[1]}.")
        texts = [summary, comparison, documents_summary, rationale, *uncertainties,
                 *(a.explanation for a in drivers + counterarguments)]
        # Sus propias probabilidades (las que dio y las normalizadas) y su confianza no son cifras de memoria: puede
        # citarlas («subida del 95 %»).
        own = [] if parsed_probabilities is None else [
            v for p in (parsed_probabilities.hike, parsed_probabilities.hold, parsed_probabilities.cut,
                        *probabilities.values(), float(confidence)) for v in (p, p * 100)]
        return Prediction(
            as_of=as_of, snapshot_generated_at=generated_at, meeting_date=meeting_date, direction=direction,
            confidence=None if confidence is None else float(confidence), probabilities=parsed_probabilities,
            summary=summary, drivers=drivers, counterarguments=counterarguments, market_comparison=comparison,
            uncertainties=tuple(u.strip() for u in uncertainties), model=model,
            validation_notes=tuple(notes_list), unverified_numbers=self._numbers.including(own).unknown_in(texts),
            documents_summary=documents_summary, rationale=rationale)

    def _arguments(self, items: Any, name: str, notes: list[str]) -> tuple[Argument, ...]:
        _require(isinstance(items, list), f"«{name}» tiene que ser una lista")
        arguments = []
        for item in items:
            _require(isinstance(item, dict), f"Cada elemento de «{name}» tiene que ser un objeto")
            explanation = _text(item, "explanation")
            evidence = item.get("evidence")
            _require(isinstance(evidence, list), f"«evidence» de «{name}» tiene que ser una lista")
            valid = tuple(p for p in evidence if path_exists(self._package, p))
            dropped = [p for p in evidence if p not in valid]
            if dropped:
                notes.append(f"Rutas descartadas en «{name}» (no existen en el paquete): {dropped}")
            if valid:
                arguments.append(Argument(explanation, valid))
            else:
                notes.append(f"Se descarta un elemento de «{name}» sin ninguna ruta válida: «{explanation[:80]}»")
        return tuple(arguments)
