"""Mercados de predicción: de precios a probabilidades. Python puro.

Precio de cada resultado: el punto medio entre la mejor oferta y la mejor demanda; si falta una de las dos, el
último precio negociado. Los precios de una reunión no suman exactamente 1 (horquilla, comisiones), así que se
normalizan para que sí lo hagan. El precio sin normalizar se conserva para poder comprobarlo.
"""

from __future__ import annotations

from core.ecb.domain.models import MeetingMarket, OutcomeQuote
from core.ecb.domain.reports import MarketProbability, MeetingOdds


def quote_price(quote: OutcomeQuote) -> float | None:
    if quote.bid is not None and quote.ask is not None and quote.ask >= quote.bid:
        return (quote.bid + quote.ask) / 2
    return quote.last


def meeting_odds(market: MeetingMarket) -> MeetingOdds | None:
    """None si ningún resultado tiene precio."""
    priced = [(q, quote_price(q)) for q in market.quotes]
    total = sum(p for _, p in priced if p is not None and p > 0)
    if total <= 0:
        return None
    probabilities = tuple(
        MarketProbability(outcome=q.outcome, probability=(p or 0.0) / total if p and p > 0 else 0.0,
                          price=p, bid=q.bid, ask=q.ask, volume=q.volume)
        for q, p in priced)
    return MeetingOdds(venue=market.venue, meeting_date=market.meeting_date, probabilities=probabilities,
                       url=market.provenance.url)
