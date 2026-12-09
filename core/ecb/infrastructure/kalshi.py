"""Adaptador de Kalshi: mercados sobre la decisión del BCE (serie KXCBDECISIONEU).

Cada reunión es un evento (`KXCBDECISIONEU-26DEC17`) con un mercado por resultado; el sufijo del ticker dice cuál.
Los precios vienen en dólares por contrato (0-1) en los campos `*_dollars`; las versiones antiguas, en céntimos.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import date
from typing import Any

from core.ecb.domain.models import MeetingMarket, Outcome, OutcomeQuote, Provenance
from core.ecb.infrastructure.http import HttpGateway, with_params

OUTCOME_BY_SUFFIX = {"C25P": Outcome.CUT_LARGE, "C25": Outcome.CUT_25, "HOLD": Outcome.HOLD,
                     "H25": Outcome.HIKE_25, "H25P": Outcome.HIKE_LARGE}
EVENT_DATE = re.compile(r"-(\d{2})([A-Z]{3})(\d{2})$")
MONTHS = {m: i for i, m in enumerate(("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV",
                                      "DEC"), start=1)}


def _price(market: dict[str, Any], field: str) -> float | None:
    if market.get(f"{field}_dollars") not in (None, ""):
        return float(market[f"{field}_dollars"])
    return None if market.get(field) is None else float(market[field]) / 100


def _volume(market: dict[str, Any]) -> float | None:
    value = market.get("volume_fp", market.get("volume"))
    return None if value in (None, "") else float(value)


def meeting_date(event_ticker: str) -> date:
    match = EVENT_DATE.search(event_ticker)
    if not match:
        raise ValueError(f"Evento de Kalshi sin fecha reconocible: {event_ticker}")
    return date(2000 + int(match[1]), MONTHS[match[2]], int(match[3]))


class KalshiEcbMarkets:
    """PredictionMarketSource."""

    venue = "kalshi"

    def __init__(self, http: HttpGateway, api_url: str, series_ticker: str, page_url: str) -> None:
        self._http = http
        self._api_url = api_url
        self._series_ticker = series_ticker
        self._page_url = page_url

    def ecb_meetings(self) -> tuple[MeetingMarket, ...]:
        url = f"{self._api_url}/markets"
        params = (("series_ticker", self._series_ticker), ("status", "open"), ("limit", "200"))
        markets = json.loads(self._http.get(url, params))["markets"]
        by_event: dict[str, list[OutcomeQuote]] = defaultdict(list)
        for market in markets:
            outcome = OUTCOME_BY_SUFFIX.get(market["ticker"].rsplit("-", 1)[-1])
            if outcome is None:
                continue   # un resultado que no conocemos: mejor fuera que mal clasificado
            by_event[market["event_ticker"]].append(OutcomeQuote(
                outcome, _price(market, "yes_bid"), _price(market, "yes_ask"), _price(market, "last_price"),
                _volume(market)))
        source = Provenance(f"Kalshi, serie {self._series_ticker} ({with_params(url, params)})", self._page_url)
        return tuple(MeetingMarket(self.venue, meeting_date(event), tuple(quotes), source)
                     for event, quotes in sorted(by_event.items()))
