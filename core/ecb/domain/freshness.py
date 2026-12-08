"""Cuándo se refresca una fuente y cuándo su dato se considera viejo. Python puro.

Dos preguntas distintas:
- ¿Hay que volver a pedirlo? Una vez al día natural (UTC) para todas las fuentes (decisión del equipo).
- ¿El dato es viejo? Depende de cada fuente: la curva se publica a diario; el PIB, cada trimestre.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class FreshnessPolicy:
    max_age_days: int   # días entre el final del periodo del dato y hoy a partir de los cuales se avisa

    def needs_refresh(self, fetched_at: datetime | None, now: datetime) -> bool:
        return fetched_at is None or fetched_at.date() < now.date()

    def is_outdated(self, as_of: date, today: date) -> bool:
        return (today - as_of).days > self.max_age_days
