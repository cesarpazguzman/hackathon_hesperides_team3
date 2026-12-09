"""Adaptadores de Eurostat (API JSON-stat): inflación interanual, paro y PIB real de la zona del euro.

Cada consulta filtra TODAS las dimensiones menos el tiempo, así que devuelve una sola serie. `lastTimePeriod=N`
pide los N últimos periodos: no hace falta saber la fecha de hoy para construir la URL.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from core.ecb.domain.models import Observation, Provenance, Series
from core.ecb.infrastructure.http import HttpGateway, with_params

PROVISIONAL_FLAGS = {"e", "p"}   # estimado (p. ej. el avance de la inflación) y provisional


@dataclass(frozen=True)
class EurostatQuery:
    key: str
    name: str
    unit: str
    dataset: str
    filters: tuple[tuple[str, str], ...]
    last_periods: int

    def params(self) -> tuple[tuple[str, str], ...]:
        return (*self.filters, ("lastTimePeriod", str(self.last_periods)))


def parse_jsonstat(payload: bytes, query: EurostatQuery, url: str) -> Series:
    data = json.loads(payload)
    if "error" in data:
        raise ValueError(f"Eurostat {query.dataset}: {data['error']}")
    extra = [dim for dim, size in zip(data["id"], data["size"]) if dim != "time" and size != 1]
    if extra:
        raise ValueError(f"Eurostat {query.dataset}: la consulta devuelve más de una serie ({extra})")
    values, flags = data.get("value", {}), data.get("status", {})
    observations = tuple(
        Observation(period, float(values[str(pos)]), flags.get(str(pos)) in PROVISIONAL_FLAGS)
        for period, pos in data["dimension"]["time"]["category"]["index"].items() if str(pos) in values)
    filters = ", ".join(f"{k}={v}" for k, v in query.filters)
    return Series(query.key, query.name, query.unit, observations,
                  Provenance(f"Eurostat, {query.dataset} ({filters})", url))


class EurostatClient:
    def __init__(self, http: HttpGateway, api_url: str) -> None:
        self._http = http
        self._api_url = api_url

    def series(self, query: EurostatQuery) -> Series:
        url = f"{self._api_url}/{query.dataset}"
        return parse_jsonstat(self._http.get(url, query.params()), query, with_params(url, query.params()))


class EurostatInflation:
    """AnnualInflationSource: tasas interanuales oficiales del IPC armonizado."""

    def __init__(self, client: EurostatClient, headline: EurostatQuery, core: EurostatQuery) -> None:
        self._client, self._headline, self._core = client, headline, core

    def headline_annual_rate(self) -> Series:
        return self._client.series(self._headline)

    def core_annual_rate(self) -> Series:
        return self._client.series(self._core)


class EurostatUnemployment:
    """UnemploymentSource: tasa de paro mensual desestacionalizada."""

    def __init__(self, client: EurostatClient, query: EurostatQuery) -> None:
        self._client, self._query = client, query

    def unemployment_rate(self) -> Series:
        return self._client.series(self._query)


class EurostatRealGdp:
    """RealGdpSource: PIB real en volúmenes encadenados, trimestral, desestacionalizado."""

    def __init__(self, client: EurostatClient, query: EurostatQuery) -> None:
        self._client, self._query = client, query

    def real_gdp_levels(self) -> Series:
        return self._client.series(self._query)
