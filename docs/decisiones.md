# Decisiones

Lo que el enunciado no decide y nosotros sí. El agente lo lee: lo que no esté aquí, lo decide él.
Una línea por decisión, con el porqué. Fecha y quién.

## Qué construimos

Decidido el 2026-12-08 a las 14:15 sobre la propuesta de `PLAN.md`. Lo escribe A (mfdezvicente).

- **Problema y usuario:** resuelve **«¿dónde dejo mis ahorros a 12 meses?»** para un **ahorrador particular residente
  en España** que tiene, por ejemplo, 10.000 € y duda entre **Letras del Tesoro a 12 meses, un depósito a plazo a 1
  año o dejarlo en la cuenta**. La decisión que toma: en cuál de las tres lo pone.
- **Qué entra:** las tres opciones, para el importe y el plazo del usuario, con lo que gana **bruto**, **neto**
  (después de impuestos) y **real** (después de la inflación). Si el usuario escribe el tipo que le ofrece su banco,
  se calcula con ese tipo.
- **Qué NO entra (a propósito):** fondos, bolsa, cripto y bonos a más de 12 meses; recomendaciones personalizadas
  («compra X»); la situación fiscal completa del usuario (ver la simplificación fiscal abajo); el punto 3 del
  enunciado (varios agentes escribiendo a la vez). Menos es más.
- **Precalculado:** los datos oficiales (tipo de la última subasta de Letras a 12 meses, tipo medio de los depósitos
  nuevos a 1 año, IPC interanual), cada uno con URL y fecha, en `data/panel.json` con `scripts/precompute.py`.
  **Al usarlo:** las cuentas para el importe y el plazo del usuario (`net_return`, `real_return`), la redacción del
  analista y la revisión del revisor.
- **La persona hace falta en:** la decisión final, que es del ahorrador: el producto compara, no recomienda. Y en
  nuestro lado, en revisar a mano el banco de preguntas de evaluación antes de congelarlo.

## Convenciones del problema

(Lo que en el chat dio Sharpes de 0,59, 0,70 y 0,72 según quién: fechas, precios, unidades, periodos, redondeo.)
Cada cuenta la hace Python. El modelo no calcula ninguna de estas cifras.

**Letras del Tesoro**
- Se emiten **al descuento**, con nominal de 1.000 € por letra: se paga menos y al vencimiento se cobran 1.000 €.
- Precio por letra: `P = 1000 / (1 + i · d / 360)`, con `i` el **tipo medio** de la subasta (no el marginal) y `d`
  los días reales entre el desembolso y el vencimiento (interés simple, base 360, plazo de hasta un año).
- **Para compararla con la TAE de un depósito:** `TAE = (1000 / P) ^ (365 / d) − 1 = (1 + i · d / 360) ^ (365 / d) − 1`.
- **Comprobado con la subasta del 1-12-2026:** tipo medio 3,071 % y precio medio publicado 96,931 % del nominal. Con
  `d = 371`, la fórmula da 96,932 % y una TAE del 3,113 %, la misma que publican. **`d = 371` confirmado con las
  fechas del Tesoro:** liquidación el 04/12/2026 y vencimiento el 10/12/2027.
- Con datos oficiales se usa el **precio medio publicado** (el Tesoro lo redondea a 3 decimales), no el recalculado.
  La fórmula solo se usa cuando el usuario da su propio tipo.
- **En `net_return`, `amount` es lo que se paga** (el contrato) y las Letras van con `day_count=360`. Como
  `1000 = P · (1 + i · d / 360)`, el interés simple sobre lo pagado da **exactamente el descuento**: 10 letras a
  96,932 % son 9.693,20 € pagados y 306,77 € de bruto (306,80 € con el precio sin redondear).
- Las letras se compran en **múltiplos de 1.000 € de nominal**. Con 10.000 € se compran 10 letras (9.693,20 €) y el
  resto se queda en la cuenta. Simplificación aceptada: si el agente pasa `amount=10000`, el resultado equivale a un
  nominal que no existe (10.316 €); la diferencia es de unos 10 € en el bruto.
- Rendimiento = nominal − precio pagado (menos comisiones, si el canal las cobra).

**Depósito a plazo**
- El dato del Banco de España es un **tipo efectivo** (como una TAE) de los depósitos **nuevos de hogares hasta 1
  año**: es una media, no la mejor oferta. A 12 meses con un solo pago al vencimiento, TIN y TAE coinciden, así que se
  calcula `bruto = importe · tipo · días / 365` (interés simple, base 365). Si el usuario da el tipo de su banco, manda
  ese.
- El dato del Banco de España llega con uno o dos meses de retraso: se enseña la **fecha del dato** y la de
  publicación.
- **Serie elegida: «hasta 1 año»**, no «de 1 a 2 años» como decía el contrato: un depósito a 12 meses está en la
  primera. No es un detalle: en octubre de 2026 la primera da 2,39 % y la segunda 1,94 %. Propuesto por A en el PR #8.

**Fuentes (las descarga `scripts/precompute.py`; copias en `data/raw/`)**

| Cifra | Fuente | Cómo se obtiene | Último dato |
|---|---|---|---|
| Letras 12 meses | [Tesoro Público, resultado de la última subasta](https://www.tesoro.es/deuda-publica/subastas/resultado-ultimas-subastas/letras-del-tesoro) | A mano en `data/raw/tesoro_letras_12m.csv`: la web se pinta con JavaScript | Subasta 01/12/2026: 3,071 % |
| Depósito hasta 1 año | [Banco de España, tabla 19.7](https://www.bde.es/webbe/es/estadisticas/compartido/datos/csv/be1907.csv), serie `DN_1TI2T0025` (TEDR, hogares, nuevas operaciones) | CSV automático | Octubre 2026: 2,39 % |
| Cuenta (a la vista) | La misma tabla, serie `DN_1TI1T0010` | CSV automático | Octubre 2026: 0,17 % |
| IPC anual | [INE, API, serie IPC290750](https://servicios.ine.es/wstempus/js/ES/DATOS_SERIE/IPC290750?nult=1&tip=A) | JSON automático | Noviembre 2026 (indicador adelantado): 4,1 % |

- Si una descarga falla, se usa la última copia de `data/raw/` y el panel lo dice (`"retrieved": "copia guardada"`).
- El IPC de noviembre es el **indicador adelantado**; el definitivo sale a mediados de diciembre. Se dice en el nombre.
- **Lo que cambia la decisión:** con la inflación al 4,1 %, las tres opciones dan **rentabilidad real negativa**. El
  producto no puede decir «ganas dinero»: dice cuál pierde menos poder de compra.
- Cubierto por el Fondo de Garantía de Depósitos hasta 100.000 € por titular y entidad.

**Unidades en las herramientas (para que la verificación de cifras no falle)**
- Tipos siempre en **porcentaje** (`3.071` es 3,071 %), nunca en fracción. Un tipo entre 0 y 0,1 se rechaza: casi
  seguro es una fracción mal pasada.
- `net_return` devuelve también las cifras que el modelo suele repetir (`tax_pct`, `days`, `day_count`):
  `core/verify.py` solo da por buena una cifra si sale de una herramienta. **Riesgo abierto:** si el modelo menciona
  los 100.000 € del Fondo de Garantía, ninguna herramienta los da y la respuesta saldrá «sin verificar».

**Cuenta**
- Tipo de la cuenta, con la misma fórmula que el depósito. Liquidez inmediata: es la referencia.

**Impuestos (lo que más se equivoca)**
- La **retención no es el impuesto**: es un pago a cuenta del IRPF.
- **Depósito y cuenta:** el banco retiene un 19 % al pagar los intereses.
- **Letras del Tesoro:** para personas físicas **no llevan retención** (art. 75.3 del Reglamento del IRPF). Tributan
  igual en la base del ahorro, en la declaración del año en que vencen.
- Neto que enseñamos = bruto − IRPF del ahorro con **`tax_pct = 19` por defecto** en las tres opciones (decisión de A
  para el contrato). Es el primer tramo de la escala: 19 % hasta 6.000 €; 21 % de 6.000 a 50.000 €; 23 % de 50.000 a
  200.000 €; 27 % de 200.000 a 300.000 €; 30 % desde 300.000 € (último tramo a confirmar en la Agencia Tributaria).
  Para pasar de 6.000 € de rendimiento a 12 meses harían falta unos 200.000 € al 3 %: fuera de nuestro usuario.
- **Simplificación (se dice en la respuesta):** el rendimiento de esta inversión se trata como el único del ahorro en
  ese año. Para 10.000 € a un 3 % son unos 300 €, así que el tipo es un 19 % en las tres opciones; la diferencia está
  en **cuándo** se paga: retenido al cobrar en el depósito y en la declaración en las Letras.

**Inflación y rentabilidad real**
- Real = `(1 + neto %) / (1 + inflación) − 1` (Fisher exacta, no la resta).
- Inflación: el **último IPC interanual publicado por el INE**, con su fecha. Supuesto que se dice: la inflación de
  los próximos 12 meses es parecida a la última conocida.

**Fechas, unidades y redondeo**
- Cada cifra lleva unidad, fecha del dato y fuente (URL).
- Euros con 2 decimales. Porcentajes con 2 decimales; los tipos de subasta con 3, como los publica el Tesoro.
- Plazo «12 meses» = los días reales de la Letra (unos 364 o 371 según la emisión); para el depósito, 365.

## Contrato entre las partes (B, 2026-12-08)

**Estado:** aprobado por A, B y C el 2026-12-08. Quien cambie algo de
aquí abre un PR que lo diga, y los otros dos lo aprueban.

Los nombres y las claves JSON van en inglés, como todo el código.

### 1. Herramientas (de acuerdo con A)

Los datos de mercado ya tienen herramienta: `get_metric(key)` lee `data/panel.json`. A no crea otra; solo rellena el
panel con estas claves:

| `key` | Qué es | `unit` |
|---|---|---|
| `treasury_bill_12m` | Tipo medio de la última subasta de Letras del Tesoro a 12 meses | `%` |
| `deposit_12m` | Tipo medio de los depósitos nuevos de hogares, ~~de 1 a 2 años~~ **hasta 1 año** (cambio de A, #8) | `% TAE` |
| `current_account` | **Nueva (A, #8):** tipo medio de los depósitos a la vista de hogares, para la opción «dejarlo en la cuenta» | `% TAE` |
| `cpi_yoy` | IPC, variación anual | `%` |

Cada métrica lleva `{"key", "name", "value", "unit", "date", "source", "url"}`. Es lo que hay ahora más `url`.
Además, todas llevan `retrieved` (cuándo se descargó) y `treasury_bill_12m` lleva `price_pct`, `settlement_date`,
`maturity_date`, `days` y `tae_pct`, para que el agente no tenga que calcular los días ni la TAE (añadidos por A, #8).

Las herramientas nuevas, en `core/tools.py` con `@tool`, son dos:

```
net_return(amount: number, annual_rate_pct: number, days: integer = 365, tax_pct: number = 19,
           day_count: integer = 365)
  → {"amount", "annual_rate_pct", "days", "day_count", "tax_pct", "gross", "tax", "net", "net_pct", "unit": "EUR"}

real_return(net_pct: number, inflation_pct: number)
  → {"net_pct", "inflation_pct", "real_pct", "formula": "(1 + net) / (1 + inflation) - 1"}
```

- **Cambio propuesto por A en el PR #8 (pendiente del visto bueno de B y C):** `day_count` opcional (360 en Letras,
  365 por defecto) y `day_count` y `tax_pct` en la salida. No rompe nada: quien no lo pase tiene lo de antes.
- Todas devuelven cifras con 2 decimales, para euros y porcentajes.
- Si algo falla, devuelven `{"error": "..."}`, que el modelo lee y corrige. No lanzan excepciones.
- **Lo decide A y lo apunta en «Convenciones del problema»:**
  - La base de días: real/365, o real/360 para las Letras.
  - Si la retención es siempre del 19 % o depende del tramo.
  - Cómo se pasa del tipo de las Letras a un número comparable con la TAE.
  - El contrato solo fija la forma de las herramientas, no las fórmulas.

**Herramienta del BCE (C, 2026-12-09):** `ecb_outlook(section="")` lee `data/ecb/analyst.json`, que precalcula `python -m scripts.precompute_ecb` una vez al día: los datos del BCE tal cual (con fecha, fuente y
estado), el resumen del comunicado y de las actas y la predicción de Kimi para la próxima reunión con sus razones.
Los dos textos los escribe Kimi (de 5 a 10 líneas cada uno); las cifras, Python. Ninguna cifra pasa por el modelo.
Sin `section` devuelve lo esencial (unos 7.000 caracteres): tipos y reuniones, la predicción con sus razones, el
resumen de los documentos y los mercados por dirección. Con `section` (`ois_curve`, `inflation`, `taylor`…), el
detalle de esa parte.
El prompt del analista pasa de «ni predicciones» a «ni predicciones propias»: puede citar la de Kimi diciendo que es
de otro modelo y de qué fecha. Detalle en `docs/bce.md`.

### 2. Analista ↔ revisor por A2A (lo define B)

- **Ruta:** `POST /a2a`, JSON-RPC 2.0.
- **Método:** `message/send`.
- **Agent card:** en `GET /.well-known/agent-card.json`.
- **Rondas:** una revisión como máximo. Si hay objeciones, el analista corrige una vez y se entrega lo que haya,
  marcando lo que siga con objeciones.

**Lo que envía el analista:**

```json
{"jsonrpc": "2.0", "id": "1", "method": "message/send", "params": {"message": {
  "role": "user", "messageId": "…", "kind": "message",
  "parts": [
    {"kind": "text", "text": "Revisa esta respuesta antes de que la vea el usuario."},
    {"kind": "data", "data": {
      "question": "¿Dónde dejo 10.000 € a 12 meses?",
      "answer": "Con Letras te quedarían 10.205,30 € netos…",
      "evidence": [{"tool": "net_return", "arguments": {"…": "…"}, "output": {"…": "…"}}]
    }}
  ]}}}
```

**Lo que contesta el revisor:** una tarea A2A ya terminada.

```json
{"jsonrpc": "2.0", "id": "1", "result": {
  "kind": "task", "id": "…", "contextId": "…", "status": {"state": "completed"},
  "artifacts": [{"artifactId": "…", "parts": [{"kind": "data", "data": {
    "verdict": "approved",
    "objections": [{"claim": "10.205,30 € netos", "reason": "Usa el tipo bruto, no el neto"}]
  }}]}]}}
```

- `verdict` vale `"approved"` u `"objections"`.
- Cuando vale `"approved"`, `objections` va vacío.
- El revisor **solo ve lo que le llega en el mensaje**, nunca el contexto del analista.
- Puede volver a llamar a las mismas herramientas por MCP para recalcular lo que haya.

### 3. Lo que devuelve `POST /api/ask` (de acuerdo con C)

Devuelve lo mismo que ahora más tres cosas:

**`review`** (`null` si `REVIEWER=off`):

```json
"review": {"verdict": "approved", "objections": [], "model": "gemini-3.5-flash-lite", "seconds": 2.1}
```

**`dialogue`**, todos los mensajes entre piezas en orden, para que la web enseñe qué se dicen:

```json
"dialogue": [
  {"from": "analyst",  "to": "tools",    "protocol": "MCP", "method": "tools/call",
   "summary": "net_return(10000, 2.45)", "seconds": 0.08},
  {"from": "analyst",  "to": "reviewer", "protocol": "A2A", "method": "message/send",
   "summary": "Propuesta con 3 cifras",  "seconds": 2.3},
  {"from": "reviewer", "to": "analyst",  "protocol": "A2A", "method": "result",
   "summary": "approved",                "seconds": 0}
]
```

**`timing`**, para el extra de velocidad:

```json
"timing": {"model_seconds": 4.1, "transport_seconds": 0.3, "total_seconds": 4.5}
```

- `model_seconds`: lo que tardan los LLM.
- `transport_seconds`: lo que tardan los mensajes MCP y A2A, **sin** contar el modelo que haya detrás.
- `total_seconds` = `model_seconds` + `transport_seconds` + lo que tarda nuestro propio código.

Además, los pasos `"tool"` de `steps` añaden `"protocol": "MCP"` y `"seconds"`.

### 4. Variables de entorno nuevas

| Variable | Por defecto | Para qué |
|---|---|---|
| `SELF_URL` | sin definir: las herramientas se llaman por dentro y la traza lo dice | La URL base del despliegue, para llamar a `/mcp` y `/a2a` por HTTP de verdad |
| `REVIEWER` | `off` | `on` para activar el revisor (en Vercel, `on` desde el 09/12/2026) |
| `REVIEWER_PROVIDER` | `gemini` | El revisor usa otro modelo que el analista: así no comparten los mismos sesgos |

## Stack y alternativas

| Pieza | Elegimos | Alternativa más barata o rápida | Por qué no |
|---|---|---|---|
| Despliegue | Vercel (FastAPI + HTML estático) | Streamlit Cloud / GitHub Pages | Lo dominamos de la sesión 7; un push publica; API y página en el mismo sitio. Pages no ejecuta Python |
| Agentes | Bucle propio con function calling (`core/agent.py`) y un revisor propio (`core/reviewer.py`) | LangGraph / CrewAI / sin agente | Pocas piezas y explicables línea a línea; el presupuesto, la verificación de cifras y la revisión son nuestros. Un framework esconde justo lo que el tribunal pregunta |
| LLM al preguntar | gpt-oss-120b en Groq (analista), Gemini 3.5 Flash-Lite (revisor y reserva) | Un solo modelo para todo / modelo local | Gratis y rápido: el modelo es el 88-99 % del tiempo de una respuesta (3,7-5 s). Dos modelos distintos para que el revisor no comparta los sesgos del analista. Coste: el límite gratuito de Groq (~8.000 tokens/min) cortaba las preguntas largas (ver «Errores») |
| Protocolos | MCP y A2A a mano (JSON-RPC 2.0, sin estado) | SDK oficiales (`mcp`, `a2a-sdk`) | Sin dependencias, sin sesión (encaja con las funciones de Vercel) y cada mensaje se puede explicar. Coste: sin streaming, sin notificaciones y sin guardar tareas A2A |
| Datos y predicción | Precalculados una vez al día por una GitHub Action (`data/panel.json`, `data/ecb/analyst.json`) | Descargar y predecir en cada visita | Sin tokens ni esperas al preguntar: las fuentes cambian una vez al día o al mes, y Kimi razona ~4 min. Lo lento y caro, una vez al día; lo rápido, al preguntar |

## Cómo lo construimos

| Persona | Agente | Modelo |
|---|---|---|
| Miguel (A, mfdezvicente) | Claude Code (app de escritorio) | Claude Opus 5.5 |
| César (B, cesarpazguzman) | Claude Code (terminal) | Claude Opus 5.5 |
| Ismael (C, IsmaelM-QnE) | Astra | Astra |

### El día de la entrega (09/12/2026): qué se tocó y qué no (A)

- **La interfaz no se vuelve a rediseñar.** César le ofreció a A mejorarla, pero Ismael ya había cambiado el frontal a
  las 14:39. A las 16:30 quedaba hora y media para nuestra entrega de las 18:00, y `AGENTS.md` dice que con menos de dos
  horas solo se hacen cambios pequeños y seguros. A revisó la web con ojos de A: las cifras de 10.000 € cuadran con las
  herramientas y cada una lleva fecha y fuente. No hay nada que justifique el riesgo.
- **La presentación se adapta, sin rediseñarla.** Solo se cambia lo que se había quedado viejo con el frontal nuevo:
  - el nombre del panel de mensajes, que ahora es «Inspector técnico» → «Mensajes entre agentes»;
  - las probabilidades de Kimi que se ven si falla la API, que sumaban 101;
  - las cifras del repositorio (commits, PR y tests).
- **Después, la presentación toma el aspecto de la web (16:40, a petición de A).** Con los mismos colores, letras y
  piezas que `web/styles.css`: claro u oscuro según el sistema, titulares en serif con itálica de acento, la marca «A»
  y la opción que más deja en la tarjeta verde con «Mayor neto». Riesgo bajo: es un archivo aparte de la web y solo
  cambian el estilo y unas clases. Se comprobó antes de subirlo:
  - no se pierde ningún texto ni cifra (comparando palabra a palabra con la versión anterior);
  - las tres diapositivas se ven bien en claro y en oscuro a 1280 × 720, y las notas (tecla N) siguen saliendo;
  - las cifras siguen llegando en vivo de la API, y sin consola de errores.
- **No se toca:**
  - La pregunta del título sigue sin comparar las tres opciones (ver `docs/medicion.md`). Es del prompt y del revisor
    (B y C): en la demo se usa la pregunta probada.
  - La web escribe «−3,8 %» junto a «−1,52 %» porque el formato quita el cero final. Es un detalle cosmético del
    frontal.

## Errores y cómo los resolvimos

(Apuntadlo en el momento. Es la pregunta 7 del tribunal.)

- [fecha hora] [quién] [qué pasó] → [qué hicimos]
- 2026-12-08 · Primer despliegue en Vercel · La clave de Groq de las sesiones 5-7 había caducado (`401 expired_api_key`)
  → clave nueva en las variables de entorno de Vercel y *Redeploy* (las variables solo entran en un despliegue nuevo).
- 2026-12-08 · Gemini, el proveedor de reserva, respondió `503` dos veces → probado aparte con `curl` (con y sin
  herramientas) y con el agente solo con Gemini: funciona. Fue sobrecarga pasajera. No sabíamos la causa porque
  `core/llm.py` tiraba el detalle del error: ahora va a los logs de Vercel y la web enseña un mensaje genérico.
- 2026-12-08 · `gpt-oss-120b` escribió la llamada a la herramienta de la fecha (entonces `hoy`, ahora `today`) como JSON dentro de la respuesta en vez de hacerla, y el bucle
  la dio por buena (la verificación de cifras no lo ve: no faltaba una cifra, faltaba media respuesta) → el arnés
  detecta llamadas escritas como texto y se las devuelve una vez; si insiste, sale «sin verificar». Gemini, con la
  misma clase de pregunta, sí llamó a las herramientas. Pendiente: medirlo con `scripts/evaluate.py` en los dos modelos.
- 2026-12-08 · A (mfdezvicente) · Al escribir los tests de `net_return`, `core/verify.py` leía «100.000 €» como 100:
  tomaba el punto de miles por un decimal. Una respuesta correcta con euros por encima de 999 salía «sin verificar» y
  `scripts/evaluate.py` la contaba como fallo (habría estropeado la tabla de antes y después) → el texto que escribe
  el modelo se lee en español (punto + tres cifras = miles); el JSON de las herramientas, igual que antes. Con test.
- 2026-12-08 · B · Con `SELF_URL` en Vercel, el primer `tools/list` tardó 30 s y cayó a «por dentro». `/api/ask` es
  `async` y ejecutaba el agente (bloqueante) en el bucle de eventos: la instancia no podía contestar a su propio
  `/mcp` y cada mensaje esperaba hasta agotar el tiempo. Reproducido en local con un modelo de mentira (10 s, los dos
  mensajes fallidos) → el agente y el revisor corren en un hilo aparte (`run_in_threadpool`) y el tiempo de espera de
  MCP baja a 10 s. Después: 0,03 s, los dos mensajes por MCP.
- 2026-12-08 · A (mfdezvicente) · Al conectar el INE, la serie IPC251852 (índice general) se había quedado en
  diciembre de 2025: con el cambio de base del IPC, el INE sigue publicando en series nuevas. Si no se mira la fecha
  del dato, el panel habría enseñado una inflación de hace un año como si fuera la actual → se usa IPC290750
  (variación anual del IPC general, noviembre de 2026: 4,1 %), y cada cifra del panel lleva su fecha.
- 2026-12-08 · A (mfdezvicente) · Repasando la web publicada: la tarjeta de las Letras ponía 3,07 % (interés simple,
  base 360) al lado del depósito al 2,39 % TAE, y el usuario los comparaba directamente aunque son medidas distintas
  → `scripts/precompute.py` añade a la tarjeta la TAE de las Letras (3,11 %), que es la cifra comparable. El valor
  3,071 no cambia (contrato y pregunta q01 iguales). Con test.
- 2026-12-09 · C · Recién fusionado `ecb_outlook`, la primera pregunta sobre el BCE en producción acabó en «Ahora mismo
  ningún modelo contesta». La herramienta devolvía el documento entero del BCE (unos 30.000 caracteres, ~10.000
  tokens) y el bucle lo reenvía al modelo en cada vuelta: demasiado para Groq, y el respaldo con Gemini tampoco
  contestó. Ya lo habíamos visto venir y aun así se subió entero → `ecb_outlook()` da lo esencial (~7.000 caracteres)
  y `ecb_outlook(section=...)` el detalle de cada parte; un test falla si lo esencial pasa de 9.000 caracteres.
- 2026-12-09 · B · En Vercel, las preguntas largas (las tres opciones de ahorro, la próxima reunión del BCE) daban
  «ningún modelo contesta» en unos 4 s, y las cortas funcionaban. Groq (plan gratuito, unos 8.000 tokens por minuto en
  gpt-oss-120b) cortaba a mitad de la pregunta, porque cada vuelta reenvía toda la conversación; el arnés le pasaba la
  conversación a medias a Gemini, y Gemini 3 la rechazaba (las tool_calls de gpt-oss no llevan su thought_signature)
  → cada pregunta se hace entera con un solo proveedor; si falla a mitad, empieza de cero con el siguiente; un 429
  que pide una espera corta (hasta 12 s) se espera y se reintenta una vez. Con test.
