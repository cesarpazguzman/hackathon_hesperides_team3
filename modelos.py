"""La llamada al LLM, con proveedor de reserva. Basado en modelos.py de las sesiones 6-8.

En el ordenador las claves salen de `.env`; en Vercel, de las variables de entorno del proyecto. `.env` no se sube.
Si el primer proveedor no contesta (límite, caída, tiempo), `conversar` prueba el siguiente que tenga clave:
opción B siempre (sesión 2: «no os caséis con ningún proveedor»).
"""

from __future__ import annotations

import json
import os
import ssl
import sys
import urllib.error
import urllib.request
from pathlib import Path

import certifi

AQUI = Path(__file__).resolve().parent
SSL = ssl.create_default_context(cafile=certifi.where())

# Proveedores con la API de OpenAI: (dirección, variable de la clave, modelo, ajustes).
# Cuánto razona el modelo es una decisión de coste (sesión 6): "low" en gpt-oss.
LLMS = {
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY", "openai/gpt-oss-120b",
             {"temperature": 0, "reasoning_effort": "low"}),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY",
               "gemini-3.5-flash-lite", {}),
}
MAX_TOKENS = 2000
TIEMPO = 30  # segundos: en una web nadie espera un minuto


class NoContesta(RuntimeError):
    """El proveedor ha llegado a su límite (429, 413), está caído (5xx) o no responde a tiempo."""


def leer_env() -> None:
    ruta = AQUI / ".env"
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if linea and not linea.startswith("#") and "=" in linea:
            nombre, valor = linea.split("=", 1)
            if valor.strip():
                os.environ.setdefault(nombre.strip(), valor.strip().strip('"'))


leer_env()


def clave(variable: str) -> str | None:
    return os.environ.get(variable) or None


def proveedores() -> list[str]:
    """Los proveedores con clave: primero el de LLM_PROVEEDOR, si está, y después los demás en el orden de LLMS."""
    con_clave = [nombre for nombre, (_, variable, _, _) in LLMS.items() if clave(variable)]
    elegido = os.environ.get("LLM_PROVEEDOR")
    return sorted(con_clave, key=lambda nombre: nombre != elegido)


def llamar(proveedor: str, mensajes: list[dict], herramientas: list[dict] | None = None) -> dict:
    """Una vuelta del chat. Devuelve {"mensaje", "modelo", "tokens_entrada", "tokens_salida"}."""
    url, variable, modelo, ajustes = LLMS[proveedor]
    cuerpo = {"model": modelo, "messages": mensajes, "max_tokens": MAX_TOKENS, **ajustes}
    if herramientas:
        cuerpo["tools"] = herramientas
    datos = enviar(f"{url}/chat/completions", cuerpo, {"Authorization": f"Bearer {clave(variable)}"})
    eleccion = datos["choices"][0]
    mensaje = eleccion["message"]
    if not mensaje.get("content") and not mensaje.get("tool_calls") and eleccion.get("finish_reason") == "length":
        raise RuntimeError(f"{modelo} gastó los {MAX_TOKENS} tokens razonando y no llegó a contestar.")
    uso = datos.get("usage") or {}
    return {"mensaje": mensaje, "modelo": modelo,
            "tokens_entrada": uso.get("prompt_tokens", 0), "tokens_salida": uso.get("completion_tokens", 0)}


def conversar(mensajes: list[dict], herramientas: list[dict] | None = None) -> dict:
    """La respuesta del primer proveedor que conteste."""
    lista = proveedores()
    if not lista:
        raise RuntimeError("No hay clave para ningún LLM. Mira .env.ejemplo.")
    errores = []
    for proveedor in lista:
        try:
            return llamar(proveedor, mensajes, herramientas)
        except (NoContesta, RuntimeError) as e:
            errores.append(f"{proveedor}: {e}")
            # Con su detalle, a los logs (en Vercel: proyecto > Logs). La web no lo enseña.
            print(f"[llm] {proveedor} falla: {e}", file=sys.stderr, flush=True)
    raise RuntimeError("Ningún LLM contesta. " + " ".join(errores))


def enviar(url: str, cuerpo: dict, cabeceras: dict) -> dict:
    """POST con JSON y la biblioteca estándar. Límites y caídas salen como NoContesta."""
    servidor = url.split("/")[2]
    peticion = urllib.request.Request(url, data=json.dumps(cuerpo).encode("utf-8"), method="POST", headers={
        "Content-Type": "application/json", "User-Agent": "hackathon-team3", **cabeceras})
    try:
        with urllib.request.urlopen(peticion, timeout=TIEMPO, context=SSL) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        detalle = e.read().decode("utf-8", errors="replace")[:300]
        if e.code in (413, 429) or e.code >= 500:
            raise NoContesta(f"{servidor} respondió {e.code}: {detalle}") from None
        raise RuntimeError(f"{servidor} respondió {e.code}: {detalle}") from None
    except (urllib.error.URLError, TimeoutError) as e:
        raise NoContesta(f"{servidor} no responde: {e}") from None
