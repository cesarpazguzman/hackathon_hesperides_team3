# AGENTS.md

Entra en cada turno de Claude Code, Codex o Cursor. Lo que no esté aquí, el agente lo decide solo (sesión 3).

## Qué es esto

Producto del equipo 3 para el hackathon de protocolos de agentes (8-9 de diciembre de 2026).
El problema está en `docs/enunciado.md`; lo que hemos decidido construir, en `docs/decisiones.md`. **Léelos antes de
proponer nada.** Si contradicen este archivo, manda `docs/decisiones.md`.

Una web en Vercel (FastAPI + HTML) con dos partes:
- **Precalculado** (`scripts/precompute.py` -> `data/panel.json`): Python, sin modelo y sin tokens. La web lo pinta.
- **Al usarlo** (`/api/ask`): `core/agent.py`, un bucle con herramientas; `core/verify.py` comprueba sus cifras.
- Las mismas herramientas se publican por **MCP** en `/mcp` (`core/mcp_server.py`).

## Reglas

- **Idioma:** el código en inglés (archivos, carpetas, funciones, variables, rutas de la API, claves JSON, ids de
  HTML, commits y ramas). Comentarios, docstrings, prompts, textos que ve el usuario y `.md`, en español.
- **Dónde va cada cosa:** `app.py` se queda en la raíz (Vercel lo busca ahí). La lógica, en `core/`. Lo que se
  ejecuta a mano, en `scripts/` y se lanza con `python -m scripts.<nombre>`.
- Python con FastAPI y la biblioteca estándar. Otro paquete: pregunta antes y añádelo a `requirements.txt` con su
  versión exacta (Vercel instala eso y nada más).
- Las cuentas las hace Python (en `scripts/precompute.py` o en una herramienta). El LLM elige herramientas y redacta. Nunca
  le pidas al modelo que calcule.
- Una herramienta nueva es una función con `@tool` en `core/tools.py`. Así la ven el agente y MCP a la vez.
- La página (`web/`) solo pinta lo que le da la API. Sin cuentas en JavaScript.
- En `core/agent.py`, las `tool_calls` del modelo se reenvían tal cual en la siguiente vuelta. No las limpies ni las
  reconstruyas: Gemini 3 mete una `thought_signature` que hay que devolver, o rechaza la petición (hay un test).
- Los errores del proveedor van a los logs (`stderr`), nunca a la respuesta de la API.
- Cada cifra que ve el usuario lleva unidad, fecha y fuente.
- Las claves viven en `.env` (local) y en las variables de entorno de Vercel. Nunca en el código, ni en logs, ni en
  la respuesta de la API.
- Menos es más: una pantalla que se entiende sin nosotros delante. No añadas pestañas ni secciones sin que te lo pidan.
- No toques `tests/` para que pasen: arregla el código. Si un test está mal, dilo y espera.

## Cómo trabajar

- Antes de escribir código, di en dos o tres frases qué vas a hacer y qué archivos tocas, y espera el visto bueno.
- Un cambio pequeño cada vez, con su test. Ejecuta `.venv/bin/pytest -q` antes de dar nada por terminado (un hook lo
  obliga en Claude Code).
- Trabaja en tu rama (`a/...`, `b/...`, `c/...`), nunca directamente en `main`. Commits pequeños en español.
- Al terminar, explica lo que has hecho para que la persona que lo defiende lo entienda línea a línea.
- Decisiones que no puedan perderse (qué medimos, por qué un stack, qué descartamos): apúntalas en
  `docs/decisiones.md`. Un resumen de contexto pierde detalles; un archivo no.
- Si quedan menos de dos horas para la entrega, solo cambios pequeños y seguros.

## Comandos

```bash
uv venv .venv && uv pip install -p .venv -r requirements.txt   # o python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/pytest -q                       # sin red ni tokens
.venv/bin/python -m scripts.precompute           # regenera data/panel.json
.venv/bin/python -m scripts.precompute_ecb       # regenera data/ecb/analyst.json (BCE y predicción de Kimi; minutos)
.venv/bin/python -m scripts.serve                # http://127.0.0.1:8000
.venv/bin/python -m core.agent "pregunta"     # el agente por consola (gasta tokens)
.venv/bin/python -m scripts.evaluate --label before
```
