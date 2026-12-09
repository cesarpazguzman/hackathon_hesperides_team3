"""Refrescar una fuente según su política, con la caché como red de seguridad.

Para cada fuente:
  1. Si ya se pidió hoy, se usa la copia (una consulta al día por fuente).
  2. Si no, se pide. Si responde, se guarda. Si falla, se usa la última copia y se avisa (STALE); sin copia, MISSING.
  3. Si el dato es más viejo de lo que admite su política, se marca STALE con aviso aunque se haya pedido bien.
Una fuente caída nunca tumba al resto ni produce un dato inventado.
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Callable, Generic, TypeVar

from core.ecb.application.ports import CacheEntry, Clock, SourceCache
from core.ecb.domain.freshness import FreshnessPolicy
from core.ecb.domain.models import Status

T = TypeVar("T")


@dataclass(frozen=True)
class SourceSpec(Generic[T]):
    """Cómo obtener y juzgar una fuente. `as_of` da la fecha a la que se refiere el dato (None = no envejece)."""

    key: str
    label: str
    fetch: Callable[[], T]
    value_type: Any
    as_of: Callable[[T], date | None]
    policy: FreshnessPolicy


@dataclass(frozen=True)
class SourceResult(Generic[T]):
    key: str
    label: str
    value: T | None
    status: Status
    fetched_at: datetime | None
    from_cache: bool
    seconds: float
    warnings: tuple[str, ...] = ()


class SourceRefresher:
    def __init__(self, cache: SourceCache, clock: Clock) -> None:
        self._cache = cache
        self._clock = clock

    def refresh(self, spec: SourceSpec[T]) -> SourceResult[T]:
        started = time.perf_counter()
        now = self._clock.now()
        entry = self._load(spec)
        if entry is not None and not spec.policy.needs_refresh(entry.fetched_at, now):
            return self._judge(spec, entry.value, entry.fetched_at, True, started)
        try:
            value = spec.fetch()
        except Exception as error:  # noqa: BLE001 - frontera con el exterior: cualquier fallo de una fuente se contiene
            print(f"[ecb] {spec.key} falla: {type(error).__name__}: {error}", file=sys.stderr, flush=True)
            reason = f"No se pudo actualizar «{spec.label}» ({type(error).__name__})"
            return self.from_cache(spec, reason, started=started, cached=entry)
        self._save(spec, CacheEntry(value, now))
        return self._judge(spec, value, now, False, started)

    def from_cache(self, spec: SourceSpec[T], reason: str, started: float | None = None,
                   cached: CacheEntry[T] | None = None) -> SourceResult[T]:
        """La última copia guardada, marcada como no actualizada (o MISSING si no hay ninguna)."""
        started = time.perf_counter() if started is None else started
        entry = cached if cached is not None else self._load(spec)
        if entry is None:
            return SourceResult(spec.key, spec.label, None, Status.MISSING, None, False,
                                time.perf_counter() - started, (f"{reason}: no hay ningún dato guardado.",))
        result = self._judge(spec, entry.value, entry.fetched_at, True, started)
        note = f"{reason}: se usa la copia descargada el {entry.fetched_at.date().isoformat()}."
        return SourceResult(result.key, result.label, result.value, Status.STALE, result.fetched_at, True,
                            result.seconds, (note, *result.warnings))

    def _judge(self, spec: SourceSpec[T], value: T, fetched_at: datetime, from_cache: bool,
               started: float) -> SourceResult[T]:
        as_of = spec.as_of(value)
        today = self._clock.now().date()
        if as_of is not None and spec.policy.is_outdated(as_of, today):
            warning = (f"El último dato de «{spec.label}» se refiere al {as_of.isoformat()}: más de "
                       f"{spec.policy.max_age_days} días.")
            return SourceResult(spec.key, spec.label, value, Status.STALE, fetched_at, from_cache,
                                time.perf_counter() - started, (warning,))
        return SourceResult(spec.key, spec.label, value, Status.OK, fetched_at, from_cache,
                            time.perf_counter() - started)

    def _load(self, spec: SourceSpec[T]) -> CacheEntry[T] | None:
        try:
            entry = self._cache.load(spec.key, spec.value_type)
        except Exception as error:  # noqa: BLE001 - una copia ilegible es como no tener copia
            print(f"[ecb] caché de {spec.key} ilegible: {error}", file=sys.stderr, flush=True)
            return None
        if entry is not None and entry.fetched_at > self._clock.now():
            # Una copia descargada «en el futuro» (p. ej. la semilla con un reloj en el pasado) traería datos
            # posteriores a la fecha de corte: se ignora.
            print(f"[ecb] caché de {spec.key} posterior al reloj: se ignora", file=sys.stderr, flush=True)
            return None
        return entry

    def _save(self, spec: SourceSpec[T], entry: CacheEntry[T]) -> None:
        try:
            self._cache.save(spec.key, entry)
        except OSError as error:  # p. ej. disco de solo lectura: el dato sirve igual para esta petición
            print(f"[ecb] no se pudo guardar {spec.key}: {error}", file=sys.stderr, flush=True)
