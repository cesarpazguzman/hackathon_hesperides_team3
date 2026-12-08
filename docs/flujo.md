# Cómo fluyen los datos

Qué entra, qué lo transforma y qué ve el usuario. Azul: calculado de antemano. Amarillo: se calcula al usarlo.
Actualizad nombres y fuentes cuando tengamos el enunciado (el mismo diagrama está en `web/presentation.html`).

```mermaid
flowchart LR
  F[(Fuentes del enunciado)] -->|scripts/precompute.py| P[data/panel.json]
  P -->|GET /api/panel| W[Página: cifras]
  U[Usuario] -->|pregunta| A{{Agente: bucle en core/agent.py}}
  A -->|tool call| H[Herramientas Python: core/tools.py]
  H --> P
  A -->|respuesta| V[core/verify.py]
  V -->|cifras con respaldo| W2[Página: respuesta + traza]
  O[Otro agente] -->|MCP POST /mcp| H
  classDef pre fill:#dbeafe,stroke:#1e3a8a;
  classDef vivo fill:#fef3c7,stroke:#b45309;
  class F,P,W pre;
  class U,A,H,V,W2,O vivo;
```

| Paso | Entra | Lo transforma | Sale | ¿Cuándo? | ¿Modelo? |
|---|---|---|---|---|---|
| Precálculo | Fuentes | `scripts/precompute.py` | `data/panel.json` | Antes (a mano o en un cron) | No |
| Panel | `panel.json` | `GET /api/panel` | Tarjetas con unidad, fecha y fuente | Al abrir la página (caché CDN 1 h) | No |
| Pregunta | Texto del usuario | `core/agent.py` elige herramientas | Borrador de respuesta | Al preguntar | Sí |
| Herramientas | Argumentos del modelo | `core/tools.py` (Python) | JSON con cifras | Al preguntar | No |
| Verificación | Respuesta + salidas de herramientas | `core/verify.py` | Verificada o cifras señaladas | Al preguntar | No |
| MCP | JSON-RPC de otro agente | `core/mcp_server.py` | Resultado de la herramienta | Cuando otro agente llama | No (el modelo es el del otro) |
