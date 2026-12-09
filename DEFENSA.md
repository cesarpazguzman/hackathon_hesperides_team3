# Defensa: guion y respuestas

8 minutos de exposición y 5 de preguntas. **Tres transparencias, una por persona** (`/presentation.html`; con la tecla
N salen las notas). El tribunal ya ha probado el enlace y pregunta a partir de eso. Ensayad con reloj.

**Mensaje único que debe quedar:** con la inflación al 4,1 %, dejar los ahorros 12 meses en Letras, en un depósito o
en la cuenta hoy pierde poder de compra; te decimos cuánto en cada una, con datos oficiales y cada cifra comprobada.

## Guion

| Tiempo | Quién | Transparencia | Qué se dice |
|---|---|---|---|
| 0:00-2:40 | **Miguel** | 1 · Lo precalculado | Para quién y qué decide: un ahorrador en España con 10.000 € para un año, ¿Letras, depósito o cuenta? El flujo: fuentes oficiales → Python comprueba → `panel.json` → `net_return`/`real_return` → la web. **Demo:** cambiar el importe en la web. **Mensaje:** ninguna opción gana hoy a la inflación (reales: Letras −1,52 %, depósito −2,07 %, cuenta −3,8 %). Rigor en una frase: Letras al descuento, base 360 y TAE; la retención no es el impuesto; Fisher; neto anualizado para comparar 371 con 365 días. Fuera: fondos, bolsa, cripto y consejos personalizados. |
| 2:40-5:20 | **César** | 2 · Una pregunta | El flujo: Tú → analista ⇄ herramientas (**MCP**) → `verify` ⇄ revisor (**A2A**). **Demo:** «Con 5.000 € en Letras a 12 meses, ¿gano o pierdo poder de compra con la inflación actual?» y abrir «Inspector técnico» → «Mensajes entre agentes». Qué hace el modelo (elegir y redactar) y qué el código (datos, cuentas, comprobar). Por qué A2A: independencia. Un error arreglado. |
| 5:20-8:00 | **Ismael** | 3 · El predictor y la medida | El flujo: Action a las 06:00 → datos y mercados → **Kimi** → `analyst.json` → **MCP** `ecb_outlook` → analista. La predicción de hoy, como opinión con fecha. Qué es «rápido» y la tabla de antes y después (2,13 → 1,22 s). Cierre: dónde hace falta una persona y el mensaje único. |

**Frases puente:**
- Miguel → César: «Y si tienes una pregunta concreta, la responde un agente. César os enseña cómo».
- César → Ismael: «El BCE no se puede analizar en segundos: lo hace un tercer agente antes. Ismael».

**Plan B de la demo:** si Groq o la red fallan, `/?sample` enseña una respuesta de mentira con la misma forma y la
etiqueta «de mentira». **No uséis «¿Dónde dejo mis ahorros a 12 meses?»:** contesta solo con el depósito (ver
`docs/medicion.md`).

## Las preguntas de la guía, con quién contesta

| # | Pregunta | Quién | Respuesta (corta, con archivo o cifra) |
|---|---|---|---|
| 1 | ¿Qué problema resuelve y para quién? | Miguel | Un ahorrador particular en España con, por ejemplo, 10.000 € a 12 meses: ¿Letras, depósito o cuenta? Le damos neto, neto anualizado y real de las tres con datos oficiales (Tesoro, subasta del 01/12/2026; Banco de España, octubre de 2026; INE, noviembre de 2026) y el BCE que viene. Hallazgo: con el IPC al 4,1 %, las tres pierden poder de compra en un año. |
| 2 | ¿Qué stack y por qué? ¿Había otro más barato o más rápido? | Ismael | FastAPI + HTML en Vercel: un push publica la API, MCP, A2A y la web en el mismo sitio (sesión 7). Groq gratis y rápido al preguntar; Kimi, lento y caro, una vez al día. Más barato: un panel estático sin LLM (ya lo son las tarjetas), pero no respondería preguntas concretas. Más rápido: no llamar al modelo; por eso lo determinista está precalculado. Tabla en `docs/decisiones.md` → Stack. |
| 3 | Flujo de datos de una función | Miguel | `docs/flujo.md`. Un depósito de 10.000 €: el analista pide por MCP `get_metric("deposit_12m")` (2,39 %, Banco de España, octubre de 2026) y `net_return(10000, 2.39)`: bruto 239,00 €, impuesto 45,41 €, neto 193,59 €. `verify` busca cada cifra en esas salidas, el revisor la revisa por A2A y la web enseña la respuesta con sus mensajes. |
| 4 | ¿Qué está precalculado y qué se calcula al usarlo? | Miguel | Precalculado cada día a las 06:00 por una GitHub Action: los datos oficiales (`panel.json`) y el análisis del BCE de Kimi (`analyst.json`). Al usarlo: las cuentas con el importe de cada usuario y las respuestas del analista y el revisor. |
| 5 | ¿Qué de clase hay dentro del producto? | César | Bucle de agente con presupuesto de 8 pasos (s2, s8), herramientas para lo que el LLM no sabe: calcular, la fecha, los datos (s1), verificación de cifras en Python (s5-s6), proveedor de reserva (s2), medir antes de mejorar (s7, s9), AGENTS.md y hook de tests (s3), MCP y A2A propios (tema del hackathon). |
| 6 | ¿Con qué agente y modelo lo construisteis? ¿Qué os costó más? | Todos | Miguel: Claude Code con Claude Opus 5.5; lo que más costó, fijar las convenciones de las Letras. César: Claude Code con Claude Opus 5.5; lo que más costó, que la web se llamara a sí misma por MCP y A2A dentro de Vercel. Ismael: Astra; lo que más costó, que Kimi devolviera la predicción a tiempo (razona minutos: streaming y precálculo). |
| 7 | ¿Qué errores encontrasteis y cómo los resolvisteis? | Todos | `docs/decisiones.md` → «Errores». Miguel: `verify` leía «100.000 €» como 100; la serie del IPC se había quedado vieja; las Letras al 3,07 % simple junto a depósitos en TAE. César: el servidor se bloqueaba al llamarse a sí mismo (30 s → 0,03 s); Groq cortaba a mitad y Gemini rechazaba la conversación ajena (ahora cada pregunta, entera con un modelo); «3.071 %» salía sin verificar. Ismael: Groq rechazaba el documento entero del BCE (ahora lo esencial y el detalle por secciones). |
| 8 | ¿En qué se queda corto y qué haríais después? | Ismael | La verificación comprueba que la cifra existe en las fuentes, no que sea la correcta para esa frase: lo vimos en vivo (calculó con el 2,39 % medio en vez del 3 % del usuario, y pasó). La calidad no está medida con el banco (no sacamos las claves de Vercel). Las probabilidades de Kimi no están calibradas. Después: pasar el banco antes y después, y medir los aciertos de Kimi en reuniones pasadas. |
| 9 | ¿En qué paso hace falta una persona? | Miguel | En la decisión final: el producto compara, no recomienda. No conoce la fiscalidad completa del usuario ni si necesitará el dinero antes. En nuestro lado: revisar a mano el banco de preguntas y copiar a mano la subasta del Tesoro, que no se deja descargar con Python. |
| 10 | ¿Qué parte es tuya? | Cada uno | Miguel: problema, datos y rigor (`scripts/precompute.py`, herramientas del ahorro, banco de preguntas). César: agentes y protocolos (`core/agent.py`, `mcp_*`, `a2a_*`, `reviewer.py`, `verify.py`, la web nueva). Ismael: el BCE y Kimi (`core/ecb`), la medición de velocidad y la conversación en la web. |

## Las preguntas de cada sesión

| Sesión | Pregunta | Quién | Respuesta |
|---|---|---|---|
| 1 | ¿Qué hace el modelo y qué el código? ¿Por qué no al revés? | César | El modelo elige herramienta y redacta. El código obtiene datos, calcula (`net_return`, `scripts/precompute.py`) y verifica. Al revés: el LLM calcula mal, no sabe qué día es y suena seguro sin saber. |
| 2 | ¿Dónde está el bucle y quién comprueba al final? | César | `agent.run`: hasta 8 pasos. Comprueba Python (`verify.unsupported_numbers`); si falla, se lo devuelve al modelo una vez; si insiste, la web lo marca «sin verificar». Después, el revisor por A2A; con objeciones, una corrección. |
| 3 | ¿Qué hay escrito para el agente y qué habría decidido mal sin eso? | Todos | `AGENTS.md`, `docs/decisiones.md`, el hook de tests. Ejemplo de Miguel: sin las convenciones, habría aplicado a las Letras la retención del 19 % como a un depósito (no llevan retención, art. 75.3 del Reglamento del IRPF, pero tributan igual). |
| 4 | Si rompo esta línea, ¿qué deja de funcionar y cómo os enteráis? | César | Quitar la verificación en `core/agent.py` pone en rojo `test_agent_flags_invented_number_if_it_insists`. Volver a pasar una conversación a medias a otro proveedor pone en rojo `test_question_restarts_from_scratch_with_the_next_provider`. CI en cada push y hook en local. 210 tests sin red ni tokens. |
| 5 | ¿Cómo sé que la cifra está en el documento que cita? | César | Cada número de la respuesta se busca en las salidas de las herramientas (normalizado, con redondeos y las dos lecturas de «3.071»). En la web, «Traza completa» enseña de dónde sale cada uno. |
| 6 | ¿Qué pasos son fijos y cuáles decide el modelo? ¿Cuánto cuesta una ejecución? | César / Ismael | Fijos: el precálculo, la verificación, la revisión, los límites. Decide el modelo: qué herramientas y en qué orden. Coste: una pregunta típica, 6.000-11.000 tokens y 4-13 s (el 88-99 % es el modelo); la web lo enseña en cada respuesta. |
| 7 | ¿Dónde están las claves y qué pasa si el enlace lo encuentra un bot? | Ismael | En las variables de Vercel y, la de Kimi, en los secretos de GitHub; nunca en el repo. `/api/ask`: 6 preguntas por minuto por IP, 300 al día y 500 caracteres. `/a2a` exige token. Proveedores gratuitos, sin tarjeta. |
| 8 | ¿Qué le habéis puesto alrededor al modelo que no tenga otro equipo, y qué le habéis quitado? | César | Puesto: la verificación de cada cifra, un segundo agente con otro modelo que revisa por A2A, la detección de llamadas «escritas» en vez de hechas, una pregunta entera con un solo proveedor. Quitado: el cálculo (todo en Python) y la memoria compartida entre analista y revisor. |
| 9 | Enseñadme la tabla. ¿Por qué esas comprobaciones? | Ismael | `docs/medicion.md`: definimos «rápido» (protocolo < 10 % y respuesta < 15 s), cambiamos una pieza (reutilizar la conexión MCP) y medimos dos veces cada versión: 2,13 → 1,22 s (−43 %, ruido de unos 30 ms). La calidad, con pruebas a mano en producción, y decimos que no es una medida. |
| Tema | ¿Qué protocolo y por qué? ¿Qué cambia si tiene que ser rápido? | César | `docs/protocolos.md`. MCP para herramientas (el agente sigue al mando), A2A para delegar en otro agente que decide cómo. Si tiene que ser rápido: menos vueltas, conexiones reutilizadas (medido) y lo lento, precalculado (Kimi). |
