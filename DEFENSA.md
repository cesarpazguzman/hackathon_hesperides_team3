# Defensa: guion y respuestas

7-8 minutos de exposición (≈2 por persona) + 5 de preguntas. El tribunal ya ha probado el enlace antes y pregunta a
partir de eso. Lo marcado `[ ]` se rellena cuando tengamos el producto. Ensayad con reloj.

**Mensaje único que debe quedar:** [propuesta de A] con la inflación al 4,1 %, dejar los ahorros 12 meses en Letras, en un depósito o en la cuenta hoy pierde poder de compra; te decimos cuánto en cada una, con datos oficiales y cada cifra comprobada.

## Guion

| Tiempo | Quién | Diapositiva | Qué se dice |
|---|---|---|---|
| 0:00-0:20 | A | 1 | Nombre, el problema en una frase y para quién. «¿Dónde dejo mis ahorros a 12 meses? Para un ahorrador en España con, por ejemplo, 10.000 €, que duda entre Letras del Tesoro, un depósito o la cuenta.» |
| 0:20-2:00 | A | 2-3 | Qué decidimos construir y qué dejamos fuera · demo con una pregunta real · el diagrama: azul precalculado, amarillo al usarlo. **Construimos:** las tres opciones en bruto, neto (después de impuestos) y real (después de la inflación). **Fuera:** fondos, bolsa, cripto y consejos personalizados. **Demo:** el ejemplo de la web «Tengo 15.000 € para un año…» y abrir la traza. **Diagrama:** azul, los datos oficiales que Python prepara antes, sin modelo; amarillo, el analista que usa las herramientas por MCP, `verify` y el revisor por A2A. |
| 2:00-4:00 | B | 4 | El bucle (mira, decide, actúa, comprueba) · qué hace el modelo y qué el código · la verificación de cifras · el protocolo (MCP) en vivo |
| 4:00-6:00 | C | 5-6 | La tabla de antes y después · por qué este stack y qué alternativa descartamos · claves y bots |
| 6:00-7:00 | Todos | 7 | Dónde se queda corto, qué haríamos después, en qué paso hace falta una persona |

Frases puente: A → B «[…] y esto lo responde un agente; B os enseña cómo está hecho». B → C «[…] ¿y cómo sabemos que
funciona? C os enseña la medida».

## Las preguntas de la guía, con quién contesta

| # | Pregunta | Quién | Respuesta (corta, con archivo o cifra) |
|---|---|---|---|
| 1 | ¿Qué problema resuelve y para quién? | A | Un ahorrador particular en España con, por ejemplo, 10.000 € a 12 meses: ¿Letras, depósito o cuenta? Le damos bruto, neto y real de las tres con datos oficiales (Tesoro, subasta del 01/12/2026; Banco de España, octubre de 2026; INE, noviembre de 2026). Hallazgo: con el IPC al 4,1 %, las tres pierden poder de compra en un año (reales: Letras −1,5 %, depósito −2,1 %, cuenta −3,8 %). |
| 2 | ¿Qué stack y por qué? ¿Había otro más barato o más rápido? | C | FastAPI + HTML en Vercel (lo vimos en la sesión 7, gratis, un `git push` publica). Más barato: un panel estático sin LLM, pero «un panel con todo calculado no es un producto con IA». [ ] |
| 3 | Flujo de datos de una función | A | `docs/flujo.md`. Un depósito de 10.000 €: el analista pide por MCP `get_metric("deposit_12m")` (2,39 %, Banco de España, octubre de 2026) y `net_return(10000, 2.39)`: bruto 239,00 €, retención del 19 % 45,41 €, neto 193,59 €. `verify` busca cada cifra en esas salidas, el revisor la revisa por A2A y la web enseña la respuesta con su traza. |
| 4 | ¿Qué está precalculado y qué se calcula al usarlo? | A | Precalculado: `scripts/precompute.py` → `data/panel.json`. Al usarlo: el bucle de `core/agent.py` con sus herramientas. Precalculado, sin modelo ni tokens: los datos oficiales, que cambian una vez al mes (los días y la TAE de las Letras, 371 días y 3,11 %, también salen de ahí). Al usarlo: las cuentas con el importe y el plazo de cada usuario (`net_return`, `real_return`), que no se pueden preparar antes. |
| 5 | ¿Qué de clase hay dentro del producto? | B | Bucle de agente con presupuesto (s2, s8), herramientas para lo que el LLM no sabe (s1), verificación de cifras en Python (s5-s6), proveedor de reserva (s2), evaluación antes/después (s7, s9), MCP propio (tema del hackathon). [ ] |
| 6 | ¿Con qué agente y modelo lo construisteis? ¿Qué os costó más? | Todos | A: Claude Code con Claude Opus 5.5; lo que más costó, fijar las convenciones de las Letras (al descuento, base 360, 371 días). [B] · [C] |
| 7 | ¿Qué errores encontrasteis y cómo los resolvisteis? | Todos | Apuntados en `docs/decisiones.md` → «Errores». A: `verify` leía «100.000 €» como 100 (se arregló el separador de miles); la serie del IPC del INE se había quedado vieja con el cambio de base (se pasó a IPC290750); la página ponía las Letras al 3,07 % simple junto al depósito en TAE (ahora enseña la TAE, 3,11 %). [B] · [C] |
| 8 | ¿En qué se queda corto y qué haríais después? | C | La verificación comprueba que la cifra existe en las fuentes, no que sea la correcta para esa frase (eso lo mide `scripts/evaluate.py`). El límite contra bots vive en memoria por instancia. [ ] |
| 9 | ¿En qué paso hace falta una persona? | A | En la decisión final: el producto compara, no recomienda. No conoce la situación fiscal completa del usuario ni si necesitará el dinero antes (una Letra se puede vender antes, pero a precio de mercado; un depósito puede penalizar). En nuestro lado: revisar a mano el banco de preguntas y copiar a mano la subasta del Tesoro, porque su web no se deja descargar con Python. |
| 10 | ¿Qué parte es tuya? | Cada uno | Ver `PLAN.md` → Reparto |

## Las preguntas de cada sesión

| Sesión | Pregunta | Quién | Respuesta |
|---|---|---|---|
| 1 | ¿Qué hace el modelo y qué el código? ¿Por qué no al revés? | B | El modelo elige herramienta y redacta. El código obtiene datos, calcula (`calculate`, `scripts/precompute.py`) y verifica. Al revés: el LLM calcula mal, no sabe qué día es y suena seguro sin saber. |
| 2 | ¿Dónde está el bucle y quién comprueba al final? | B | `agent.run`: hasta 8 pasos. Comprueba Python (`verify.unsupported_numbers`) y, si falla, se lo devuelve al modelo una vez; si insiste, la web lo marca «sin verificar». |
| 3 | ¿Qué hay escrito para el agente y qué habría decidido mal sin eso? | Todos | `AGENTS.md`, `docs/decisiones.md`, el hook de tests. Ejemplo de A: sin las convenciones, habría aplicado a las Letras la retención del 19 % como a un depósito. Las Letras no llevan retención (art. 75.3 del Reglamento del IRPF): tributan igual, pero en la declaración. |
| 4 | Si rompo esta línea, ¿qué deja de funcionar y cómo os enteráis? | B | Quitar la verificación en `core/agent.py` pone en rojo `test_agent_flags_invented_number_if_it_insists` (lo probamos). CI en GitHub y hook en local. |
| 5 | ¿Cómo sé que la cifra está en el documento que cita? | B | Cada número de la respuesta se busca en las salidas de las herramientas (normalizado, con redondeos). La traza en la web enseña de dónde sale cada uno. |
| 6 | ¿Qué pasos son fijos y cuáles decide el modelo? ¿Cuánto cuesta una ejecución? | B/C | Fijos: precálculo, verificación, límites. Decide el modelo: qué herramientas y en qué orden. Coste: tokens y segundos en la traza y en `scripts/evaluate.py` → [N tokens, N s de media]. |
| 7 | ¿Dónde están las claves y qué pasa si el enlace lo encuentra un bot? | C | Variables de entorno de Vercel, nunca en el repo (`.gitignore` tiene `.env`). `core/rate_limit.py`: 6 por minuto por IP y 300 al día; tope de 500 caracteres; proveedor gratuito sin tarjeta. |
| 8 | ¿Qué le habéis puesto alrededor al modelo que no tenga otro equipo, y qué le habéis quitado? | B | [ ] |
| 9 | Enseñadme la tabla. ¿Por qué esas comprobaciones? | C | `docs/medicion.md`. [ ] |
| Tema | ¿Qué protocolo y por qué? ¿Qué cambia si tiene que ser rápido? | B | `docs/protocolos.md` |
