"""Adaptadores del portal de datos del BCE (API SDMX, formato CSV): tipo de depósito, €STR e índices de precios
desestacionalizados.

El portal devuelve 503 de vez en cuando: los reintentos los hace el `HttpGateway` y, si aun así falla, el
orquestador sirve la última copia marcada como no actualizada.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass

from core.ecb.domain.models import Observation, Provenance, Series
from core.ecb.infrastructure.http import HttpGateway, with_params

PROVISIONAL_STATUS = {"P", "E"}   # provisional, estimado ("A" = normal)


@dataclass(frozen=True)
class EcbSeriesQuery:
    key: str
    name: str
    unit: str
    flow: str             # "FM", "EST", "HICP"...
    series_key: str       # "D.U2.EUR.4F.KR.DFR.LEV"
    last_observations: int

    def params(self) -> tuple[tuple[str, str], ...]:
        return (("lastNObservations", str(self.last_observations)), ("format", "csvdata"))


def parse_ecb_csv(payload: bytes, query: EcbSeriesQuery, url: str) -> Series:
    rows = list(csv.DictReader(io.StringIO(payload.decode("utf-8"))))
    observations = tuple(Observation(r["TIME_PERIOD"], float(r["OBS_VALUE"]), r.get("OBS_STATUS") in PROVISIONAL_STATUS)
                         for r in rows if r.get("OBS_VALUE"))
    return Series(query.key, query.name, query.unit, observations,
                  Provenance(f"BCE, portal de datos, serie {query.flow}.{query.series_key}", url))


class EcbDataClient:
    def __init__(self, http: HttpGateway, api_url: str) -> None:
        self._http = http
        self._api_url = api_url

    def series(self, query: EcbSeriesQuery) -> Series:
        url = f"{self._api_url}/{query.flow}/{query.series_key}"
        return parse_ecb_csv(self._http.get(url, query.params()), query, with_params(url, query.params()))


class EcbMonetaryRates:
    """PolicyRateSource y OvernightRateSource: dos puertos, una misma fuente."""

    def __init__(self, client: EcbDataClient, deposit_facility: EcbSeriesQuery, estr: EcbSeriesQuery) -> None:
        self._client, self._deposit_facility, self._estr = client, deposit_facility, estr

    def deposit_facility_rate(self) -> Series:
        return self._client.series(self._deposit_facility)

    def estr(self) -> Series:
        return self._client.series(self._estr)


class EcbAdjustedPrices:
    """AdjustedPriceIndexSource: índices del IPC armonizado desestacionalizados (conjunto HICP del BCE)."""

    def __init__(self, client: EcbDataClient, headline: EcbSeriesQuery, core: EcbSeriesQuery) -> None:
        self._client, self._headline, self._core = client, headline, core

    def headline_adjusted_index(self) -> Series:
        return self._client.series(self._headline)

    def core_adjusted_index(self) -> Series:
        return self._client.series(self._core)
