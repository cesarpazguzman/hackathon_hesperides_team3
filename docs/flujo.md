# Cómo fluyen los datos

Qué entra, qué lo transforma y qué ve el usuario. Azul: calculado de antemano. Amarillo: se calcula al usarlo.
`web/presentation.html` cuenta lo mismo en tres transparencias, una por flujo: si cambia el flujo, cambiad las dos.

```mermaid
flowchart TB
  subgraph DIA["Cada día a las 06:00 · GitHub Action «Datos del día»"]
    T[("Tesoro · Banco de España · INE")] -->|scripts/precompute.py| P[data/panel.json]
    E[("BCE · Eurostat · OIS · Eurex · Kalshi · Polymarket")] -->|scripts/precompute_ecb.py| K{{"Predictor: Kimi (~4 min)"}}
    K -->|predicción + razones, cifras comprobadas por Python| J[data/ecb/analyst.json]
    P --> G[pytest y commit a main]
    J --> G
  end
  G -->|Vercel despliega| V[(Vercel)]

  P -->|"GET /api/compare: net_return y real_return"| W[Web: tres tarjetas y la que más deja]
  J -->|GET /api/ecb| WE[Web: tarjeta del BCE]

  U[Usuario] -->|POST /api/ask| A{{"Analista: core/agent.py (gpt-oss, Groq)"}}
  A -->|"MCP /mcp: tools/list, tools/call"| H["Herramientas: core/tools.py"]
  H -->|get_metric lee| P
  H -->|ecb_outlook lee| J
  A -->|borrador| VR["core/verify.py: ¿cada cifra sale de una herramienta?"]
  VR -->|"no: un reintento"| A
  VR -->|"A2A /a2a: message/send"| R{{"Revisor: core/reviewer.py (Gemini)"}}
  R -->|"MCP: recalcula"| H
  R -->|"objeciones: una corrección"| A
  R -->|veredicto| W2[Web: respuesta, mensajes MCP/A2A y tiempos]
  O[Otro agente] -->|"MCP /mcp"| H

  classDef pre fill:#dbeafe,stroke:#1e3a8a;
  classDef vivo fill:#fef3c7,stroke:#b45309;
  class T,E,K,P,J,G,W,WE pre;
  class U,A,H,VR,R,W2,O vivo;
```

| Paso | Entra | Lo transforma | Sale | ¿Cuándo? | ¿Modelo? |
|---|---|---|---|---|---|
| Datos del ahorro | Tesoro (copia a mano en `data/raw/`), Banco de España e INE (se descargan; si falla, la copia de `data/raw/`) | `scripts/precompute.py`, que comprueba las cifras antes de escribir | `data/panel.json`: Letras con días y TAE, depósito hasta 1 año, cuenta e IPC | Cada día a las 06:00 (Action) o a mano | No |
| Predictor del BCE | BCE (tipos, €STR, comunicado y actas), Eurostat, curva OIS, Eurex, Kalshi y Polymarket | `scripts/precompute_ecb.py` (`core/ecb`): Python monta el paquete, **Kimi** predice y resume, Python comprueba las cifras que cita | `data/ecb/analyst.json`: datos con fuente y fecha, la predicción con sus probabilidades y razones | Cada día a las 06:00 (Action), unos 5 min | Sí (Kimi), de antemano |
| Publicación | Los dos archivos | `pytest`; si pasan, commit a `main` | Vercel despliega solo | Después de lo anterior | No |
| Tarjetas | Importe del usuario | `GET /api/compare` (`core/overview.py`) con `net_return` y `real_return` | Neto, neto anualizado y real de las tres opciones, la que más deja y una frase | Al abrir la página o cambiar el importe | No |
| Tarjeta del BCE | `analyst.json` | `GET /api/ecb` | Tipo de depósito, próxima reunión y la predicción marcada como opinión, con su fecha | Al abrir la página | No |
| Pregunta | Texto del usuario | El analista (`core/agent.py`) elige herramientas | Borrador de respuesta | Al preguntar | Sí (Groq, `gpt-oss-120b`) |
| Herramientas | Argumentos del modelo, por MCP | `core/tools.py`: `get_metric`, `net_return`, `real_return`, `ecb_outlook`… | JSON con cifras, unidad, fuente y fecha | Al preguntar | No |
| Verificación | Borrador + salidas de las herramientas | `core/verify.py` | Verificada o cifras señaladas; si hay cifras sin respaldo, el analista lo intenta una vez más | Al preguntar | No |
| Revisión | Pregunta, borrador y pruebas, por A2A | `core/reviewer.py`: primero el código, luego otro modelo que puede recalcular por MCP | Aprobada u objeciones; con objeciones, el analista corrige una vez | Al preguntar (`REVIEWER=on`) | Sí (Gemini, otro modelo que el analista) |
| MCP para otros | JSON-RPC de otro agente | `core/mcp_server.py` | Resultado de la herramienta | Cuando otro agente llama | No (el modelo es el del otro) |

**Por qué el predictor no habla por A2A en directo:** razona unos 4 minutos y nadie espera eso en una web. Trabaja
antes y deja su análisis en un archivo, que el analista lee por MCP (`ecb_outlook`) y cita como «de otro modelo, con
datos de tal fecha». Lo lento y caro, una vez al día; lo rápido, al preguntar.
