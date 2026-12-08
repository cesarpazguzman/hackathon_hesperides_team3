"""HTTP con la biblioteca estándar: GET con reintentos y lectura por líneas (para archivos grandes).

Los adaptadores dependen del protocolo `HttpGateway`, no de urllib: en los tests se sustituye por uno que lee las
respuestas grabadas en tests/ecb/fixtures.
"""

from __future__ import annotations

import io
import ssl
import time
import urllib.error
import urllib.request
from typing import Iterator, Protocol, Sequence
from urllib.parse import urlencode

import certifi

Params = Sequence[tuple[str, str]]


class HttpStatusError(OSError):
    """El servidor ha contestado con un código de error (404, 503...)."""

    def __init__(self, url: str, status: int) -> None:
        super().__init__(f"{url} respondió {status}")
        self.url = url
        self.status = status


class HttpGateway(Protocol):
    def get(self, url: str, params: Params = ()) -> bytes: ...

    def stream_lines(self, url: str) -> Iterator[str]: ...


def with_params(url: str, params: Params = ()) -> str:
    return f"{url}?{urlencode(list(params))}" if params else url


class UrllibHttpGateway:
    """Reintenta los fallos pasajeros (5xx, red, tiempo); un 4xx se devuelve enseguida."""

    def __init__(self, timeout_seconds: float, retries: int, backoff_seconds: float, user_agent: str) -> None:
        self._timeout = timeout_seconds
        self._retries = retries
        self._backoff = backoff_seconds
        self._headers = {"User-Agent": user_agent}
        self._ssl = ssl.create_default_context(cafile=certifi.where())

    def get(self, url: str, params: Params = ()) -> bytes:
        with self._open(with_params(url, params)) as response:
            return response.read()

    def stream_lines(self, url: str) -> Iterator[str]:
        response = self._open(url)
        try:
            yield from io.TextIOWrapper(response, encoding="utf-8", errors="replace")
        finally:
            response.close()

    def _open(self, url: str):
        request = urllib.request.Request(url, headers=self._headers)
        for attempt in range(self._retries + 1):
            try:
                return urllib.request.urlopen(request, timeout=self._timeout, context=self._ssl)
            except urllib.error.HTTPError as error:
                if error.code < 500 or attempt == self._retries:
                    raise HttpStatusError(url, error.code) from None
            except (urllib.error.URLError, TimeoutError):
                if attempt == self._retries:
                    raise
            time.sleep(self._backoff * (attempt + 1))
        raise AssertionError("inalcanzable")
