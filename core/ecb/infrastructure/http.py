"""HTTP con la biblioteca estándar: GET con reintentos, lectura por líneas (archivos grandes) y POST de JSON (modelo).

Los adaptadores dependen del protocolo `HttpGateway`, no de urllib: en los tests se sustituye por uno que lee las
respuestas grabadas en tests/ecb/fixtures.
"""

from __future__ import annotations

import io
import json
import ssl
import time
import urllib.error
import urllib.request
from typing import Any, Iterator, Mapping, Protocol, Sequence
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


class JsonPoster(Protocol):
    """POST de un JSON y respuesta en JSON. Las cabeceras (con claves) nunca salen en errores ni en logs."""

    def post_json(self, url: str, body: Mapping[str, Any], headers: Mapping[str, str]) -> dict[str, Any]: ...

    def post_stream_lines(self, url: str, body: Mapping[str, Any], headers: Mapping[str, str]) -> Iterator[str]: ...


def with_params(url: str, params: Params = ()) -> str:
    return f"{url}?{urlencode(list(params))}" if params else url


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib reenvía TODAS las cabeceras al seguir una redirección, también «Authorization» a otro dominio."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001 - firma de urllib
        return None   # sin redirección: urllib lanza el HTTPError 3xx, que acaba en HttpStatusError



class UrllibHttpGateway:
    """Reintenta los fallos pasajeros (5xx, red, tiempo); un 4xx se devuelve enseguida."""

    def __init__(self, timeout_seconds: float, retries: int, backoff_seconds: float, user_agent: str) -> None:
        self._timeout = timeout_seconds
        self._retries = retries
        self._backoff = backoff_seconds
        self._headers = {"User-Agent": user_agent}
        self._ssl = ssl.create_default_context(cafile=certifi.where())
        self._post_opener = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=self._ssl))

    def get(self, url: str, params: Params = ()) -> bytes:
        with self._open(with_params(url, params)) as response:
            return response.read()

    def stream_lines(self, url: str) -> Iterator[str]:
        response = self._open(url)
        try:
            yield from io.TextIOWrapper(response, encoding="utf-8", errors="replace")
        finally:
            response.close()

    def post_json(self, url: str, body: Mapping[str, Any], headers: Mapping[str, str]) -> dict[str, Any]:
        with self._send(self._post_request(url, body, headers)) as response:
            return json.loads(response.read())

    def post_stream_lines(self, url: str, body: Mapping[str, Any], headers: Mapping[str, str]) -> Iterator[str]:
        """POST y respuesta leída por líneas (eventos SSE): el tiempo máximo cuenta entre trozos, no para el total."""
        response = self._send(self._post_request(url, body, headers))
        try:
            yield from io.TextIOWrapper(response, encoding="utf-8", errors="replace")
        finally:
            response.close()

    def _post_request(self, url: str, body: Mapping[str, Any], headers: Mapping[str, str]) -> urllib.request.Request:
        return urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                                      headers={**self._headers, "Content-Type": "application/json", **headers})

    def _open(self, url: str):
        return self._send(urllib.request.Request(url, headers=self._headers))

    def _send(self, request: urllib.request.Request):
        url = request.full_url   # el error lleva la URL, nunca las cabeceras
        for attempt in range(self._retries + 1):
            try:
                if request.get_method() == "POST":   # lleva claves: nunca a otro sitio
                    return self._post_opener.open(request, timeout=self._timeout)
                return urllib.request.urlopen(request, timeout=self._timeout, context=self._ssl)
            except urllib.error.HTTPError as error:
                if error.code < 500 or attempt == self._retries:
                    raise HttpStatusError(url, error.code) from None
            except (urllib.error.URLError, TimeoutError):
                if attempt == self._retries:
                    raise
            time.sleep(self._backoff * (attempt + 1))
        raise AssertionError("inalcanzable")
