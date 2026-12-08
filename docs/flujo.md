# Cómo fluyen los datos

Qué entra, qué lo transforma y qué ve el usuario. Azul: calculado de antemano. Amarillo: se calcula al usarlo.
`web/presentation.html` lleva una versión corta, para que se lea proyectada: si cambia el flujo, cambiad las dos.

```mermaid
flowchart TB
  T[("Tesoro: última subasta de Letras a 12 meses")] -->|scripts/precompute.py| P[data/panel.json]
  B[("Banco de España: tabla 19.7")] -->|scripts/precompute.py| P
  I[("INE: IPC, serie IPC290750")] -->|scripts/precompute.py| P
  P -->|GET /api/panel| W[Página: cifras con fecha y fuente]
  U[Usuario] -->|POST /api/ask| A{{"Analista: core/agent.py (Groq)"}}
  A -->|"MCP /mcp: tools/call"| H["Herramientas: core/tools.py"]
  H -->|get_metric lee| P
  A -->|borrador| V["core/verify.py: ¿cada cifra sale de una herramienta?"]
  V -->|"no: un reintento"| A
  V -->|"A2A /a2a: message/send"| R{{"Revisor: core/reviewer.py (Gemini)"}}
  R -->|"MCP: recalcula"| H
  R -->|"objeciones: una corrección"| A
  R -->|veredicto| W2[Página: respuesta + traza]
  O[Otro agente] -->|"MCP /mcp"| H
  classDef pre fill:#dbeafe,stroke:#1e3a8a;
  classDef vivo fill:#fef3c7,stroke:#b45309;
  class T,B,I,P,W pre;
  class U,A,H,V,R,W2,O vivo;
```

| Paso | Entra | Lo transforma | Sale | ¿Cuándo? | ¿Modelo? |
|---|---|---|---|---|---|
| Fuentes | Tesoro (copia a mano en `data/raw/`), Banco de España e INE (se descargan; si falla, la copia de `data/raw/`) | `scripts/precompute.py` | `data/panel.json`: tipo de las Letras con días y TAE, depósito hasta 1 año, cuenta e IPC | Antes, a mano | No |
| Panel | `panel.json` | `GET /api/panel` | Tarjetas con unidad, fecha y fuente | Al abrir la página (caché CDN 1 h) | No |
| Pregunta | Texto del usuario | El analista (`core/agent.py`) elige herramientas | Borrador de respuesta | Al preguntar | Sí (Groq, `gpt-oss-120b`) |
| Herramientas | Argumentos del modelo, por MCP | `core/tools.py`: `get_metric`, `net_return`, `real_return`… | JSON con cifras y unidad | Al preguntar | No |
| Verificación | Borrador + salidas de las herramientas | `core/verify.py` | Verificada o cifras señaladas; si hay cifras sin respaldo, el analista lo intenta una vez más | Al preguntar | No |
| Revisión | Pregunta, borrador y pruebas, por A2A | `core/reviewer.py`: primero el código, luego otro modelo que puede recalcular por MCP | Aprobada u objeciones; con objeciones, el analista corrige una vez | Al preguntar, si `REVIEWER=on` | Sí (Gemini, otro modelo que el analista) |
| MCP | JSON-RPC de otro agente | `core/mcp_server.py` | Resultado de la herramienta | Cuando otro agente llama | No (el modelo es el del otro) |
