"""La llamada al LLM, con proveedor de reserva. Basado en modelos.py de las sesiones 6-8.

En el ordenador las claves salen de `.env`; en Vercel, de las variables de entorno del proyecto. `.env` no se sube.
Si el primer proveedor no contesta (límite, caída, tiempo), `chat` prueba el siguiente que tenga clave:
opción B siempre (sesión 2: «no os caséis con ningún proveedor»).
"""

from __future__ import annotations

import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import certifi

ROOT = Path(__file__).resolve().parent.parent
SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())

# Proveedores con la API de OpenAI: (dirección, variable de la clave, modelo, ajustes).
# Cuánto razona el modelo es una decisión de coste (sesión 6): "low" en gpt-oss.
PROVIDERS = {
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY", "openai/gpt-oss-120b",
             {"temperature": 0, "reasoning_effort": "low"}),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY",
               "gemini-3.5-flash-lite", {}),
}
MAX_TOKENS = 2000
TIMEOUT_SECONDS = 30  # en una web nadie espera un minuto


class ProviderUnavailable(RuntimeError):
    """El proveedor ha llegado a su límite (429, 413), está caído (5xx) o no responde a tiempo."""


def load_dotenv() -> None:
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            name, value = line.split("=", 1)
            if value.strip():
                os.environ.setdefault(name.strip(), value.strip().strip('"'))


load_dotenv()


def api_key(variable: str) -> str | None:
    return os.environ.get(variable) or None


def available_providers(first: str | None = None) -> list[str]:
    """Los proveedores con clave: primero `first` (o, si no se pasa, el de LLM_PROVIDER) y después los demás en el
    orden de PROVIDERS."""
    with_key = [name for name, (_, variable, _, _) in PROVIDERS.items() if api_key(variable)]
    preferred = first or os.environ.get("LLM_PROVIDER")
    return sorted(with_key, key=lambda name: name != preferred)


def call(provider: str, messages: list[dict], tools: list[dict] | None = None) -> dict:
    """Una vuelta del chat. Devuelve {"message", "model", "input_tokens", "output_tokens"}."""
    url, variable, model, settings = PROVIDERS[provider]
    body = {"model": model, "messages": messages, "max_tokens": MAX_TOKENS, **settings}
    if tools:
        body["tools"] = tools
    data = post_json(f"{url}/chat/completions", body, {"Authorization": f"Bearer {api_key(variable)}"})
    choice = data["choices"][0]
    message = choice["message"]
    if not message.get("content") and not message.get("tool_calls") and choice.get("finish_reason") == "length":
        raise RuntimeError(f"{model} gastó los {MAX_TOKENS} tokens razonando y no llegó a contestar.")
    usage = data.get("usage") or {}
    return {"message": message, "model": model,
            "input_tokens": usage.get("prompt_tokens", 0), "output_tokens": usage.get("completion_tokens", 0)}


RETRY_AFTER_CAP_SECONDS = 12  # más espera que esto no compensa en una web: mejor el otro proveedor


def retry_after(error: Exception) -> float | None:
    """Los segundos que pide un 429 («Please try again in 6.2s», como lo escribe Groq), o None si no es un 429."""
    text = str(error)
    if "429" not in text:
        return None
    match = re.search(r"try again in (?:(\d+)m)?([\d.]+)s", text)
    seconds = (int(match.group(1) or 0) * 60 + float(match.group(2))) if match else 5.0
    return seconds if seconds <= RETRY_AFTER_CAP_SECONDS else None


def call_patiently(provider: str, messages: list[dict], tools: list[dict] | None = None) -> dict:
    """Una vuelta con UN proveedor. Si contesta 429 pidiendo una espera corta (el límite de tokens por minuto del
    plan gratuito de Groq), espera y lo intenta una vez más. Si no, lanza el error."""
    try:
        return call(provider, messages, tools)
    except ProviderUnavailable as e:
        wait = retry_after(e)
        if wait is None:
            raise
        print(f"[llm] {provider} pide esperar {wait:.1f} s: {e}", file=sys.stderr, flush=True)
        time.sleep(wait + 0.5)
        return call(provider, messages, tools)


def pinned(provider: str):
    """Un `chat` que habla SIEMPRE con el mismo proveedor. Una conversación con herramientas no se puede pasar a
    otro a medias: Gemini 3 rechaza las tool_calls de otro modelo (no llevan su thought_signature)."""
    return lambda messages, tools=None: call_patiently(provider, messages, tools)


def chat(messages: list[dict], tools: list[dict] | None = None, first: str | None = None) -> dict:
    """La respuesta del primer proveedor que conteste, empezando por `first` si se pasa (el revisor usa otro)."""
    providers = available_providers(first)
    if not providers:
        raise RuntimeError("No hay clave para ningún LLM. Mira .env.example.")
    errors = []
    for provider in providers:
        try:
            return call(provider, messages, tools)
        except (ProviderUnavailable, RuntimeError) as e:
            errors.append(f"{provider}: {e}")
            # Con su detalle, a los logs (en Vercel: proyecto > Logs). La web no lo enseña.
            print(f"[llm] {provider} falla: {e}", file=sys.stderr, flush=True)
    raise RuntimeError("Ningún LLM contesta. " + " ".join(errors))


def post_json(url: str, body: dict, headers: dict, timeout: float = TIMEOUT_SECONDS) -> dict:
    """POST con JSON y la biblioteca estándar. Límites y caídas salen como ProviderUnavailable."""
    host = url.split("/")[2]
    request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST", headers={
        "Content-Type": "application/json", "User-Agent": "hackathon-team3", **headers})
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=SSL_CONTEXT) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:300]
        if e.code in (413, 429) or e.code >= 500:
            raise ProviderUnavailable(f"{host} respondió {e.code}: {detail}") from None
        raise RuntimeError(f"{host} respondió {e.code}: {detail}") from None
    except (urllib.error.URLError, TimeoutError) as e:
        raise ProviderUnavailable(f"{host} no responde: {e}") from None
