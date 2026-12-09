"""Piezas comunes de los tests del módulo BCE: un HTTP que lee respuestas grabadas y un reloj fijo."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

import pytest

from core.ecb.infrastructure.http import HttpStatusError

FIXTURES = Path(__file__).resolve().parent / "fixtures"


class FixtureHttp:
    """HttpGateway de prueba: cada URL que contiene una clave devuelve el archivo grabado; si no, 404."""

    def __init__(self, routes: dict[str, str]) -> None:
        self._routes = routes
        self.requested: list[str] = []
        self.lines_read = 0

    def _file(self, url: str) -> Path:
        self.requested.append(url)
        for fragment, name in self._routes.items():
            if fragment in url:
                return FIXTURES / name
        raise HttpStatusError(url, 404)

    def get(self, url: str, params=()) -> bytes:
        return self._file(url).read_bytes()

    def stream_lines(self, url: str) -> Iterator[str]:
        with self._file(url).open(encoding="utf-8") as handle:
            for line in handle:
                self.lines_read += 1
                yield line


class FixedClock:
    def __init__(self, now: datetime) -> None:
        self.current = now

    def now(self) -> datetime:
        return self.current


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc))
