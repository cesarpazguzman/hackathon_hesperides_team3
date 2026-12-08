# Decisiones

Lo que el enunciado no decide y nosotros sí. El agente lo lee: lo que no esté aquí, lo decide él.
Una línea por decisión, con el porqué. Fecha y quién.

## Qué construimos

- **Problema y usuario:** [una frase: «resuelve X para Y»]
- **Qué entra:** […]
- **Qué NO entra (a propósito):** […]
- **Precalculado:** […]   **Al usarlo:** […]
- **La persona hace falta en:** […]

## Convenciones del problema

(Lo que en el chat dio Sharpes de 0,59, 0,70 y 0,72 según quién: fechas, precios, unidades, periodos, redondeo.)

- […]

## Contrato entre las partes (B, 2026-12-08)

**Estado:** aprobado por A, B y C el 2026-12-08. Quien cambie algo de
aquí abre un PR que lo diga, y los otros dos lo aprueban.

Los nombres y las claves JSON van en inglés, como todo el código.

### 1. Herramientas (de acuerdo con A)

Los datos de mercado ya tienen herramienta: `get_metric(key)` lee `data/panel.json`. A no crea otra; solo rellena el
panel con estas claves:

| `key` | Qué es | `unit` |
|---|---|---|
| `treasury_bill_12m` | Tipo medio de la última subasta de Letras del Tesoro a 12 meses | `%` |
| `deposit_12m` | Tipo medio de los depósitos nuevos de hogares, de 1 a 2 años | `% TAE` |
| `cpi_yoy` | IPC, variación anual | `%` |

Cada métrica lleva `{"key", "name", "value", "unit", "date", "source", "url"}`. Es lo que hay ahora más `url`.

Las herramientas nuevas, en `core/tools.py` con `@tool`, son dos:

```
net_return(amount: number, annual_rate_pct: number, days: integer = 365, tax_pct: number = 19)
  → {"amount", "annual_rate_pct", "days", "gross", "tax", "net", "net_pct", "unit": "EUR"}

real_return(net_pct: number, inflation_pct: number)
  → {"net_pct", "inflation_pct", "real_pct", "formula": "(1 + net) / (1 + inflation) - 1"}
```

- Todas devuelven cifras con 2 decimales, para euros y porcentajes.
- Si algo falla, devuelven `{"error": "..."}`, que el modelo lee y corrige. No lanzan excepciones.
- **Lo decide A y lo apunta en «Convenciones del problema»:**
  - La base de días: real/365, o real/360 para las Letras.
  - Si la retención es siempre del 19 % o depende del tramo.
  - Cómo se pasa del tipo de las Letras a un número comparable con la TAE.
  - El contrato solo fija la forma de las herramientas, no las fórmulas.

### 2. Analista ↔ revisor por A2A (lo define B)

- **Ruta:** `POST /a2a`, JSON-RPC 2.0.
- **Método:** `message/send`.
- **Agent card:** en `GET /.well-known/agent-card.json`.
- **Rondas:** una revisión como máximo. Si hay objeciones, el analista corrige una vez y se entrega lo que haya,
  marcando lo que siga con objeciones.

**Lo que envía el analista:**

```json
{"jsonrpc": "2.0", "id": "1", "method": "message/send", "params": {"message": {
  "role": "user", "messageId": "…", "kind": "message",
  "parts": [
    {"kind": "text", "text": "Revisa esta respuesta antes de que la vea el usuario."},
    {"kind": "data", "data": {
      "question": "¿Dónde dejo 10.000 € a 12 meses?",
      "answer": "Con Letras te quedarían 10.205,30 € netos…",
      "evidence": [{"tool": "net_return", "arguments": {"…": "…"}, "output": {"…": "…"}}]
    }}
  ]}}}
```

**Lo que contesta el revisor:** una tarea A2A ya terminada.

```json
{"jsonrpc": "2.0", "id": "1", "result": {
  "kind": "task", "id": "…", "contextId": "…", "status": {"state": "completed"},
  "artifacts": [{"artifactId": "…", "parts": [{"kind": "data", "data": {
    "verdict": "approved",
    "objections": [{"claim": "10.205,30 € netos", "reason": "Usa el tipo bruto, no el neto"}]
  }}]}]}}
```

- `verdict` vale `"approved"` u `"objections"`.
- Cuando vale `"approved"`, `objections` va vacío.
- El revisor **solo ve lo que le llega en el mensaje**, nunca el contexto del analista.
- Puede volver a llamar a las mismas herramientas por MCP para recalcular lo que haya.

### 3. Lo que devuelve `POST /api/ask` (de acuerdo con C)

Devuelve lo mismo que ahora más tres cosas:

**`review`** (`null` si `REVIEWER=off`):

```json
"review": {"verdict": "approved", "objections": [], "model": "gemini-3.5-flash-lite", "seconds": 2.1}
```

**`dialogue`**, todos los mensajes entre piezas en orden, para que la web enseñe qué se dicen:

```json
"dialogue": [
  {"from": "analyst",  "to": "tools",    "protocol": "MCP", "method": "tools/call",
   "summary": "net_return(10000, 2.45)", "seconds": 0.08},
  {"from": "analyst",  "to": "reviewer", "protocol": "A2A", "method": "message/send",
   "summary": "Propuesta con 3 cifras",  "seconds": 2.3},
  {"from": "reviewer", "to": "analyst",  "protocol": "A2A", "method": "result",
   "summary": "approved",                "seconds": 0}
]
```

**`timing`**, para el extra de velocidad:

```json
"timing": {"model_seconds": 4.1, "transport_seconds": 0.3, "total_seconds": 4.5}
```

- `model_seconds`: lo que tardan los LLM.
- `transport_seconds`: lo que tardan los mensajes MCP y A2A, **sin** contar el modelo que haya detrás.
- `total_seconds` = `model_seconds` + `transport_seconds` + lo que tarda nuestro propio código.

Además, los pasos `"tool"` de `steps` añaden `"protocol": "MCP"` y `"seconds"`.

### 4. Variables de entorno nuevas

| Variable | Por defecto | Para qué |
|---|---|---|
| `SELF_URL` | sin definir: las herramientas se llaman por dentro y la traza lo dice | La URL base del despliegue, para llamar a `/mcp` y `/a2a` por HTTP de verdad |
| `REVIEWER` | `off` hasta el «después» | `on` para activar el revisor |
| `REVIEWER_PROVIDER` | `gemini` | El revisor usa otro modelo que el analista: así no comparten los mismos sesgos |

## Stack y alternativas

| Pieza | Elegimos | Alternativa más barata o rápida | Por qué no |
|---|---|---|---|
| Despliegue | Vercel (FastAPI + HTML estático) | Streamlit Cloud / GitHub Pages | Lo dominamos de la sesión 7; un push publica; API y página en el mismo sitio. Pages no ejecuta Python |
| Agente | Bucle propio con function calling (`core/agent.py`) | LangGraph / agente libre / sin agente | Pocas piezas y explicable línea a línea; presupuesto y verificación son nuestros. [revisar con el enunciado] |
| LLM | gpt-oss-120b en Groq, Gemini de reserva | Modelo más pequeño / local | Gratis, rápido y ya probado en clase. [medir] |
| Protocolo | MCP a mano (JSON-RPC, sin estado) | SDK oficial `mcp` | Sin dependencias, encaja en serverless, explicable. [revisar con el enunciado] |
| Datos | Precalculados en `data/panel.json` | Calcular en cada visita | Sin tokens ni esperas; los datos cambian poco. [revisar] |

## Cómo lo construimos

| Persona | Agente | Modelo |
|---|---|---|
| A | […] | […] |
| B | […] | […] |
| C | […] | […] |

## Errores y cómo los resolvimos

(Apuntadlo en el momento. Es la pregunta 7 del tribunal.)

- [fecha hora] [quién] [qué pasó] → [qué hicimos]
- 2026-12-08 · Primer despliegue en Vercel · La clave de Groq de las sesiones 5-7 había caducado (`401 expired_api_key`)
  → clave nueva en las variables de entorno de Vercel y *Redeploy* (las variables solo entran en un despliegue nuevo).
- 2026-12-08 · Gemini, el proveedor de reserva, respondió `503` dos veces → probado aparte con `curl` (con y sin
  herramientas) y con el agente solo con Gemini: funciona. Fue sobrecarga pasajera. No sabíamos la causa porque
  `core/llm.py` tiraba el detalle del error: ahora va a los logs de Vercel y la web enseña un mensaje genérico.
- 2026-12-08 · `gpt-oss-120b` escribió la llamada a la herramienta de la fecha (entonces `hoy`, ahora `today`) como JSON dentro de la respuesta en vez de hacerla, y el bucle
  la dio por buena (la verificación de cifras no lo ve: no faltaba una cifra, faltaba media respuesta) → el arnés
  detecta llamadas escritas como texto y se las devuelve una vez; si insiste, sale «sin verificar». Gemini, con la
  misma clase de pregunta, sí llamó a las herramientas. Pendiente: medirlo con `scripts/evaluate.py` en los dos modelos.
- 2026-12-08 · B · Con `SELF_URL` en Vercel, el primer `tools/list` tardó 30 s y cayó a «por dentro». `/api/ask` es
  `async` y ejecutaba el agente (bloqueante) en el bucle de eventos: la instancia no podía contestar a su propio
  `/mcp` y cada mensaje esperaba hasta agotar el tiempo. Reproducido en local con un modelo de mentira (10 s, los dos
  mensajes fallidos) → el agente y el revisor corren en un hilo aparte (`run_in_threadpool`) y el tiempo de espera de
  MCP baja a 10 s. Después: 0,03 s, los dos mensajes por MCP.
