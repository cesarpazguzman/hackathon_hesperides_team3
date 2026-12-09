"""La hora del sistema, en UTC. El día de refresco de las fuentes cambia a las 00:00 UTC."""

from __future__ import annotations

from datetime import datetime, timezone


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)
