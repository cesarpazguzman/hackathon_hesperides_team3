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
