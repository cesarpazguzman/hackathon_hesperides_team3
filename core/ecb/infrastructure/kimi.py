"""Adaptador de Kimi (Moonshot), API compatible con la de OpenAI: LanguageModel.

Comprobado el 2026-12-08 con `kimi-k3.1-pro`: admite `response_format` de tipo JSON; solo acepta la temperatura por
defecto (1), así que no se envía; razona antes de contestar y ese razonamiento cuenta como tokens de salida, por eso
el límite de tokens es amplio.

Se pide en STREAMING: sin él, Kimi no envía nada hasta terminar de razonar (minutos con las actas) y la lectura
agota el tiempo. Con él llegan trozos continuamente; el razonamiento se descarta (solo se cuenta, para el progreso)
y se queda el contenido. Hay además un tope de tiempo total. La clave llega del entorno a través de `composition.py`.
"""

from __future__ import annotations

import json
import sys
import time
from typing import Callable

from core.ecb.infrastructure.http import JsonPoster

DATA_PREFIX = "data:"
DONE = "[DONE]"
PROGRESS_EVERY_SECONDS = 30.0


class KimiResponseError(RuntimeError):
    """Kimi contestó, pero sin un mensaje utilizable (cortado por longitud, vacío, demasiado lento...)."""


def _stderr(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


class KimiChat:
    def __init__(self, http: JsonPoster, base_url: str, api_key: str, model: str, max_tokens: int,
                 deadline_seconds: float = 900.0, progress: Callable[[str], None] = _stderr,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._http = http
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._api_key = api_key
        self.model = model
        self._max_tokens = max_tokens
        self._deadline = deadline_seconds
        self._progress = progress
        self._clock = clock

    def complete_json(self, system: str, user: str) -> str:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_object"},
            "max_tokens": self._max_tokens,
            "stream": True,
        }
        started = last_report = self._clock()
        content: list[str] = []
        reasoning_chars, finish_reason = 0, None
        lines = self._http.post_stream_lines(self._url, body, {"Authorization": f"Bearer {self._api_key}"})
        for line in lines:
            line = line.strip()
            if not line.startswith(DATA_PREFIX):
                continue
            payload = line[len(DATA_PREFIX):].strip()
            if payload == DONE:
                break
            try:
                choice = json.loads(payload)["choices"][0]
            except (json.JSONDecodeError, KeyError, IndexError, TypeError):
                raise KimiResponseError("Trozo de la respuesta de Kimi ilegible") from None
            delta = choice.get("delta") or {}
            content.append(delta.get("content") or "")
            reasoning_chars += len(delta.get("reasoning_content") or "")
            finish_reason = choice.get("finish_reason") or finish_reason
            now = self._clock()
            if now - started > self._deadline:
                raise KimiResponseError(f"Kimi no terminó en {self._deadline:g} s")
            if now - last_report >= PROGRESS_EVERY_SECONDS:
                self._progress(f"[ecb] Kimi lleva {now - started:.0f} s: {reasoning_chars} caracteres de "
                               f"razonamiento, {sum(map(len, content))} de respuesta")
                last_report = now
        text = "".join(content)
        if finish_reason == "length":
            raise KimiResponseError("Kimi se quedó sin tokens: la respuesta está cortada")
        if not text.strip():
            raise KimiResponseError("Kimi devolvió un mensaje vacío")
        return text

    def __repr__(self) -> str:   # que nunca aparezca la clave al imprimir el objeto
        return f"KimiChat(model={self.model!r})"
