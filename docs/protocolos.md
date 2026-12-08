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

## Lo que ya tenemos

`servidor_mcp.py` + `POST /mcp` en `app.py`: un servidor MCP **sin estado** sobre HTTP con `initialize`, `ping`,
`tools/list` y `tools/call`. Las herramientas salen del mismo registro que usa nuestro agente (`herramientas.py`):
una función, dos consumidores.

```bash
# Conectar Claude Code al MCP desplegado (o a http://127.0.0.1:8000/mcp en local)
claude mcp add --transport http equipo3 https://<app>.vercel.app/mcp

# A mano, para ver los mensajes en la defensa
curl -s https://<app>.vercel.app/mcp -H 'content-type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

Por qué a mano y no con el SDK oficial (`mcp` en PyPI): ~60 líneas sin dependencias, sin sesión (encaja con las
funciones serverless de Vercel, que no guardan estado entre peticiones) y podemos explicar cada mensaje. Coste: no
tenemos streaming, ni `resources`, ni notificaciones. Si el enunciado los pide, cambiamos al SDK.

## Si el enunciado pide dos agentes que se pasen trabajo (A2A)

Camino corto sobre esta base:
1. `GET /.well-known/agent-card.json` con nombre, descripción, URL y `skills` del agente.
2. `POST /a2a` que acepte `message/send` (JSON-RPC), llame a `agente.investigar` y devuelva una `Task` con estado
   `completed` y la respuesta como `artifact`.
3. Un segundo agente (otro rol: p. ej. «revisor» que verifica al «analista») que llame a ese endpoint.
Tests igual que los de MCP: mensaje de entrada → respuesta esperada.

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
