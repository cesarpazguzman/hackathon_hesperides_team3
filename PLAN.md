# Plan del equipo 3

El enunciado está en `docs/enunciado.md`. Todas las horas son peninsulares.
- **Entrega en Canvas:** miércoles 9 a las 19:00. Nos ponemos como límite las **18:00**.
- **Defensa:** miércoles 9 a partir de las 20:00, 8 minutos más 5 de preguntas.

## 1. Lo que proponemos construir (se confirma a las 14:00)

Una propuesta concreta para no perder la tarde decidiendo. Si a las 14:00 alguien tiene otra mejor, se cambia, y se
apunta en `docs/decisiones.md` por qué.

> **«¿Dónde dejo mis ahorros a 12 meses?»** Para un ahorrador particular en España que tiene, por ejemplo,
> 10.000 € y duda entre **Letras del Tesoro, un depósito a plazo o dejarlo en la cuenta**. Decide dónde los pone.
> Ve cuánto le queda **neto** (después del 19 % de retención) y **real** (después de la inflación), cada cifra con su
> fuente y su fecha.

**Punto de partida: 2 (de agente a agente) sobre el 1 (de agente a herramienta).**

```
Usuario ──► Analista ──MCP──► nuestras herramientas (tipos, neto, real)
              │  propone
              ▼
            Revisor (otro modelo) ──MCP──► las mismas herramientas, para volver a calcular
              │  «aprobado» o «objeciones: ...»   (por A2A)
              ▼
            Analista corrige una vez ──► el usuario ve la respuesta Y la conversación entre los dos
```

- **Analista** (gpt-oss en Groq): con las herramientas por **MCP**, propone la comparación para el importe y el plazo del
  usuario.
- **Revisor** (Gemini, otro modelo y otro prompt): recibe la propuesta por **A2A**. Solo ve lo que le manda el
  analista, no su contexto. Recalcula cada cifra con las mismas herramientas y comprueba las convenciones: bruto o
  neto, tipo nominal o TAE, fecha del dato. Contesta «aprobado» o una lista de objeciones.
- **Por qué hace falta el protocolo (en una línea):** el revisor solo es independiente si no comparte memoria con
  el analista. Lo que los une es un mensaje con un formato fijo. Ese revisor podría ser el agente de otro equipo o de
  otra entidad.
- **Por qué este problema:**
  - Es una decisión real y de hoy.
  - Las cifras son posteriores a la fecha de corte del modelo: tiene que usar herramientas.
  - Tiene un rigor financiero que se puede comprobar:
    - Letras al descuento.
    - TAE frente a tipo nominal.
    - Retención del 19 %.
    - Rentabilidad real con el IPC.
- **Qué NO entra:**
  - Fondos, bolsa y cripto.
  - Recomendaciones personalizadas («compra X»).
  - El punto 3 del enunciado (varios agentes escribiendo a la vez): menos es más.

**Datos (precalculados por Python, cada uno con URL y fecha):**
- Tipo medio de la última subasta de Letras a 12 meses (Tesoro Público).
- Tipo medio de los depósitos nuevos a 1 año (Banco de España).
- IPC interanual (INE).
- Opcional: €STR o el tipo de depósito del BCE como referencia.

**Plan B si se cae lo del dato oficial:** el usuario escribe el tipo que le ofrece su banco y las herramientas
calculan igual.

## 2. Reparto: lo que construye y defiende cada uno

| | Parte | Puntos del enunciado que defiende | Construye |
|---|---|---|---|
| **A** | **Problema, datos y rigor financiero** | Problema y utilidad (20), rigor financiero (15) | `scripts/precompute.py` con las fuentes reales. Las herramientas del dominio en `core/tools.py`: `get_rate`, `net_return`, `real_return`, con fórmulas y convenciones. El contenido de `evaluation/questions.json`, con la respuesta calculada por Python. `docs/flujo.md`. Convenciones en `docs/decisiones.md`. |
| **B** | **Agentes y protocolo** | Agentes dentro del producto (20), decisiones de ingeniería (8) | Un cliente MCP para que el analista use las herramientas **por el protocolo** y no por dentro: `core/mcp_client.py`. El revisor: `core/reviewer.py`. A2A: `/.well-known/agent-card.json` y `POST /a2a` con `message/send`. La ronda analista → revisor → analista en `core/agent.py`. `docs/protocolos.md`. |
| **C** | **Producto, medición y velocidad** | Medición (15), el extra de velocidad, el enlace | La web: respuesta y conversación entre los dos agentes, en una sola pantalla. Los tiempos en cada paso: **modelo** frente a **mensaje**. `scripts/evaluate.py` y `scripts/benchmark.py`, con latencia p50/p95 y mensajes por segundo de `/mcp` y `/a2a`. `docs/medicion.md`. Vercel y la presentación. |

**Para los tres:**
- **Defensa (15):** cada uno, 2 minutos de lo suyo.
- **Colaboración (7):** commits de los tres a lo largo de todo el día.
- **Preguntas que todos deben saber contestar:**
  - ¿Cuál es tu parte?
  - ¿Con qué agente y modelo la construiste?
  - ¿Qué falló y cómo lo arreglaste?
  - ¿Qué hace el modelo y qué hace el código?

### Lo que se cierra a las 15:00 para poder trabajar en paralelo

Lo escribe B en `docs/decisiones.md` y lo aprueban A y C. A partir de ahí, cada uno trabaja contra ese contrato y con
datos de mentira hasta que llegue lo de los demás.

1. **Herramientas** (A): nombre, parámetros y lo que devuelven. Ejemplo:

   ```
   net_return(amount, annual_rate_pct, days, tax_pct=19)
     → {"gross", "tax", "net", "unit": "EUR", "source", "date"}
   ```
2. **Mensaje del analista al revisor** (B): la pregunta, la respuesta propuesta y las llamadas a herramientas con
   sus salidas.
3. **Respuesta del revisor** (B):

   ```
   {"verdict": "approved" | "objections", "objections": [{"claim", "reason"}]}
   ```
4. **Lo que devuelve `/api/ask`** (C): lo de ahora más `"dialogue"`, que es la lista de mensajes A2A, y en cada paso
   `"model_seconds"` y `"transport_seconds"`.

## 3. Trabajar juntos (y que se vea en el repositorio)

- **Issues:** una por tarea de este plan, con su responsable. Las crea A a las 14:15. Cada PR cierra una issue
  (`Closes #N`).
- **Ramas y PR:**
  - Cada uno en su rama (`a/...`, `b/...`, `c/...`) o en su worktree: `git worktree add ../team3-b b/a2a`.
  - **PR pequeños**, revisados por **otra** persona. Nadie fusiona el suyo.
  - **Fusionar a `main` al menos a las 15:00, 17:00 y 19:00:** el historial tiene que cubrir el día entero.
- **Rastro de los agentes:**
  - Los commits hechos con agente llevan `Co-Authored-By`.
  - Cada PR dice en la descripción qué agente y modelo se usó y qué se le pidió.
  - Los errores que cometa el agente se apuntan en `docs/decisiones.md`.
- **Encargos al agente:**
  - Objetivo, archivos, el test que lo comprueba y «pregúntame antes de empezar».
  - Modo plan para lo grande. Leed el plan antes de aceptarlo.
- **Para entender lo vuestro:**
  - Al cerrar cada bloque, pedidle «explícame línea a línea lo que hemos hecho».
  - Después, `/tribunal`.
- **Hasta ahora todo el historial es de una sola persona.** A y B tienen que hacer su primer commit **hoy antes de
  las 15:00**.

## 4. Martes 8

| Hora | Qué | Quién |
|---|---|---|
| 13:30-14:00 | **Todos con la base en marcha**: clonar, `.venv`, `pytest` en verde, `.env` y una pregunta en local. Leer este plan. | Todos |
| 14:00-14:15 | **Decidir**: ¿esta propuesta u otra? Una frase «resuelve X para Y». Escribirla en `docs/decisiones.md` y hacer commit. | Todos, escribe A |
| 14:15-15:00 | Issues en GitHub (A). Contrato de la sección 2 (B). Boceto de la pantalla con la conversación (C). | Cada uno |
| 15:00 | **Fusión 1**: decisiones, contrato y issues en `main`. | Todos |
| 15:00-17:00 | **A:** descargar los datos con URL y fecha, `scripts/precompute.py`, herramientas `get_rate`, `net_return` y `real_return` con tests (valores comprobados a mano o con Excel). **B:** `core/mcp_client.py` y el analista llamando por MCP. Tests con el `TestClient`. **C:** la web pinta `dialogue` y los tiempos, con una respuesta de mentira. Primer `scripts/benchmark.py` contra `/mcp`. | Cada uno |
| 17:00 | **Fusión 2** y despliegue. El analista solo ya funciona en Vercel con los datos reales. | Todos |
| 17:00-19:00 | **A:** banco de **15 preguntas** con respuesta de Python, revisadas a mano, una de ellas «no se puede saber». Se congela. **B:** `core/reviewer.py`, agent card y `POST /a2a`, sin enchufar todavía. **C:** `python -m scripts.evaluate --label before`, con **el analista solo**. Benchmark en Vercel: es el «antes» de velocidad. | Cada uno |
| 19:00 | **Fusión 3** y despliegue. El «antes» está medido y apuntado en `docs/medicion.md`. | Todos |
| 19:00-20:30 | B enchufa el revisor detrás de un interruptor, la variable `REVIEWER=on`. A y C prueban preguntas raras en el enlace y abren issues con lo que falle. | Todos |
| Noche | Nada grande. Cada uno, 15 minutos de `/tribunal` sobre lo suyo. Dormid. | |

## 5. Miércoles 9

| Hora | Qué | Quién |
|---|---|---|
| 09:00-11:00 | **El «después»:** `REVIEWER=on`, luego `python -m scripts.evaluate --label after` y `--compare before after`. Es la tabla de calidad: aciertos, verificadas, tokens y segundos. **Que no mejore también vale**, pero hay que explicar por qué. | B y C |
| 09:00-11:00 | **El extra de velocidad:** separar `model_seconds` de `transport_seconds`. Decidir qué es «rápido», por ejemplo «el protocolo es menos del 10 % del tiempo total y una respuesta tarda menos de 15 s». **Cambiar una cosa y volver a medir**, por ejemplo reutilizar la conexión HTTP o llamar a las herramientas en paralelo. | C, con B |
| 09:00-11:00 | Rigor: repasar cada fórmula y convención con un caso hecho a mano. Diagrama final en `docs/flujo.md`, que marque lo precalculado, lo que se calcula al usarlo y por dónde va cada protocolo. | A |
| 11:00 | **Fusión 4.** | Todos |
| **12:00** | **Congelar funcionalidades.** Desde aquí solo arreglos pequeños, por PR. | Todos |
| 12:00-15:00 | README, `docs/decisiones.md` (stack y alternativas, errores), `docs/medicion.md` con las dos tablas, diapositivas en `web/presentation.html` y `DEFENSA.md`. Alguien de fuera abre el enlace sin nosotros: ¿lo entiende? | Cada uno lo suyo |
| 15:00-17:00 | Ensayos con reloj: 2 minutos y 30 segundos por persona, 8 en total. `/tribunal` por turnos, y cada uno pregunta sobre la parte de otro. | Todos |
| **18:00** | **Entrega en Canvas**: repo y enlace. Probarlo en incógnito y desde el móvil. | C |
| 19:00 | Cierra Canvas. **No se toca el despliegue.** | |
| 20:00 | Defensa. Abrir la web antes y tener una pregunta de demo que sepamos que sale bien. | Todos |

## 6. Cómo sumamos cada punto

| Criterio | Puntos | Qué enseñamos |
|---|---|---|
| Problema y utilidad | 20 | Una persona, una decisión, cifras de hoy con su fuente. La demo empieza por el usuario, no por la técnica. |
| Agentes dentro del producto | 20 | En la web se ve la conversación analista ↔ revisor (A2A). Las herramientas van por MCP en cada pregunta, no solo mientras programamos. |
| Rigor financiero | 15 | Neto, real, TAE frente a nominal, la fecha de cada dato. Convenciones escritas. Un caso hecho a mano que cuadra. |
| Medición | 15 | La tabla de antes (analista solo) y después (con revisor) sobre un banco congelado. Y la tabla de velocidad antes y después del cambio. |
| Defensa | 15 | Cada uno su parte en 2 minutos y 30 segundos. Ensayado. |
| Decisiones de ingeniería | 8 | Por qué MCP y A2A a mano, por qué Vercel y por qué dos modelos. La alternativa más barata que descartamos. |
| Colaboración | 7 | Issues, PR revisados por otro, commits de los tres desde hoy y el rastro de los agentes. |

## 7. Riesgos y qué hacemos

| Riesgo | Qué hacemos |
|---|---|
| Groq o Gemini fallan o limitan las peticiones durante la demo | Cada agente tiene un proveedor de reserva (`core/llm.py`). Llevamos grabado un vídeo de 30 s de la demo. |
| Analista y revisor juntos tardan demasiado en Vercel | Medirlo el martes a las 19:00. Si pasa de unos 20 s: herramientas más gruesas, `reasoning_effort` bajo y una sola ronda de revisión. |
| El dato oficial no se puede descargar automáticamente | CSV guardado a mano en `data/raw/` con su URL y la fecha de descarga. Precalculado, no en vivo. |
| Llamar por HTTP a nuestro propio despliegue | La URL va en una variable de entorno (`SELF_URL`). En los tests, `TestClient`. Si falla, se cae a llamar por dentro **y se marca en la traza**. |
| Nos pasamos de alcance | Lo de la sección 1 es el máximo. Lo que no esté a las 12:00 del miércoles no entra. |

## Checklist de entrega

Antes de entregar: lanzar «Datos del día» con `force_kimi` (17:00-17:30), comprobar la web en incógnito y en el
móvil, y entregar en Canvas a las 18:00. Después, no se toca el despliegue.


- [x] Repo en GitHub, público. Commits y PR de **los tres** (Miguel, César e Ismael) a lo largo de los dos días.
- [ ] Un enlace que funciona sin nosotros, desde el móvil y en incógnito. **Comprobarlo antes de entregar.**
- [x] Para quién es y qué decide. Las cifras, con fuente y fecha.
- [x] Dos piezas que hablan por protocolo **cuando alguien lo usa**: MCP y A2A. Se ve qué se dicen (web: «Qué se han dicho»).
- [x] Diagrama de flujo con lo precalculado, lo que se calcula al usarlo y los protocolos (`docs/flujo.md` y las tres transparencias).
- [x] Por qué ese stack y qué alternativa descartamos (`docs/decisiones.md`).
- [x] Algo de clase dentro del producto: bucle con presupuesto, verificación de cifras, MCP, A2A y medición.
- [x] Tabla de antes y después: la de velocidad (`docs/medicion.md`). La de calidad no se pasó por los modelos (las claves se quedan en Vercel); en su lugar, pruebas a mano en producción.
- [x] Menos es más: una pantalla.
- [x] Claves solo en Vercel y en los secretos de GitHub (Kimi). Límite contra bots activo y `/a2a` con token.
