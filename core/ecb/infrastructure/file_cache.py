"""La caché de fuentes en archivos JSON: una carpeta escribible y, debajo, una semilla de solo lectura.

- La carpeta escribible (por defecto en /tmp) guarda la última respuesta buena de cada fuente. En Vercel cada
  instancia tiene la suya y se pierde al apagarse.
- La semilla (data/ecb/seed, en el repositorio) es la red de seguridad de una instancia recién arrancada: si una
  fuente no responde la primera vez, se sirve la semilla marcada como no actualizada, nunca un hueco sin aviso.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from core.ecb.application.ports import CacheEntry
from core.ecb.infrastructure.serialization import from_jsonable, to_jsonable


class JsonFileCache:
    def __init__(self, directory: Path, seed_directory: Path | None = None) -> None:
        self._directory = directory
        self._seed_directory = seed_directory

    def load(self, key: str, value_type: Any) -> CacheEntry[Any] | None:
        for folder in (self._directory, self._seed_directory):
            path = None if folder is None else folder / f"{key}.json"
            if path is not None and path.exists():
                raw = json.loads(path.read_text(encoding="utf-8"))
                return CacheEntry(from_jsonable(value_type, raw["value"]), datetime.fromisoformat(raw["fetched_at"]))
        return None

    def save(self, key: str, entry: CacheEntry[Any]) -> None:
        self._directory.mkdir(parents=True, exist_ok=True)
        content = json.dumps({"fetched_at": entry.fetched_at.isoformat(), "value": to_jsonable(entry.value)},
                             ensure_ascii=False, indent=1)
        # Escritura atómica: dos peticiones a la vez nunca dejan un JSON a medias.
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self._directory, delete=False,
                                         suffix=".tmp") as handle:
            handle.write(content + "\n")
        os.replace(handle.name, self._directory / f"{key}.json")
