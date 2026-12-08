"""La predicción del día: se hace como mucho una vez al día, se guarda y se sirve con su estado.

La predicción NO se hace mientras el usuario pregunta (el modelo razona durante decenas de segundos): la lanza
`python -m core.ecb.predict` al refrescar la foto del día, y el analista y el revisor leen la copia guardada.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from core.ecb.application.ports import CacheEntry, Clock, SourceCache
from core.ecb.application.use_cases.predict import PYTHON_MODEL, PredictNextDecision
from core.ecb.domain.models import CentralBankText, Status
from core.ecb.domain.prediction import Prediction

PREDICTION_KEY = "ecb_prediction"


@dataclass(frozen=True)
class PredictionView:
    """La predicción guardada, juzgada hoy: estado y avisos para quien la lea."""

    prediction: Prediction | None
    status: Status
    fetched_at: datetime | None
    warnings: tuple[str, ...] = ()


class DailyPrediction:
    def __init__(self, predictor: PredictNextDecision | None, cache: SourceCache, clock: Clock,
                 max_age_days: int) -> None:
        self._predictor = predictor
        self._cache = cache
        self._clock = clock
        self._max_age_days = max_age_days

    def latest(self) -> CacheEntry[Prediction] | None:
        try:
            return self._cache.load(PREDICTION_KEY, Prediction)
        except Exception as error:  # noqa: BLE001 - una copia ilegible es como no tener copia
            print(f"[ecb] predicción guardada ilegible: {error}", file=sys.stderr, flush=True)
            return None

    def run(self, package: dict[str, Any], documents: tuple[CentralBankText, ...], as_of: date,
            generated_at: datetime, force: bool = False) -> Prediction:
        """Una vez al día. Si el modelo falla, lanza la excepción y la copia anterior sigue guardada."""
        cached = self.latest()
        if not force and cached is not None and cached.value.as_of == as_of:
            return cached.value
        if self._predictor is None:
            raise RuntimeError("No hay modelo configurado (falta KIMI_API_KEY)")
        prediction = self._predictor.execute(package, documents, as_of, generated_at)
        if prediction.model != PYTHON_MODEL:   # «faltan datos» no se guarda: se reintenta cuando lleguen
            self._cache.save(PREDICTION_KEY, CacheEntry(prediction, self._clock.now()))
        return prediction

    def view(self) -> PredictionView:
        entry = self.latest()
        if entry is None:
            return PredictionView(None, Status.MISSING, None, ("No hay ninguna predicción guardada.",))
        prediction, today = entry.value, self._clock.now().date()
        if prediction.meeting_date is not None and prediction.meeting_date < today:
            return PredictionView(None, Status.MISSING, entry.fetched_at, (
                f"La predicción guardada era para la reunión del {prediction.meeting_date.isoformat()}, que ya "
                "pasó: no se muestra.",))
        age = (today - prediction.as_of).days
        if age > self._max_age_days:
            return PredictionView(prediction, Status.STALE, entry.fetched_at, (
                f"La predicción se hizo con datos del {prediction.as_of.isoformat()} ({age} días).",))
        warnings = ()
        if prediction.unverified_numbers:
            warnings = ("La predicción contiene cifras que no están en los datos que recibió el modelo: "
                        f"{', '.join(prediction.unverified_numbers)}. No las uses como dato.",)
        return PredictionView(prediction, Status.OK, entry.fetched_at, warnings)
