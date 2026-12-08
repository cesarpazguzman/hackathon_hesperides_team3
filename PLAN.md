# Plan del equipo 3

Hora peninsular. Entrega en Canvas: **miércoles 9 a las 19:00** (nos ponemos como límite las 18:00: el enlace se
prueba antes y tiene que funcionar). Defensas: miércoles 9, 20:00-21:30.

## Reparto: cada persona construye y defiende una parte

| | Parte | Construye | Defiende (~2 min) y lidera estas preguntas |
|---|---|---|---|
| **A** | **Problema y datos** | `docs/enunciado.md`, `docs/decisiones.md`, `scripts/precompute.py`, las herramientas del dominio en `core/tools.py`, `docs/flujo.md` | Qué problema y para quién · el diagrama de flujo · qué está precalculado y qué se calcula al usarlo · en qué paso hace falta una persona |
| **B** | **Agente y protocolo** | `core/agent.py` (prompt, bucle, presupuesto), `core/verify.py`, `core/mcp_server.py` (o A2A si el enunciado lo pide), `docs/protocolos.md` | Qué hace el modelo y qué el código · dónde está el bucle y quién comprueba · qué tiene nuestro arnés · el protocolo y qué cambia si tiene que ser rápido |
| **C** | **Producto y medición** | `web/`, despliegue en Vercel, claves y `core/rate_limit.py`, `evaluation/questions.json`, `scripts/evaluate.py`, `docs/medicion.md`, `web/presentation.html` | Por qué este stack y qué alternativa era más barata · la tabla de antes y después · claves y bots · qué se queda corto |

Todos: saber contestar «¿qué parte es tuya?», «¿con qué agente y modelo lo construisteis?» y «¿qué errores
encontrasteis?». Ninguno puede decir «eso lo hizo el agente y no sé cómo».

## Cómo trabajamos con IA

- **Un agente por persona, cada uno en su rama** (`a/datos`, `b/agente`, `c/web`) o en su worktree
  (`git worktree add ../team3-b b/agente`). Nada directo a `main`: PR pequeños, CI en verde, otra persona lo mira.
- **El repositorio manda**: `AGENTS.md` (convenciones, entra en cada turno) y `docs/decisiones.md` (lo que decidimos
  como equipo). Si el agente decide algo raro, la culpa es de lo que no está escrito: escribidlo ahí.
- **Encargos** al agente: objetivo + archivos + test que lo comprueba + «pregúntame lo que necesites antes de
  empezar». Leed su plan línea por línea antes de aceptarlo (sesión 5: un plan malo lo sigue a rajatabla).
- **Modo plan** para lo grande; cambios pequeños cuando quede poco tiempo.
- **El hook de tests** (`.claude/settings.json`) no deja al agente terminar con tests en rojo.
- **Entender lo tuyo**: al cerrar cada bloque, pídele a tu agente «explícame línea a línea lo que hemos hecho» y
  luego `/tribunal` (skill en `.claude/skills/tribunal`) para que te pregunte sin darte la respuesta.
- **Apuntad para la defensa** en `docs/decisiones.md`, en el momento: qué agente y modelo usasteis, qué falló y cómo
  lo arreglasteis. Al día siguiente no os acordaréis.

## Antes de las 13:00 de hoy (la base ya está hecha)

- [ ] **Todos**: clonar, `uv venv .venv && uv pip install -p .venv -r requirements.txt`, `.venv/bin/pytest -q` en verde,
      `.env` con la clave de Groq (la de las sesiones 5-7), `.venv/bin/python -m scripts.serve` y hacer una pregunta.
- [ ] **C**: subir el repo a GitHub (público o privado invitando a `SimplyJuanjo`), importarlo en Vercel, poner
      `GROQ_API_KEY` (y `GEMINI_API_KEY` de reserva) en las variables de entorno. Comprobar el enlace desde el móvil.
- [ ] **B**: conectar vuestro agente al MCP desplegado (`claude mcp add --transport http equipo3 https://<app>/mcp`) y
      pedirle que use `calculate`. Leer `docs/protocolos.md` y tener claro MCP vs A2A vs ACP.
- [ ] **A**: leer la guía (`sesion-09-guia-de-estudio.pdf`) y repasar `fed-hackathon` y `prima-de-riesgo`: qué
      preguntó el tribunal en el simulacro.

## Martes 8

| Hora | Qué | Quién |
|---|---|---|
| 13:00-13:30 | Leer el enunciado **juntos**. Pegarlo entero en `docs/enunciado.md`. Commit. | Todos |
| 13:30-14:30 | Decidir qué construimos: una frase «resuelve X para Y». Qué entra, qué **no**. Qué está precalculado y qué se calcula al usarlo. Primer diagrama en `docs/flujo.md`. Pasarle al agente el enunciado + `AGENTS.md` en modo plan y pedirle que pregunte. Escribir todo en `docs/decisiones.md`. | Todos, A escribe |
| 14:30-15:00 | Banco de 10-20 preguntas con respuesta calculada por Python, **antes** de tocar el modelo, revisadas a mano. Congelado. | C con A |
| 15:00-20:00 | Construir en paralelo, PR pequeños. A: datos + `scripts/precompute.py` + herramientas. B: prompt, herramientas en el bucle, verificación, protocolo. C: web, despliegue, límites, `scripts/evaluate.py`. | Cada uno lo suyo |
| 20:00-21:00 | Integrar en `main`, desplegar, probar el enlace desde el móvil. `python -m scripts.evaluate --label before`. | Todos |
| Noche | Opcional y pequeño. Dormid: mañana hay que defender. | |

## Miércoles 9

| Hora | Qué | Quién |
|---|---|---|
| 09:00-12:00 | **Una** mejora medida: cambiar UNA pieza (prompt, herramienta, modelo, verificación), `python -m scripts.evaluate --label after`, tabla en `docs/medicion.md`. Que no mejore también vale. | B y C; A pule datos |
| 12:00 | **Congelar funcionalidades.** A partir de aquí, solo arreglos. | Todos |
| 12:00-15:00 | README, diagrama final, por qué el stack, diapositivas (`web/presentation.html`), `DEFENSA.md`. Alguien de fuera abre el enlace sin nosotros: ¿se entiende? ¿algún fallo? | Cada uno su parte |
| 15:00-17:00 | Ensayos con reloj (2 min por persona, 7-8 en total) y `/tribunal` por turnos. | Todos |
| **18:00** | **Entrega en Canvas**: repo + enlace desplegado. Comprobar que el enlace funciona en incógnito. | C |
| 19:00 | Cierra Canvas. No tocar el despliegue. | |
| 20:00 | Defensa. | Todos |

## Checklist de entrega (lo que pide el profesor)

- [ ] Repo en GitHub, público o con invitación a `SimplyJuanjo`.
- [ ] Enlace que funciona sin nosotros, desde el móvil, con nuestro ordenador apagado.
- [ ] Diagrama de flujo: qué entra, qué lo transforma, qué ve el usuario; qué está precalculado y qué no (`docs/flujo.md`).
- [ ] Por qué ese stack y qué alternativa más barata/rápida descartamos (`docs/decisiones.md`).
- [ ] Algo de clase **dentro** del producto: bucle de agente, verificación de cifras, MCP, evaluación…
- [ ] Tabla de antes y después (`docs/medicion.md`).
- [ ] Panel sencillo. Menos es más.
- [ ] Cada persona defiende su parte en ~2 min; 5 min de preguntas.
- [ ] Claves solo en Vercel; límite contra bots activo.
