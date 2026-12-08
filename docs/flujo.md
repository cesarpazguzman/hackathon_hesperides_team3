# Cómo fluyen los datos

Qué entra, qué lo transforma y qué ve el usuario. Azul: calculado de antemano. Amarillo: se calcula al usarlo.
Actualizad nombres y fuentes cuando tengamos el enunciado (el mismo diagrama está en `web/presentacion.html`).

```mermaid
flowchart LR
  F[(Fuentes del enunciado)] -->|precalcular.py| P[datos/panel.json]
  P -->|GET /api/panel| W[Página: cifras]
  U[Usuario] -->|pregunta| A{{Agente: bucle en agente.py}}
  A -->|tool call| H[Herramientas Python: herramientas.py]
  H --> P
  A -->|respuesta| V[verificar.py]
  V -->|cifras con respaldo| W2[Página: respuesta + traza]
  O[Otro agente] -->|MCP POST /mcp| H
  classDef pre fill:#dbeafe,stroke:#1e3a8a;
  classDef vivo fill:#fef3c7,stroke:#b45309;
  class F,P,W pre;
  class U,A,H,V,W2,O vivo;
```

| Paso | Entra | Lo transforma | Sale | ¿Cuándo? | ¿Modelo? |
|---|---|---|---|---|---|
| Precálculo | Fuentes | `precalcular.py` | `datos/panel.json` | Antes (a mano o en un cron) | No |
| Panel | `panel.json` | `GET /api/panel` | Tarjetas con unidad, fecha y fuente | Al abrir la página (caché CDN 1 h) | No |
| Pregunta | Texto del usuario | `agente.py` elige herramientas | Borrador de respuesta | Al preguntar | Sí |
| Herramientas | Argumentos del modelo | `herramientas.py` (Python) | JSON con cifras | Al preguntar | No |
| Verificación | Respuesta + salidas de herramientas | `verificar.py` | Verificada o cifras señaladas | Al preguntar | No |
| MCP | JSON-RPC de otro agente | `servidor_mcp.py` | Resultado de la herramienta | Cuando otro agente llama | No (el modelo es el del otro) |
