"""Caso de uso: las probabilidades que descuentan los mercados de predicción para las próximas reuniones."""

from __future__ import annotations

from datetime import date

from core.ecb.domain.models import MeetingMarket
from core.ecb.domain.odds import meeting_odds
from core.ecb.domain.reports import MeetingOdds


class ComputeMarketOdds:
    def execute(self, markets: tuple[MeetingMarket, ...], today: date) -> tuple[MeetingOdds, ...]:
        """Solo reuniones de hoy en adelante, ordenadas por fecha y mercado."""
        odds = (meeting_odds(m) for m in markets if m.meeting_date >= today)
        return tuple(sorted((o for o in odds if o is not None), key=lambda o: (o.meeting_date, o.venue)))
