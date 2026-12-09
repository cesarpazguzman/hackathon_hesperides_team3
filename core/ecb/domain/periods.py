"""Periodos de las series: «2026-11» (mes), «2026-Q3» (trimestre) o «2026-12-08» (día).

Aritmética de calendario sin dependencias. Todo lo que compara fechas de datos pasa por aquí para que un mes o un
trimestre signifiquen lo mismo en todo el módulo.
"""

from __future__ import annotations

import calendar
import re
from datetime import date

_MONTH = re.compile(r"^(\d{4})-(\d{2})$")
_QUARTER = re.compile(r"^(\d{4})-Q([1-4])$")
_DAY = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


def _parse_month(period: str) -> tuple[int, int]:
    match = _MONTH.match(period)
    if not match:
        raise ValueError(f"No es un mes AAAA-MM: {period!r}")
    return int(match[1]), int(match[2])


def _parse_quarter(period: str) -> tuple[int, int]:
    match = _QUARTER.match(period)
    if not match:
        raise ValueError(f"No es un trimestre AAAA-Qn: {period!r}")
    return int(match[1]), int(match[2])


def shift_month(period: str, months: int) -> str:
    """«2026-11» desplazado `months` meses (negativo = hacia atrás)."""
    year, month = _parse_month(period)
    index = year * 12 + (month - 1) + months
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def shift_quarter(period: str, quarters: int) -> str:
    """«2026-Q3» desplazado `quarters` trimestres."""
    year, quarter = _parse_quarter(period)
    index = year * 4 + (quarter - 1) + quarters
    return f"{index // 4:04d}-Q{index % 4 + 1}"


def months_of_quarter(period: str) -> tuple[str, str, str]:
    """Los tres meses de un trimestre: «2026-Q3» -> («2026-07», «2026-08», «2026-09»)."""
    year, quarter = _parse_quarter(period)
    first = (quarter - 1) * 3 + 1
    return tuple(f"{year:04d}-{month:02d}" for month in range(first, first + 3))  # type: ignore[return-value]


def last_complete_quarter(month_period: str) -> str:
    """El último trimestre con sus tres meses publicados, dado el último mes con dato."""
    year, month = _parse_month(month_period)
    quarter = (month - 1) // 3 + 1
    current = f"{year:04d}-Q{quarter}"
    return current if month % 3 == 0 else shift_quarter(current, -1)


def period_end(period: str) -> date:
    """El último día al que se refiere el periodo: el dato de «2026-11» describe hasta el 30-11-2026."""
    if match := _DAY.match(period):
        return date(int(match[1]), int(match[2]), int(match[3]))
    if _MONTH.match(period):
        year, month = _parse_month(period)
        return date(year, month, calendar.monthrange(year, month)[1])
    if _QUARTER.match(period):
        year, quarter = _parse_quarter(period)
        month = quarter * 3
        return date(year, month, calendar.monthrange(year, month)[1])
    raise ValueError(f"Periodo no reconocido: {period!r}")


def add_months(day: date, months: int) -> date:
    """`day` más `months` meses de calendario; si el día no existe, el último del mes (31-01 + 1 mes = 28/29-02)."""
    index = day.year * 12 + (day.month - 1) + months
    year, month = index // 12, index % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))
