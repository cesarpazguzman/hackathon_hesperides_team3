# Protocolos de agentes: chuleta

El tema del hackathon: cómo habla un agente con una herramienta y cómo habla un agente con otro agente.
Verificad cada dato en la fuente antes de defenderlo: esto es un resumen para orientarse, no una cita.

| | Habla… | Mensajes | Transporte | Para qué |
|---|---|---|---|---|
| **MCP** (Model Context Protocol, Anthropic 2024, hoy en la Linux Foundation) | agente ↔ herramienta / datos | JSON-RPC 2.0: `initialize`, `tools/list`, `tools/call`, `resources/*`, `prompts/*` | stdio (local) o Streamable HTTP (remoto) | Darle a cualquier agente (Claude Code, Codex, Cursor…) nuestras herramientas sin reescribirlas para cada uno |
| **A2A** (Agent2Agent, Google 2025, Linux Foundation) | agente ↔ agente | JSON-RPC 2.0 sobre HTTP: `message/send`, `message/stream`, `tasks/get`; una **Agent Card** en `/.well-known/agent-card.json` describe al agente | HTTP + SSE, notificaciones push | Pasar una **tarea** a otro agente opaco (no ves sus herramientas) y seguir su estado: `submitted → working → completed` |
| **ACP** (Agent Communication Protocol, IBM/BeeAI) | agente ↔ agente | REST, mensajes multiparte | HTTP | Parecido a A2A; se ha ido integrando en A2A |
| **ACP** (Agent Client Protocol, Zed) | editor ↔ agente de código | JSON-RPC | stdio | Que un editor use cualquier agente de código. Ojo: mismo acrónimo, otra cosa |

**Regla para la defensa:** MCP = herramientas (el agente sigue al mando). A2A = delegar (el otro agente decide cómo).

## Lo que tenemos: dos protocolos dentro del producto

Cada vez que alguien pregunta en la web, pasan estos mensajes (se ven en `dialogue` de `/api/ask`):

```
Usuario ─► /api/ask ─► Analista (gpt-oss, Groq)
                         │ tools/list, tools/call   ── MCP ──►  /mcp  (nuestras herramientas)
                         │ message/send             ── A2A ──►  /a2a  Revisor (Gemini, otro modelo)
                         │                                         │ tools/list, tools/call ── MCP ──► /mcp
                         │ ◄── Task completed {verdict, objections}┘
                         │ si hay objeciones, corrige UNA vez
                         ▼
                      respuesta + review + dialogue + timing
```

| Pieza | Archivo | Qué hace |
|---|---|---|
| Servidor MCP | `core/mcp_server.py`, `POST /mcp` | `initialize`, `ping`, `tools/list`, `tools/call`. Sin estado. Las herramientas salen de `core/tools.py` |
| Cliente MCP | `core/mcp_client.py` | El analista y el revisor piden y ejecutan las herramientas por HTTP a `{SELF_URL}/mcp` |
| Servidor A2A | `core/a2a_server.py`, `POST /a2a`, `GET /.well-known/agent-card.json` | El revisor como agente A2A: `message/send` → `Task` terminada |
| Cliente A2A | `core/a2a_client.py` | El analista manda su propuesta al revisor |
| Revisor | `core/reviewer.py` | Código (cada cifra sale de una prueba) + LLM (convenciones), puede recalcular por MCP |

**Interruptores** (variables de entorno): `SELF_URL` (sin ella todo va por dentro y la traza dice `local`),
`REVIEWER=on|off`, `REVIEWER_PROVIDER` (por defecto `gemini`), `A2A_TOKEN` y `MCP_TOKEN` (si están, exigen
`Authorization: Bearer`). Si un mensaje no llega, se hace por dentro y la traza dice `local (MCP falló)` o
`local (A2A falló)`: el usuario recibe su respuesta y nosotros vemos el fallo.

### Qué es estándar y qué es nuestro

| | Estándar (lo respetamos) | Nuestro (lo decidimos y lo defendemos) |
|---|---|---|
| MCP | JSON-RPC 2.0, métodos y formato de `tools/list` y `tools/call`, transporte Streamable HTTP, cabecera `MCP-Protocol-Version` | Sin sesión ni SSE (`GET /mcp` → 405). Nuestro cliente se salta `initialize` porque el servidor es nuestro y no guarda nada: un viaje menos por pregunta. Contra un servidor de otro, habría que mandarlo |
| A2A | JSON-RPC 2.0, `message/send`, `Message` con `parts` (`text`, `data`), `Task` con `status.state` y `artifacts`, Agent Card en `/.well-known/agent-card.json` | Solo `message/send` y la tarea vuelve ya terminada (`completed` o `failed`): sin streaming, sin push, sin guardar tareas (`tasks/get` → `-32001`). El **contenido** de la parte `data` (`{question, answer, evidence}` → `{verdict, objections}`) es nuestro contrato (`docs/decisiones.md`, §2) |

### Por qué A2A y no llamar a una función

Lo pregunta el enunciado: «decid en una línea por qué hace falta». **El revisor solo es independiente si no comparte
memoria con el analista.** Por A2A solo ve lo que le llega en el mensaje (la pregunta, la respuesta y las pruebas),
usa otro modelo y otro prompt, y podría estar en otro servidor o ser de otro equipo sin cambiar el analista: basta
con su tarjeta. Con una función, por la puerta de atrás podría leer el contexto del analista, y la frontera sería
una promesa, no un formato.

El coste: un viaje HTTP más y un LLM más por pregunta. Se mide (ver abajo) y se puede apagar con `REVIEWER=off`.

### Verlo a mano (para la defensa)

```bash
U=https://hackathonhesperidesteam3.vercel.app
curl -s $U/mcp -H 'content-type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
curl -s $U/.well-known/agent-card.json
# /a2a exige el token (A2A_TOKEN en Vercel):
curl -s $U/a2a -H 'content-type: application/json' -H "Authorization: Bearer $A2A_TOKEN" -d '{"jsonrpc":"2.0",
  "id":"1","method":"message/send","params":{"message":{"role":"user","messageId":"m1","kind":"message","parts":[
  {"kind":"data","data":{"question":"¿2 por 21?","answer":"Son 43.","evidence":[]}}]}}}'
# → Task completed con {"verdict": "objections", "objections": [{"claim": "43", ...}]}

# Conectar Claude Code a nuestras herramientas
claude mcp add --transport http equipo3 $U/mcp
```

### Un error que nos enseñó cómo va el transporte

Con `SELF_URL` en Vercel, el primer `tools/list` tardó 30 s y cayó a «por dentro». `/api/ask` era `async` y
ejecutaba el agente (bloqueante) en el bucle de eventos: la instancia no podía contestar a su propio `/mcp`. Ahora
el agente y el revisor corren en un hilo aparte (`run_in_threadpool`). Detalle en `docs/decisiones.md`.

## «Qué cambia cuando el protocolo tiene que ser rápido»

- **Latencia por vuelta**: cada `tools/call` es un viaje de red + una vuelta del LLM. Menos vueltas = herramientas
  más gruesas (una que devuelva todo lo necesario) y llamadas a herramientas en paralelo.
- **Conexión**: stdio local (microsegundos) vs HTTP remoto (decenas de ms) vs arranque en frío serverless (cientos de
  ms a segundos). Reutilizar conexiones (keep-alive, HTTP/2) y sesiones con estado ahorran el `initialize`.
- **Streaming** (SSE en Streamable HTTP o `message/stream` en A2A): no baja el tiempo total, pero sí el tiempo hasta
  el primer resultado que ve el usuario.
- **Serialización**: JSON es cómodo y lento; para mucho volumen o tiempo real, binario (protobuf/gRPC). Hay propuestas
  de transportes gRPC para MCP/A2A.
- **Cachear**: `tools/list` no cambia (`listChanged: false`); resultados deterministas se pueden cachear.
- **Lo más rápido es no llamar al modelo**: lo determinista, precalculado (sesión 6).

### Cómo lo medimos nosotros

`/api/ask` devuelve `timing`: `model_seconds` (lo que tardan los LLM, analista y revisor), `transport_seconds` (lo
que tardan los mensajes MCP y A2A de ida y vuelta, **sin** el modelo que haya detrás: al viaje A2A se le resta lo
que tardó el LLM del revisor) y `total_seconds`. Cada mensaje lleva sus segundos en `dialogue`. Las cifras de antes y
después, en `docs/medicion.md`.
