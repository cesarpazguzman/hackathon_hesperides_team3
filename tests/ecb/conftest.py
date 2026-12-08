"""Piezas comunes de los tests del módulo BCE: un reloj fijo."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest


class FixedClock:
    def __init__(self, now: datetime) -> None:
        self.current = now

    def now(self) -> datetime:
        return self.current


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc))
