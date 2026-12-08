"""Los puertos: lo que la aplicación necesita del exterior, sin saber quién se lo da.

Un puerto por tipo de dato (principio de segregación de interfaces): un mercado de predicción no tiene que saber
dar la inflación. Los adaptadores de `infrastructure/` los implementan; los tests, con fakes. Los casos de uso y el
orquestador solo conocen estos `Protocol` (inversión de dependencias).

Regla para todo adaptador: devuelve objetos del dominio o lanza una excepción. Nunca devuelve un dato inventado ni
uno a medias sin decirlo; el orquestador decide qué hacer si una fuente falla.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Generic, Protocol, TypeVar

from core.ecb.domain.models import (
    CentralBankText, InflationSwapCurve, MeetingCalendar, MeetingMarket, OisCurve, Series,
)

T = TypeVar("T")


class AnnualInflationSource(Protocol):
    """Tasas interanuales oficiales de la inflación de la zona del euro."""

    def headline_annual_rate(self) -> Series: ...

    def core_annual_rate(self) -> Series: ...


class AdjustedPriceIndexSource(Protocol):
    """Índices de precios DESESTACIONALIZADOS (para la inflación trimestral anualizada)."""

    def headline_adjusted_index(self) -> Series: ...

    def core_adjusted_index(self) -> Series: ...


class UnemploymentSource(Protocol):
    def unemployment_rate(self) -> Series: ...


class RealGdpSource(Protocol):
    """PIB real en niveles encadenados, trimestral y desestacionalizado."""

    def real_gdp_levels(self) -> Series: ...


class PolicyRateSource(Protocol):
    def deposit_facility_rate(self) -> Series: ...


class OvernightRateSource(Protocol):
    def estr(self) -> Series: ...


class OisCurveSource(Protocol):
    def estr_ois_curve(self) -> OisCurve: ...


class InflationSwapSource(Protocol):
    """La curva de los swaps de inflación cupón cero sobre el HICP de la zona del euro (índice proyectado)."""

    def hicp_inflation_swap_curve(self) -> InflationSwapCurve: ...


class LanguageModel(Protocol):
    """Un modelo que contesta con un objeto JSON (como texto). `model` lo identifica en la predicción guardada."""

    model: str

    def complete_json(self, system: str, user: str) -> str: ...


class MeetingCalendarSource(Protocol):
    def meeting_calendar(self) -> MeetingCalendar: ...


class PredictionMarketSource(Protocol):
    """Un mercado de predicción. `venue` lo identifica en la salida («kalshi», «polymarket»)."""

    venue: str

    def ecb_meetings(self) -> tuple[MeetingMarket, ...]: ...


class CentralBankTextSource(Protocol):
    def latest_statement(self) -> CentralBankText: ...

    def latest_account(self) -> CentralBankText: ...


class Clock(Protocol):
    """La hora actual. Por puerto para que los tests sean deterministas."""

    def now(self) -> datetime: ...


@dataclass(frozen=True)
class CacheEntry(Generic[T]):
    value: T
    fetched_at: datetime


class SourceCache(Protocol):
    """Dónde se guarda la última respuesta buena de cada fuente. `value_type` dice cómo reconstruirla."""

    def load(self, key: str, value_type: Any) -> CacheEntry[Any] | None: ...

    def save(self, key: str, entry: CacheEntry[Any]) -> None: ...
