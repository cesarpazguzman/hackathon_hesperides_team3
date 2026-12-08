"""Adaptador de Polymarket: eventos «ECB Interest Rates: <mes> <año>» (uno por reunión) de la API Gamma.

Una sola búsqueda trae los eventos con sus mercados (uno por resultado). El precio del «sí» está en `outcomePrices`;
la búsqueda trae la mejor demanda (`bestAsk`) y la horquilla (`spread`), de donde sale la mejor oferta.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from core.ecb.domain.models import MeetingMarket, Outcome, OutcomeQuote, Provenance
from core.ecb.infrastructure.http import HttpGateway, with_params

OUTCOME_BY_LABEL = {"50+ bps decrease": Outcome.CUT_LARGE, "25 bps decrease": Outcome.CUT_25,
                    "no change": Outcome.HOLD, "25 bps increase": Outcome.HIKE_25,
                    "50+ bps increase": Outcome.HIKE_LARGE}


def _float(value: Any) -> float | None:
    return None if value in (None, "") else float(value)


def _quote(market: dict[str, Any]) -> OutcomeQuote | None:
    outcome = OUTCOME_BY_LABEL.get(str(market.get("groupItemTitle", "")).strip().lower())
    if outcome is None or market.get("closed"):
        return None
    ask, spread = _float(market.get("bestAsk")), _float(market.get("spread"))
    bid = _float(market.get("bestBid"))
    if bid is None and ask is not None and spread is not None:
        bid = max(0.0, ask - spread)
    prices = json.loads(market["outcomePrices"]) if market.get("outcomePrices") else []
    last = _float(prices[0]) if prices else _float(market.get("lastTradePrice"))
    volume = _float(market.get("volumeNum", market.get("volume")))
    return OutcomeQuote(outcome, bid, ask, last, volume)


class PolymarketEcbMarkets:
    """PredictionMarketSource."""

    venue = "polymarket"

    def __init__(self, http: HttpGateway, api_url: str, search_query: str, title_prefix: str,
                 event_url_template: str) -> None:
        self._http = http
        self._api_url = api_url
        self._search_query = search_query
        self._title_prefix = title_prefix
        self._event_url_template = event_url_template

    def ecb_meetings(self) -> tuple[MeetingMarket, ...]:
        url = f"{self._api_url}/public-search"
        params = (("q", self._search_query), ("limit_per_type", "20"), ("events_status", "active"))
        events = json.loads(self._http.get(url, params)).get("events") or []
        meetings = []
        for event in events:
            if not str(event.get("title", "")).startswith(self._title_prefix) or event.get("closed"):
                continue
            quotes = tuple(q for q in (_quote(m) for m in event.get("markets") or []) if q is not None)
            if quotes:
                source = Provenance(f"Polymarket, evento «{event['title']}» ({with_params(url, params)})",
                                    self._event_url_template.format(slug=event["slug"]))
                meetings.append(MeetingMarket(self.venue, date.fromisoformat(event["endDate"][:10]), quotes, source))
        return tuple(sorted(meetings, key=lambda m: m.meeting_date))
