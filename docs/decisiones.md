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
| Agente | Bucle propio con function calling (`agente.py`) | LangGraph / agente libre / sin agente | Pocas piezas y explicable línea a línea; presupuesto y verificación son nuestros. [revisar con el enunciado] |
| LLM | gpt-oss-120b en Groq, Gemini de reserva | Modelo más pequeño / local | Gratis, rápido y ya probado en clase. [medir] |
| Protocolo | MCP a mano (JSON-RPC, sin estado) | SDK oficial `mcp` | Sin dependencias, encaja en serverless, explicable. [revisar con el enunciado] |
| Datos | Precalculados en `datos/panel.json` | Calcular en cada visita | Sin tokens ni esperas; los datos cambian poco. [revisar] |

## Cómo lo construimos

| Persona | Agente | Modelo |
|---|---|---|
| A | […] | […] |
| B | […] | […] |
| C | […] | […] |

## Errores y cómo los resolvimos

(Apuntadlo en el momento. Es la pregunta 7 del tribunal.)

- [fecha hora] [quién] [qué pasó] → [qué hicimos]
