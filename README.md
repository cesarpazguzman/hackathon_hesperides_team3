# [Nombre del producto] · Equipo 3

[Una frase: qué problema resuelve y para quién.]

**Enlace:** https://hackathonhesperidesteam3.vercel.app · **Presentación:** [/presentation.html](https://hackathonhesperidesteam3.vercel.app/presentation.html) · **MCP:** `POST https://hackathonhesperidesteam3.vercel.app/mcp`

> Estado: base preparada antes del enunciado (martes 8, 13:00). El plan está en [PLAN.md](PLAN.md).

## Cómo funciona

- **Lo calculado de antemano**: `scripts/precompute.py` lee los datos, Python calcula y escribe `data/panel.json`. La web lo
  pinta tal cual. Sin modelo, sin tokens.
- **Lo que se calcula al usarlo**: el usuario pregunta y un agente (`core/agent.py`) decide qué herramientas usar
  (`core/tools.py`). Python comprueba que cada cifra de la respuesta sale de una herramienta (`core/verify.py`). La
  web enseña la respuesta, si está verificada y la traza: herramientas, tokens, segundos y modelo.
- **El protocolo**: las mismas herramientas se publican por MCP en `/mcp` para que cualquier agente las use.

Diagrama: [docs/flujo.md](docs/flujo.md) · Decisiones y stack: [docs/decisiones.md](docs/decisiones.md) · Antes y
después: [docs/medicion.md](docs/medicion.md) · Protocolos: [docs/protocolos.md](docs/protocolos.md)

## En tu ordenador

```bash
uv venv .venv && uv pip install -p .venv -r requirements.txt
cp .env.example .env            # y pon tu GROQ_API_KEY
.venv/bin/pytest -q             # sin red ni tokens
.venv/bin/python -m scripts.serve  # http://127.0.0.1:8000
```

Sin `uv`: `python -m venv .venv && .venv/bin/pip install -r requirements.txt` (en Windows, `.venv\Scripts\...`).

## Publicar en Vercel

1. Importar el repositorio en [vercel.com/new](https://vercel.com/new). Vercel detecta FastAPI en `app.py`.
2. Settings → Environment Variables: `GROQ_API_KEY` (y `GEMINI_API_KEY` de reserva). Nunca en el repositorio.
3. Cada `git push` a `main` vuelve a publicar. CI en GitHub pasa los tests en cada push.

## Qué hay en el repo

```text
app.py           la puerta de entrada: Vercel busca aquí la app de FastAPI, por eso está en la raíz
core/            la lógica del producto: agente, herramientas, LLM, MCP, verificación y límites
scripts/         lo que se ejecuta a mano: precálculo, medición y la app en local (python -m scripts.<nombre>)
data/            lo calculado de antemano (panel.json)
evaluation/      el banco de preguntas y los resultados de cada medición
web/             la página y las diapositivas
tests/           sin red ni tokens: el agente corre con un modelo de mentira
docs/            enunciado, decisiones, flujo, medición y protocolos
```

El código (archivos, funciones, variables, rutas y claves JSON) va en inglés; comentarios, textos de la web y
documentación, en español.

### Producto (listo para Vercel, igual que en la sesión 7 de `prima-de-riesgo`)

- `app.py` (FastAPI) con estas rutas: `/api/panel` da lo **calculado de antemano**, `/api/ask` lo que **se
  calcula al usarlo** y `/mcp` las herramientas por protocolo. Sirve también la web.
- `scripts/precompute.py` escribe lo calculado de antemano en `data/panel.json`.
- `core/agent.py`: el bucle mira → decide → actúa → comprueba, con un máximo de 8 pasos. Guarda tokens, segundos y modelo
  de cada ejecución.
- `core/tools.py`: una sola lista de herramientas que usan a la vez el agente y el servidor MCP. Trae tres
  genéricas: `today`, `calculate` y `get_metric`. Las del problema se añaden con un decorador.
- `core/verify.py`: comprueba que cada cifra de la respuesta sale de una herramienta, con la lógica de `explicar.py` de
  la sesión 7. Si se rompe la verificación a propósito, un test se pone en rojo.
- `core/mcp_server.py`: MCP hecho a mano (JSON-RPC, sin estado), unas 60 líneas que se pueden explicar mensaje a mensaje.
- `core/llm.py` usa Groq y, si falla, Gemini. `core/rate_limit.py` pone un tope de 6 preguntas por minuto por IP y 300 al
  día, contra bots.
- `scripts/evaluate.py` y `evaluation/` sacan la tabla de antes y después.
- `web/index.html` es un panel sencillo con la traza visible. `web/presentation.html` son las diapositivas de la
  defensa, servidas en el mismo enlace de Vercel.

### Para el agente

- `AGENTS.md` (con `CLAUDE.md` apuntando a él): las reglas que entran en cada turno.
- `.claude/`: un hook que no deja al agente terminar con los tests en rojo y la skill `/tribunal`, que pregunta una
  cosa cada vez a partir de la guía.
- `.github/workflows/ci.yml`: GitHub pasa los tests en cada push.

### Para el equipo

- `PLAN.md`: reparto, horario hora a hora y checklist de entrega.
- `DEFENSA.md`: guion de 7 minutos y las preguntas de la guía con quién contesta cada una.
- `docs/`: enunciado, decisiones y stack, flujo de datos, medición y protocolos.
