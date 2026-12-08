"""Los resultados de los cálculos: cada cifra con su unidad y el periodo al que se refiere. Inmutables.

Unidades: «%» para niveles y tasas, «pp» (puntos porcentuales) para variaciones de una tasa. Un paro que pasa del
6,3 % al 6,6 % sube 0,3 pp, no un 0,3 %.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from core.ecb.domain.models import Direction, Outcome

PERCENT = "%"
PERCENTAGE_POINTS = "pp"
SQUARED_PERCENTAGE_POINTS = "pp²"


@dataclass(frozen=True)
class Measure:
    """Una cifra calculada: valor sin redondear, unidad y periodo de referencia."""

    value: float
    unit: str
    period: str
    provisional: bool = False


@dataclass(frozen=True)
class InflationMeasures:
    """Una medida de inflación (general o subyacente): nivel interanual, trimestral anualizada y su variación."""

    annual_rate: Measure
    annual_rate_change_3m: Measure | None
    annual_rate_change_12m: Measure | None
    annualized_3m: Measure | None          # (I_t / I_t-3)^4 - 1, índice desestacionalizado
    annualized_3m_change: Measure | None   # frente al trimestre anterior (t-3)


@dataclass(frozen=True)
class InflationReport:
    """Las dos medidas que mira el BCE. Cualquiera puede faltar si su fuente no responde."""

    headline: InflationMeasures | None
    core: InflationMeasures | None


@dataclass(frozen=True)
class UnemploymentMeasures:
    """Paro: último mes, media del último trimestre completo, media de 12 meses y sus variaciones."""

    latest_month: Measure
    quarter_average: Measure | None
    quarter_change: Measure | None            # frente al trimestre anterior
    quarter_change_year: Measure | None       # frente al mismo trimestre del año anterior
    annual_average: Measure | None            # 12 meses que acaban con el último trimestre completo
    annual_change: Measure | None             # frente a los 12 meses anteriores


@dataclass(frozen=True)
class GrowthMeasures:
    """PIB real: crecimiento del último trimestre, anualizado, y su distancia al crecimiento de largo plazo."""

    quarter_on_quarter: Measure
    annualized: Measure
    gap_to_trend: Measure


@dataclass(frozen=True)
class TaylorBand:
    """La regla de Taylor (variante con brecha de crecimiento) para una medida de inflación y tres r*."""

    inflation_measure: str    # "headline" | "core"
    inflation_horizon: str    # "annual" | "annualized_3m"
    inflation: Measure
    growth: Measure
    low: float                # con r* bajo
    central: float
    high: float
    distance_to_policy_rate: float | None   # central - tipo de depósito, en pp


@dataclass(frozen=True)
class InflationExpectation:
    """Lo que descuentan los swaps de inflación para un plazo, frente al objetivo del BCE.

    El periodo de las tres medidas es el de los índices que se comparan («2026-09/2027-03»), no el de hoy.
    """

    tenor: str
    years: float
    implied: Measure          # % anual, capitalización continua
    gap_to_target: Measure    # pp: implícita - objetivo (con signo, para saber hacia dónde)
    loss: Measure             # pp²: (implícita - objetivo)²


@dataclass(frozen=True)
class MarketProbability:
    """La probabilidad de un resultado, normalizada para que los de la reunión sumen 1."""

    outcome: Outcome
    probability: float
    price: float | None
    bid: float | None
    ask: float | None
    volume: float | None


@dataclass(frozen=True)
class MeetingOdds:
    """Lo que descuenta un mercado de predicción para una reunión."""

    venue: str
    meeting_date: date
    probabilities: tuple[MarketProbability, ...]
    url: str

    def by_direction(self) -> dict[Direction, float]:
        """Probabilidad de subir, mantener o bajar: suma de los resultados de cada dirección (ya normalizados)."""
        totals = {Direction.HIKE: 0.0, Direction.HOLD: 0.0, Direction.CUT: 0.0}
        for p in self.probabilities:
            totals[p.outcome.direction] += p.probability
        return totals


@dataclass(frozen=True)
class CurveSpread:
    """Un tramo forward de la curva OIS frente a los tipos de hoy, en pp. Positivo: descuenta tipos más altos."""

    period: str
    minus_deposit_rate: float | None
    minus_estr: float | None
