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
- TAE: `(1000 / P) ^ (365 / d) − 1`.
- **Comprobado con la subasta del 1-12-2026:** tipo medio 3,071 % y precio medio publicado 96,931 % del nominal. Con
  `d = 371`, la fórmula da 96,932 % y una TAE del 3,113 %, la misma que publican. **Ojo: `d = 371` está deducido del
  precio, no de las fechas.** Pendiente de confirmar con las fechas de emisión y vencimiento del Tesoro.
- Con datos oficiales se usa el **precio medio publicado** (el Tesoro lo redondea a 3 decimales), no el recalculado.
  La fórmula solo se usa cuando el usuario da su propio tipo.
- **«Invierto 10.000 € en Letras» = 10.000 € de nominal** (10 letras), en múltiplos de 1.000 €. Lo que se paga hoy es
  menos (unos 9.693 €); al vencimiento se cobran los 10.000 €.
- Rendimiento = nominal − precio pagado (menos comisiones, si el canal las cobra).

**Depósito a plazo**
- El dato del Banco de España es un **tipo efectivo** (como una TAE) de los depósitos **nuevos de hogares hasta 1
  año**: es una media, no la mejor oferta. A 12 meses con un solo pago al vencimiento, TIN y TAE coinciden, así que se
  calcula `bruto = importe · tipo · días / 365` (interés simple, base 365). Si el usuario da el tipo de su banco, manda
  ese.
- El dato del Banco de España llega con uno o dos meses de retraso: se enseña la **fecha del dato** y la de
  publicación.
- Cubierto por el Fondo de Garantía de Depósitos hasta 100.000 € por titular y entidad.

**Unidades en las herramientas (para que la verificación de cifras no falle)**
- Tipos siempre en **porcentaje** (`3.071` es 3,071 %), nunca en fracción. Un tipo entre 0 y 0,1 se rechaza: casi
  seguro es una fracción mal pasada.
- Las herramientas devuelven también las cifras que el modelo suele repetir (el 19 %, los días, los 100.000 € del
  FGD): `core/verify.py` solo da por buena una cifra si sale de una herramienta.

**Cuenta**
- Tipo de la cuenta, con la misma fórmula que el depósito. Liquidez inmediata: es la referencia.

**Impuestos (lo que más se equivoca)**
- La **retención no es el impuesto**: es un pago a cuenta del IRPF.
- **Depósito y cuenta:** el banco retiene un 19 % al pagar los intereses.
- **Letras del Tesoro:** para personas físicas **no llevan retención** (art. 75.3 del Reglamento del IRPF). Tributan
  igual en la base del ahorro, en la declaración del año en que vencen.
- Neto que enseñamos = bruto − **cuota del IRPF del ahorro** con la escala: 19 % hasta 6.000 €; 21 % de 6.000 a
  50.000 €; 23 % de 50.000 a 200.000 €; 27 % de 200.000 a 300.000 €; 30 % desde 300.000 €. Escala a confirmar en la
  Agencia Tributaria antes de la defensa.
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

## Stack y alternativas

| Pieza | Elegimos | Alternativa más barata o rápida | Por qué no |
|---|---|---|---|
| Despliegue | Vercel (FastAPI + HTML estático) | Streamlit Cloud / GitHub Pages | Lo dominamos de la sesión 7; un push publica; API y página en el mismo sitio. Pages no ejecuta Python |
| Agente | Bucle propio con function calling (`core/agent.py`) | LangGraph / agente libre / sin agente | Pocas piezas y explicable línea a línea; presupuesto y verificación son nuestros. [revisar con el enunciado] |
| LLM | gpt-oss-120b en Groq, Gemini de reserva | Modelo más pequeño / local | Gratis, rápido y ya probado en clase. [medir] |
| Protocolo | MCP a mano (JSON-RPC, sin estado) | SDK oficial `mcp` | Sin dependencias, encaja en serverless, explicable. [revisar con el enunciado] |
| Datos | Precalculados en `data/panel.json` | Calcular en cada visita | Sin tokens ni esperas; los datos cambian poco. [revisar] |

## Cómo lo construimos

| Persona | Agente | Modelo |
|---|---|---|
| A (mfdezvicente) | Claude Code (app de escritorio) | Claude Opus 5.5 |
| B | […] | […] |
| C | […] | […] |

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
