"""Los datos tal como llegan de las fuentes, ya en el idioma del dominio. Inmutables.

Ningún objeto de aquí sabe de HTTP, JSON ni archivos: los adaptadores (`infrastructure/`) los construyen y los casos
de uso (`application/`) los leen. Cada serie lleva su procedencia para que cualquier cifra derivada se pueda seguir
hasta su fuente.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum


class Status(str, Enum):
    """El estado de un dato. Nunca se inventa: si no hay dato fresco, se dice."""

    OK = "ok"            # actualizado según la política de su fuente
    STALE = "stale"      # hay dato, pero viejo o no se pudo refrescar: se usa la última copia y se avisa
    MISSING = "missing"  # no hay dato ni copia


@dataclass(frozen=True)
class Provenance:
    """De dónde sale un dato: nombre de la fuente (con el código de la serie) y URL."""

    source: str
    url: str


@dataclass(frozen=True)
class Observation:
    """Un valor de una serie en un periodo («2026-11», «2026-Q3», «2026-12-08»)."""

    period: str
    value: float
    provisional: bool = False  # p. ej. el avance de la inflación (Eurostat lo marca con «e»)


@dataclass(frozen=True)
class Series:
    """Una serie temporal ordenada por periodo, con su unidad y su procedencia."""

    key: str
    name: str
    unit: str
    observations: tuple[Observation, ...]
    provenance: Provenance

    def __post_init__(self) -> None:
        if not self.observations:
            raise ValueError(f"La serie {self.key} no tiene observaciones")
        ordered = tuple(sorted(self.observations, key=lambda o: o.period))
        object.__setattr__(self, "observations", ordered)

    def latest(self) -> Observation:
        return self.observations[-1]

    def get(self, period: str) -> Observation | None:
        return next((o for o in self.observations if o.period == period), None)


@dataclass(frozen=True)
class CurvePoint:
    """Un plazo de la curva: tipo cero en %, capitalización continua y base ACT/360."""

    tenor: str
    maturity: date
    days: int
    zero_rate_pct: float


@dataclass(frozen=True)
class ForwardPoint:
    """Tipo forward implícito entre dos plazos: ln(DF(t1) / DF(t2)) / ((t2 - t1) / 360), en %, continuo, ACT/360."""

    period: str             # «3M-6M»
    start: date
    end: date
    start_days: int
    end_days: int
    forward_rate_pct: float


@dataclass(frozen=True)
class OisCurve:
    """La curva OIS sobre el €STR en una fecha de valoración: tipos cero por plazo y forwards encadenados."""

    curve_id: str
    value_date: date
    points: tuple[CurvePoint, ...]
    provenance: Provenance
    forwards: tuple[ForwardPoint, ...] = ()


@dataclass(frozen=True)
class InflationSwapPoint:
    """Un plazo de la curva de inflación: el índice que se proyecta para el pago a `months` meses.

    Con el retraso de los swaps de inflación del euro (3 meses), el índice de referencia de un pago es el de
    `months` meses después del índice base: el de la base más el plazo.
    """

    tenor: str
    months: int
    maturity: date          # fecha de pago: valoración + plazo
    index_level: float


@dataclass(frozen=True)
class InflationSwapCurve:
    """La curva de los swaps de inflación cupón cero: el índice proyectado en una fecha de valoración."""

    curve_id: str
    value_date: date
    base_month: date        # primer día del mes del índice base (el de la valoración menos el retraso)
    base_level: float
    points: tuple[InflationSwapPoint, ...]
    provenance: Provenance


class Direction(str, Enum):
    """Hacia dónde va el tipo de depósito en una reunión. `INSUFFICIENT_DATA` solo lo usa el predictor."""

    HIKE = "hike"
    HOLD = "hold"
    CUT = "cut"
    INSUFFICIENT_DATA = "insufficient_data"


class Outcome(str, Enum):
    """Los resultados posibles de una reunión, iguales para todos los mercados de predicción."""

    CUT_LARGE = "cut_more_than_25bp"
    CUT_25 = "cut_25bp"
    HOLD = "hold"
    HIKE_25 = "hike_25bp"
    HIKE_LARGE = "hike_more_than_25bp"

    @property
    def direction(self) -> Direction:
        if self in (Outcome.CUT_LARGE, Outcome.CUT_25):
            return Direction.CUT
        return Direction.HOLD if self is Outcome.HOLD else Direction.HIKE


@dataclass(frozen=True)
class OutcomeQuote:
    """Lo que cotiza un resultado en un mercado: precios del «sí» entre 0 y 1."""

    outcome: Outcome
    bid: float | None
    ask: float | None
    last: float | None
    volume: float | None


@dataclass(frozen=True)
class MeetingMarket:
    """Un mercado de predicción sobre la decisión del BCE en una reunión concreta."""

    venue: str
    meeting_date: date
    quotes: tuple[OutcomeQuote, ...]
    provenance: Provenance


@dataclass(frozen=True)
class MeetingCalendar:
    """Las fechas de decisión de política monetaria (el segundo día de cada reunión)."""

    decision_dates: tuple[date, ...]
    provenance: Provenance

    def upcoming(self, today: date) -> tuple[date, ...]:
        return tuple(d for d in sorted(self.decision_dates) if d >= today)


class TextKind(str, Enum):
    STATEMENT = "statement"  # comunicado de la decisión (el mismo día)
    ACCOUNT = "account"      # actas de la reunión (unas semanas después)


@dataclass(frozen=True)
class CentralBankText:
    """Un texto del BCE con la fecha en que se PUBLICÓ (la que cuenta para no usar información futura)."""

    kind: TextKind
    title: str
    published: date
    url: str
    text: str
    meeting: str = ""  # «28-29 October 2026», si el texto lo dice
