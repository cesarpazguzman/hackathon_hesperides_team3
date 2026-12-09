"""Adaptadores de Eurex Clearing: curvas de los precios de liquidación OTC (OIS sobre el €STR y swaps de inflación).

La página es fija pero el CSV cambia cada día (`.../settlement-prices_AAAAMMDD.csv`), así que primero se lee la
página y se toma el enlace con la fecha más reciente. El CSV trae todas las curvas de todas las divisas (~64 MB),
ordenadas por nombre: se lee por líneas y se deja de leer cuando termina el bloque de la curva pedida. La curva OIS
acaba hacia el 25 % del archivo (3-7 s); la de inflación, hacia el 56 %.

Columnas: Value DateTime, Curve ID, Maturity Offset (días desde la valoración), Maturity Date, Value Type, Value, ...
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from urllib.parse import urljoin

from core.ecb.domain.curve import forward_points, tenor_points
from core.ecb.domain.models import InflationSwapCurve, InflationSwapPoint, OisCurve, Provenance
from core.ecb.domain.periods import add_months
from core.ecb.infrastructure.http import HttpGateway

CSV_LINK = re.compile(r'href="([^"]+?settlement-prices_(\d{8})\.csv)"')
ZERO_RATE, DISCOUNT_FACTOR = "Z", "S"
INDEX_LEVEL = "S"   # en las curvas de inflación, la columna «S» es el nivel del índice proyectado


@dataclass(frozen=True)
class CurveRow:
    offset_days: int
    maturity: date
    value_type: str
    value: float


@dataclass(frozen=True)
class CurveBlock:
    """Las filas de una curva en el archivo del día."""

    csv_url: str
    value_date: date
    rows: tuple[CurveRow, ...]

    def values(self, value_type: str) -> dict[int, CurveRow]:
        return {row.offset_days: row for row in self.rows if row.value_type == value_type}


class EurexSettlementPrices:
    """El archivo de precios de liquidación del día: dónde está y cómo leer el bloque de una curva."""

    def __init__(self, http: HttpGateway, page_url: str) -> None:
        self._http = http
        self._page_url = page_url

    def read_curve(self, curve_id: str) -> CurveBlock:
        csv_url = self._latest_csv_url()
        rows: list[CurveRow] = []
        value_date: date | None = None
        for line in self._http.stream_lines(csv_url):
            parts = line.rstrip("\r\n").split(",")
            if len(parts) < 6 or parts[1] != curve_id:
                if rows:
                    break   # el bloque de la curva ha terminado: no hace falta leer el resto del archivo
                continue
            value_date = value_date or date.fromisoformat(parts[0][:10])
            rows.append(CurveRow(int(parts[2]), date.fromisoformat(parts[3][:10]), parts[4], float(parts[5])))
        if value_date is None:
            raise ValueError(f"El archivo de Eurex no trae la curva {curve_id}")
        return CurveBlock(csv_url, value_date, tuple(rows))

    def _latest_csv_url(self) -> str:
        page = self._http.get(self._page_url).decode("utf-8", errors="replace")
        links = CSV_LINK.findall(page)
        if not links:
            raise ValueError("La página de Eurex no enlaza ningún archivo de precios de liquidación")
        path, _ = max(links, key=lambda link: link[1])
        return urljoin(self._page_url, path)


class EurexOisCurve:
    """OisCurveSource."""

    def __init__(self, http: HttpGateway, page_url: str, curve_id: str, tenors_months: dict[str, int],
                 forward_step_months: int, forward_horizon_months: int) -> None:
        self._file = EurexSettlementPrices(http, page_url)
        self._curve_id = curve_id
        self._tenors = tenors_months
        self._forward_step = forward_step_months
        self._forward_horizon = forward_horizon_months

    def estr_ois_curve(self) -> OisCurve:
        block = self._file.read_curve(self._curve_id)
        zero_rates = {days: row.value for days, row in block.values(ZERO_RATE).items()}
        discount_factors = {days: row.value for days, row in block.values(DISCOUNT_FACTOR).items()}
        points = tenor_points(block.value_date, self._tenors, zero_rates, discount_factors)
        forwards = forward_points(block.value_date, self._forward_step, self._forward_horizon, discount_factors,
                                  zero_rates)
        if not points and not forwards:
            raise ValueError(f"La curva {self._curve_id} no tiene ninguno de los plazos pedidos")
        return OisCurve(self._curve_id, block.value_date, points, Provenance(
            f"Eurex Clearing, precios de liquidación OTC, curva {self._curve_id} "
            "(tipos cero y forwards, capitalización continua, ACT/360)", block.csv_url), forwards)


class EurexInflationSwaps:
    """InflationSwapSource: el índice proyectado de los swaps de inflación cupón cero.

    La fila con desplazamiento 0 es el índice BASE (su fecha es el mes del índice, ya publicado). Cada fecha de pago
    lleva el índice de `lag_months` meses antes: el pago del 07-06-2027 usa el índice de marzo de 2027. Se comprueba
    que el mes base sea el de la valoración menos el retraso; si Eurex cambiara la convención, falla en vez de
    calcular mal en silencio.
    """

    def __init__(self, http: HttpGateway, page_url: str, curve_id: str, tenors_months: dict[str, int],
                 lag_months: int) -> None:
        self._file = EurexSettlementPrices(http, page_url)
        self._curve_id = curve_id
        self._tenors = tenors_months
        self._lag_months = lag_months

    def hicp_inflation_swap_curve(self) -> InflationSwapCurve:
        block = self._file.read_curve(self._curve_id)
        levels = block.values(INDEX_LEVEL)
        base = levels.get(0)
        if base is None:
            raise ValueError(f"La curva {self._curve_id} no trae el índice base")
        base_month = base.maturity.replace(day=1)
        expected = add_months(block.value_date.replace(day=1), -self._lag_months)
        if base_month != expected:
            raise ValueError(f"Índice base de {base_month:%Y-%m}; con {self._lag_months} meses de retraso "
                             f"tocaba {expected:%Y-%m}: ¿ha cambiado la convención de Eurex?")
        points = []
        for tenor, months in self._tenors.items():
            maturity = add_months(block.value_date, months)
            row = levels.get((maturity - block.value_date).days)
            if row is not None:   # sin el día exacto, el plazo se omite: no se interpola en silencio
                points.append(InflationSwapPoint(tenor, months, maturity, row.value))
        if not points:
            raise ValueError(f"La curva {self._curve_id} no tiene ninguno de los plazos pedidos")
        return InflationSwapCurve(self._curve_id, block.value_date, base_month, base.value, tuple(points), Provenance(
            f"Eurex Clearing, precios de liquidación OTC, curva {self._curve_id} (HICP de la zona del euro sin "
            f"tabaco, índice proyectado, {self._lag_months} meses de retraso)", block.csv_url))
