"""Adaptador de Eurex Clearing: la curva OIS sobre el €STR de los precios de liquidación OTC.

La página es fija pero el CSV cambia cada día (`.../settlement-prices_AAAAMMDD.csv`), así que primero se lee la
página y se toma el enlace con la fecha más reciente. El CSV trae todas las curvas de todas las divisas (~64 MB):
se lee por líneas y se deja de leer cuando termina el bloque de la curva pedida (3-7 s en vez de ~40 s).
"""

from __future__ import annotations

import re
from datetime import date
from urllib.parse import urljoin

from core.ecb.domain.curve import tenor_points
from core.ecb.domain.models import OisCurve, Provenance
from core.ecb.infrastructure.http import HttpGateway

CSV_LINK = re.compile(r'href="([^"]+?settlement-prices_(\d{8})\.csv)"')
ZERO_RATE, DISCOUNT_FACTOR = "Z", "S"


class EurexOisCurve:
    """OisCurveSource."""

    def __init__(self, http: HttpGateway, page_url: str, curve_id: str, tenors_months: dict[str, int]) -> None:
        self._http = http
        self._page_url = page_url
        self._curve_id = curve_id
        self._tenors = tenors_months

    def estr_ois_curve(self) -> OisCurve:
        csv_url = self._latest_csv_url()
        value_date, zero_rates, discount_factors = self._read_curve(csv_url)
        points = tenor_points(value_date, self._tenors, zero_rates, discount_factors)
        if not points:
            raise ValueError(f"La curva {self._curve_id} no tiene ninguno de los plazos pedidos")
        return OisCurve(self._curve_id, value_date, points, Provenance(
            f"Eurex Clearing, precios de liquidación OTC, curva {self._curve_id} "
            "(tipo cero, capitalización continua, ACT/360)", csv_url))

    def _latest_csv_url(self) -> str:
        page = self._http.get(self._page_url).decode("utf-8", errors="replace")
        links = CSV_LINK.findall(page)
        if not links:
            raise ValueError("La página de Eurex no enlaza ningún archivo de precios de liquidación")
        path, _ = max(links, key=lambda link: link[1])
        return urljoin(self._page_url, path)

    def _read_curve(self, csv_url: str) -> tuple[date, dict[int, float], dict[int, float]]:
        zero_rates: dict[int, float] = {}
        discount_factors: dict[int, float] = {}
        value_date: date | None = None
        inside = False
        # Columnas: Value DateTime, Curve ID, Maturity Offset, Maturity Date, Value Type, Value, Fact DateTime
        for line in self._http.stream_lines(csv_url):
            parts = line.rstrip("\r\n").split(",")
            if len(parts) < 6 or parts[1] != self._curve_id:
                if inside:
                    break   # el bloque de la curva ha terminado: no hace falta leer el resto del archivo
                continue
            inside = True
            value_date = value_date or date.fromisoformat(parts[0][:10])
            target = {ZERO_RATE: zero_rates, DISCOUNT_FACTOR: discount_factors}.get(parts[4])
            if target is not None:
                target[int(parts[2])] = float(parts[5])
        if value_date is None:
            raise ValueError(f"El archivo de Eurex no trae la curva {self._curve_id}")
        return value_date, zero_rates, discount_factors
