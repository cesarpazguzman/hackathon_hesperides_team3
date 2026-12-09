"""La predicción de la próxima decisión del BCE (la hace un modelo, Kimi; aquí solo su forma). Inmutable.

Es una OPINIÓN de un modelo sobre una foto de datos con fecha de corte `as_of`. Lleva todo lo necesario para
auditarla: con qué foto se hizo, qué modelo la hizo y qué corrigió o descartó Python al validarla.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from core.ecb.domain.models import Direction


@dataclass(frozen=True)
class Argument:
    """Un motivo a favor o en contra, con las rutas del paquete que lo sostienen (ya comprobadas)."""

    explanation: str
    evidence: tuple[str, ...]


@dataclass(frozen=True)
class DirectionProbabilities:
    """Probabilidades que da el modelo a cada dirección. Suman 1 (comprobado). No están calibradas."""

    hike: float
    hold: float
    cut: float

    def most_likely(self) -> Direction:
        ranked = sorted(((self.hike, Direction.HIKE), (self.hold, Direction.HOLD), (self.cut, Direction.CUT)),
                        key=lambda item: item[0], reverse=True)
        return ranked[0][1]


@dataclass(frozen=True)
class Prediction:
    as_of: date                          # fecha de corte de la foto con la que se hizo
    snapshot_generated_at: datetime
    meeting_date: date | None            # la pone Python (policy.next_meetings[0]), no el modelo
    direction: Direction
    confidence: float | None
    probabilities: DirectionProbabilities | None
    summary: str
    drivers: tuple[Argument, ...]
    counterarguments: tuple[Argument, ...]
    market_comparison: str
    uncertainties: tuple[str, ...]
    model: str                           # p. ej. «kimi-k3.1-pro»; «python» si no hizo falta llamar al modelo
    validation_notes: tuple[str, ...] = ()   # lo que Python corrigió o descartó (rutas, documentos, fecha)
    unverified_numbers: tuple[str, ...] = ()  # cifras del texto que no están en el paquete ni en los documentos
    # Para el analista (data/ecb/analyst.json), entre 5 y 10 líneas cada uno. Vacíos en predicciones anteriores.
    documents_summary: str = ""          # lo relevante del comunicado y las actas (en lugar de sus textos)
    rationale: str = ""                  # las razones de la predicción
