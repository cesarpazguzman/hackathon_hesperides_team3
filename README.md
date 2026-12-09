# ¿Dónde dejo mis ahorros a 12 meses? · Equipo 3

Para un ahorrador particular en España que tiene, por ejemplo, 10.000 € y duda entre **Letras del Tesoro a 12 meses,
un depósito a plazo o dejarlo en la cuenta**: cuánto le queda **neto** (después de impuestos) y **real** (después de
la inflación) en cada una, con datos oficiales y cada cifra con su fuente y su fecha. El producto compara; la
decisión es del ahorrador.

**Enlace:** https://hackathonhesperidesteam3.vercel.app · **Presentación:** [/presentation.html](https://hackathonhesperidesteam3.vercel.app/presentation.html) · **MCP:** `POST https://hackathonhesperidesteam3.vercel.app/mcp` · **A2A:** `POST /a2a` (agent card en `/.well-known/agent-card.json`)

## Cómo funciona

- **Lo precalculado, sin modelo:**
  - `scripts/precompute.py` descarga las Letras (Tesoro), los depósitos (Banco de España) y el IPC (INE), Python
    comprueba las cifras y escribe `data/panel.json`.
  - `scripts/precompute_ecb.py` reúne el BCE (tipos, €STR, curva OIS, swaps de inflación, Eurostat, comunicado y
    actas) y los mercados de predicción (Kalshi, Polymarket). **Kimi** resume los documentos y predice la próxima
    reunión con sus razones. Sale `data/ecb/analyst.json`. Las cifras las pone Python; Kimi solo escribe texto.
  - Una GitHub Action («Datos del día») lo repite cada mañana a las 06:00, pasa los tests y sube `data/`. Vercel lo
    publica solo.
- **Lo que se calcula al usarlo:**
  - La web compara las tres opciones para el importe del usuario (`/api/compare`, Python con las mismas herramientas)
    y enseña la tarjeta del BCE (`/api/ecb`).
  - Una pregunta libre (`/api/ask`) la responde el **analista** (`core/agent.py`), que usa las herramientas
    **por MCP** (`core/mcp_client.py` → `/mcp`). Python comprueba que cada cifra sale de una herramienta
    (`core/verify.py`). Después, un **revisor** con otro modelo (`core/reviewer.py`) recibe la propuesta **por A2A**,
    puede recalcular por MCP y contesta «aprobado» u objeciones; el analista corrige una vez.
  - La web enseña la respuesta, si está verificada y, en «Inspector técnico», los mensajes entre agentes y en qué se
    va el tiempo (modelo frente a mensajes).

Diagrama: [docs/flujo.md](docs/flujo.md) · Decisiones, stack y errores: [docs/decisiones.md](docs/decisiones.md) ·
Antes y después: [docs/medicion.md](docs/medicion.md) · Protocolos: [docs/protocolos.md](docs/protocolos.md) ·
Módulo BCE: [docs/bce.md](docs/bce.md)

## En tu ordenador

```bash
uv venv .venv && uv pip install -p .venv -r requirements.txt
cp .env.example .env                              # y pon tu GROQ_API_KEY
.venv/bin/pytest -q                               # sin red ni tokens
.venv/bin/python -m scripts.precompute            # regenera data/panel.json
.venv/bin/python -m scripts.precompute_ecb        # regenera data/ecb/analyst.json (minutos; Kimi necesita KIMI_API_KEY)
.venv/bin/python -m scripts.serve                 # http://127.0.0.1:8000
.venv/bin/python -m core.agent "pregunta"         # el agente por consola (gasta tokens)
```

Sin `uv`: `python -m venv .venv && .venv/bin/pip install -r requirements.txt` (en Windows, `.venv\Scripts\...`).

## Publicar en Vercel

1. Importar el repositorio en [vercel.com/new](https://vercel.com/new). Vercel detecta FastAPI en `app.py`.
2. Settings → Environment Variables (la lista comentada está en `.env.example`): `GROQ_API_KEY` y `GEMINI_API_KEY`
   (reserva y revisor), `SELF_URL` para que el analista use MCP de verdad, `REVIEWER=on` para encender el revisor y
   `A2A_TOKEN` para proteger `/a2a`. Nunca en el repositorio.
3. En GitHub (Settings → Secrets and variables → Actions): `KIMI_API_KEY` y, opcional, `KIMI_MODEL`, para la
   predicción diaria.
4. Cada `git push` a `main` vuelve a publicar.

## Acciones de GitHub

- `ci.yml`: los tests en cada push.
- `daily-data.yml` («Datos del día»): refresca `data/` a las 06:00. A mano, con `force_kimi` para repetir la
  predicción de hoy.
- `evaluate.yml` («Evaluación antes y después»): el banco de 15 preguntas con el analista solo y con el revisor. Está
  lista, pero no se ha lanzado: necesita las claves de Groq y Gemini como secretos de GitHub (ver `docs/medicion.md`).

## Qué hay en el repo

```text
app.py           la puerta de entrada: Vercel busca aquí la app de FastAPI, por eso está en la raíz
core/            la lógica: agente, herramientas, LLM, MCP, A2A, revisor, verificación, límites y el módulo BCE
scripts/         lo que se ejecuta a mano: precálculos, evaluación, benchmark y la app en local
data/            lo precalculado: panel.json, ecb/ y las copias de las fuentes en raw/
evaluation/      el banco de 15 preguntas y los resultados de cada medición
web/             la página y las diapositivas
tests/           sin red ni tokens: los modelos son de mentira
docs/            enunciado, decisiones, flujo, medición, protocolos y BCE
```

El código (archivos, funciones, variables, rutas y claves JSON) va en inglés; comentarios, textos de la web y
documentación, en español.

### Producto

- `app.py`: `/api/panel` y `/api/ecb` dan lo precalculado; `/api/compare` y `/api/ask`, lo que se calcula al usarlo;
  `/mcp` las herramientas y `/a2a` el revisor, por protocolo. Sirve también la web.
- `core/agent.py`: el analista. Bucle mira → decide → actúa → comprueba, con un máximo de 8 pasos. Guarda tokens,
  segundos de modelo y de mensajes y el modelo usado. Cada pregunta, entera con un solo proveedor.
- `core/tools.py`: una sola lista de herramientas para el agente y para MCP: `today`, `calculate`, `get_metric`,
  `net_return`, `real_return` y `ecb_outlook`. Una nueva se añade con `@tool`.
- `core/verify.py`: comprueba que cada cifra de la respuesta sale de una herramienta (con redondeos y el punto de
  miles en español).
- `core/mcp_server.py` y `core/mcp_client.py`: MCP hecho a mano (JSON-RPC). El cliente reutiliza la conexión HTTP.
- `core/reviewer.py`, `core/a2a_server.py` y `core/a2a_client.py`: el revisor y el protocolo A2A (`message/send`).
- `core/overview.py`: la comparación de las tres opciones y la tarjeta del BCE para la web, en Python.
- `core/ecb/`: el módulo BCE (dominio, casos de uso, adaptadores de las fuentes y el predictor con Kimi). Reglas
  propias en `core/ecb/CLAUDE.md`.
- `core/llm.py`: Groq y, si falla, Gemini. `core/rate_limit.py`: 6 preguntas por minuto por IP, 300 al día y 500
  caracteres por pregunta.
- `scripts/evaluate.py` y `scripts/benchmark.py`: la tabla de calidad y la de velocidad (`docs/medicion.md`).
- `web/index.html`: una pantalla con la comparación, el BCE y la pregunta al analista. `web/presentation.html`: las
  diapositivas de la defensa (con la tecla N, las notas).

### Para el agente

- `AGENTS.md` (con `CLAUDE.md` apuntando a él): las reglas que entran en cada turno.
- `.claude/`: un hook que no deja al agente terminar con los tests en rojo y la skill `/tribunal`, que pregunta una
  cosa cada vez a partir de la guía.

### Para el equipo

- `PLAN.md`: reparto, horario y checklist de entrega.
- `DEFENSA.md`: guion de 8 minutos y las preguntas de la guía con quién contesta cada una.
