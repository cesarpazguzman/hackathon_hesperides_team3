# Módulo BCE: fuentes, variables y decisiones

Parte C (Ismael). Lo que sirve `core/ecb` para que el analista (y después el predictor) sepa qué hace y qué puede
hacer el BCE. Cifras comprobadas el 2026-12-08. Reglas para el agente que programa: `core/ecb/CLAUDE.md`.

## Por qué está en el producto

La Letra y el depósito **fijan** el tipo a 12 meses; la cuenta **flota** con el BCE. Lo que se espera del BCE es
parte de la decisión del ahorrador: si se esperan subidas, fijar hoy pesa distinto que si se esperan bajadas. El
producto lo enseña como contexto, con su fuente, y la decisión sigue siendo del usuario.

## Fuentes (las fija el código; nadie las elige al usarlo)

| Variable | Fuente | Serie | Frecuencia | Aviso si el dato tiene más de |
|---|---|---|---|---|
| Inflación general, interanual | Eurostat | `prc_hicp_minr`, geo=EA, unit=RCH_A, coicop18=TOTAL | Mensual (avance a fin de mes) | 45 días |
| Inflación subyacente, interanual | Eurostat | ídem, coicop18=TOT_X_NRG_FOOD | Mensual | 45 días |
| Índice general desestacionalizado | Portal de datos del BCE | `HICP.M.U2.Y.000000.4F0.INX` | Mensual | 60 días |
| Índice subyacente desestacionalizado | Portal de datos del BCE | `HICP.M.U2.Y.XEF000.4F0.INX` | Mensual | 60 días |
| Paro | Eurostat | `une_rt_m`, geo=EA21, SA, total | Mensual (~30 días de retraso) | 75 días |
| PIB real | Eurostat | `namq_10_gdp`, geo=EA, CLV20_MEUR, SCA, B1GQ | Trimestral | 150 días |
| Tipo de la facilidad de depósito | Portal de datos del BCE | `FM.D.U2.EUR.4F.KR.DFR.LEV` | Diaria | 5 días |
| €STR | Portal de datos del BCE | `EST.B.EU000A2X2A25.WT` | Días hábiles | 5 días |
| Curva OIS €STR: forwards de 3 en 3 meses hasta 3 años, y tipos cero a 3M, 6M, 1Y y 2Y | Eurex Clearing, precios de liquidación OTC | curva `EUR.ESTR.1D` | Diaria | 5 días |
| Swaps de inflación (6M, 1Y, 2Y) | Eurex Clearing, mismo archivo | curva `EUR.HICPXT.0D` (HICP sin tabaco, índice proyectado) | Diaria | 5 días |
| Calendario de reuniones | Web del BCE | calendario del Consejo de Gobierno | Anual | — |
| Comunicado de la última decisión | Web del BCE | listado `govcdec/mopo/{año}` | Cada reunión (6-7 semanas) | 60 días |
| Actas de la última reunión | Web del BCE | listado `accounts/{año}` | ~4 semanas después de cada reunión | 75 días |
| Mercados de predicción | Kalshi (`KXCBDECISIONEU`), Polymarket («ECB Interest Rates: …») | por reunión | Una consulta al día | 3 días |

Cada fuente se consulta **como mucho una vez al día**. Si falla, se usa la última copia (en `/tmp` o la semilla de
`data/ecb/seed`) y la salida lo dice; si no hay copia, el dato sale como `missing`. Nunca se inventa.

## Variables calculadas (las calcula Python, no el modelo)

| Variable | Definición |
|---|---|
| Variación de la inflación interanual | Diferencia en pp con la de hace 3 y 12 meses |
| Inflación trimestral anualizada | `(I_t / I_t-3)^4 - 1` sobre el índice desestacionalizado, y su variación frente a la de hace 3 meses |
| Paro trimestral | Media de los tres meses del último trimestre completo; variación frente al trimestre anterior y al mismo del año anterior (pp) |
| Paro anual | Media de los 12 meses que acaban con ese trimestre; variación frente a los 12 anteriores (pp) |
| PIB trimestral anualizado | `(L_t / L_t-1)^4 - 1` con los niveles (la tasa publicada solo tiene un decimal) |
| Regla de Taylor | `i = r* + π + 0,5·(π − 2) + 0,5·(g − 1,5)`, con r* real de −0,5 / 0 / +0,5 (BCE, Economic Bulletin 1/2025) |
| Forwards OIS | `F = ln(DF(t1) / DF(t2)) / ((t2 − t1) / 360)`, tramos 0-3M, 3M-6M… 33M-36M; y cada uno menos el depósito y menos el €STR (pp) |
| Inflación implícita en los swaps | `π = ln(I_T / I_0) / τ` (continua), con I_0 el índice base y τ = meses / 12 |
| Pérdida frente al objetivo | `(π − 2)²` en pp² para 6M, 1Y y 2Y; se da también la distancia `π − 2` con signo |
| Mercados | Precio medio entre oferta y demanda, normalizado para que los resultados de cada reunión sumen 100 % |

La regla de Taylor se calcula con **las cuatro medidas** de inflación (general o subyacente; interanual o
trimestral anualizada) y el agente decide cuál pesa más. Es la variante con brecha de **crecimiento**, no la
original con brecha de producción en nivel, y es una referencia, no una previsión.

## Decisiones y lo que aprendimos de los datos

- **Eurostat cambió el dataset de inflación en 2026.** `prc_hicp_manr` se quedó en diciembre de 2025; lo nuevo está
  en `prc_hicp_minr` (clasificación ECOICOP 2). Con el enlace viejo, la herramienta habría servido datos de hace un
  año sin dar error: por eso hay un aviso de antigüedad para cada fuente.
- **El BCE también:** su conjunto `ICP` se quedó en 2025; los índices desestacionalizados de 2026 están en `HICP`.
- **La zona del euro ya tiene 21 países.** No se corrige la composición: cada fuente usa su agregado y la salida
  lleva un aviso fijo. Eurostat solo publica el paro con `EA21`.
- **El enlace de Eurex cambia cada día** (`settlement-prices_AAAAMMDD.csv`): se lee la página y se toma el más
  reciente. El archivo pesa ~64 MB; leyéndolo por líneas y cortando al terminar la curva, 3-7 s en vez de ~40 s.
- **Tipo cero de Eurex** comprobado sobre sus 22.335 puntos: es exactamente `−ln(DF) / (t / 360)`.
- **Swaps de inflación en el mismo CSV de Eurex.** La curva `EUR.HICPXT.0D` no trae el tipo del swap sino el
  índice proyectado (HICP de la zona del euro sin tabaco, el de los swaps del euro) con **3 meses de retraso**: la fila
  de la valoración es el índice base ya publicado (sep-26 = 104,29 el 07-12-2026) y cada fecha de pago lleva el índice
  de 3 meses antes. Se ve en la estacionalidad: la caída de enero por las rebajas sale en la fila de abril. El
  adaptador comprueba que el mes base sea el de la valoración menos 3 y, si no, falla. τ sale exacto de los meses del
  índice. Avisos para el agente: el 6M lleva estacionalidad (índice sin desestacionalizar), el plazo empieza 3 meses
  atrás y la inflación implícita incluye primas de riesgo y de liquidez. Pendiente: contrastar 104,29 con el índice
  publicado (el portal del BCE daba 503 el 08-12).
- **Las actas del BCE son HTML, no PDF:** se leen con la biblioteca estándar (MinerU, pensado para PDF, no hace falta).
- **Kalshi y Polymarket están bloqueados en España** por la Dirección General de Ordenación del Juego (el DNS
  devuelve un certificado de `*.juegoilegal.es`). No se salta el bloqueo. En Vercel (fuera de España) responden;
  en local salen como `missing`. Los precios se usan solo como dato, nunca como invitación a operar.
- **El portal de datos del BCE es lento e intermitente** (503, respuestas de 15-45 s): reintentos, presupuesto de
  tiempo y copia guardada.

## Predictor (Kimi)

`python -m scripts.precompute_ecb` (o, solo la predicción, `uv run python -m core.ecb.predict`) refresca la foto del día, se la manda a Kimi (`kimi-k3.1-pro`, clave en
`KIMI_API_KEY`) y guarda su estimación (subir, mantener o bajar, con probabilidades y motivos). Se lanza aparte,
como mucho una vez al día: el modelo razona durante minutos, así que nunca se llama mientras el usuario pregunta. El
analista y el revisor leen la copia guardada, con su estado (`ok`, `stale` a los 3 días, `missing` si la reunión ya
pasó). Es una **opinión de un modelo**, no una previsión oficial.

Lo que comprueba Python, no el modelo:
- Sin próxima reunión o sin tipo de depósito vigente y al día: «insufficient_data» sin llamar al modelo.
- La fecha de la reunión la pone Python. Cada ruta de `evidence` tiene que existir en el paquete (las demás se
  descartan y se apuntan). Si el JSON no cumple el contrato, no se guarda nada.
- Cada cifra del texto del modelo tiene que estar en el paquete o en los documentos; si no, va a
  `unverified_numbers` y el analista recibe un aviso.

### Lo que lee el analista: `ecb_outlook` (data/ecb/analyst.json)

Una vez al día, de antemano, `python -m scripts.precompute_ecb`:
1. Refresca la foto del BCE y la guarda en la semilla (`data/ecb/seed`).
2. Llama a Kimi si hoy no se ha hecho (`--force-kimi` para repetir, `--no-kimi` para no llamar). Además de la
   predicción, Kimi escribe dos textos para el analista, de 5 a 10 líneas cada uno: `documents_summary` (lo que dicen
   el comunicado y las actas, sin su opinión) y `rationale` (las razones de su estimación). Se validan como el resto:
   si no tienen entre 5 y 10 líneas se apunta en `validation_notes` (no se rechaza: repetir cuesta minutos y dinero)
   y las cifras que no estén en el paquete o en los documentos van a `unverified_numbers`.
3. Python monta `data/ecb/analyst.json` (`core/ecb/interface/analyst_view.py`): los DATOS del paquete tal cual (las
   cifras no pasan por el modelo), los textos del BCE solo con título, fecha y enlace más el resumen de Kimi, y la
   predicción sin lo que es para auditar (rutas de evidencia, notas): dirección, probabilidades, razones, estado.

El archivo se sube al repositorio y Vercel lo sirve tal cual: una pregunta lo lee en milisegundos; Kimi nunca corre
mientras alguien pregunta. La herramienta `ecb_outlook()` (en `core/tools.py`) NO lo devuelve entero (unos 30.000
caracteres, ~10.000 tokens que el analista reenviaría al modelo en cada vuelta: Groq lo rechazó en producción). Sin
`section` da lo esencial, unos 11.500 caracteres: tipos y reuniones, la predicción con sus razones (probabilidades
también en %), el resumen de los documentos, los mercados por dirección y, en `data`, los datos en los que se basa
Kimi (inflación, paro, PIB, Taylor, swaps de inflación y forwards OIS) compactos: cada cifra con valor, unidad y
periodo, la fuente una vez por sección y sin URLs ni convenciones. Con `section` (`ois_curve`, `inflation_swaps`,
`inflation`, `unemployment`, `growth`, `taylor`, `prediction_markets`, `sources`, `notes`), esa parte entera.

Por qué los datos van en lo esencial (09/12/2026): sin ellos el analista solo veía la predicción y casi nunca pedía
las secciones, así que no podía explicar con Taylor, paro o inflación por qué Kimi espera lo que espera. Y por qué
las probabilidades van también en %: el verificador de cifras no reconoce «94 %» en «0.94»; tachaba la cifra y el
analista acababa citando los mercados en lugar de la predicción.

### Control de fugas (auditado el 2026-12-08)

- **Nunca se predice una reunión del mismo día de corte o anterior:** el día de la reunión su resultado puede estar
  publicado (comunicado, mercados al 99 %). Esa reunión y sus mercados salen del paquete; el objetivo es la siguiente.
- **Documentos:** solo los publicados hasta la fecha de corte y antes de la reunión que se predice. Los demás no van
  ni en texto ni en metadatos (título, fecha).
- **El modelo no ve su propia predicción anterior:** el paquete se construye sin ella (hay test).
- **Caché o semilla «del futuro»** (descargada después del reloj): se ignora.
- **Clave:** solo en la cabecera de la petición; el POST nunca sigue redirecciones (urllib reenviaría la cabecera a
  otro dominio); no sale en errores, logs, caché ni salida.
- **Memoria del modelo:** el prompt la prohíbe y las cifras se comprueban, pero el control es parcial (enteros
  pequeños, cifras frecuentes en las actas y razonamientos sin cifras pasan). En vivo no importa: el resultado de una
  reunión futura no puede estar en su entrenamiento.

**Solo para un backtest histórico (hoy no se hace):** las fuentes devuelven siempre el último dato, con revisiones,
no el que había en una fecha; y el modelo puede recordar decisiones pasadas. Para medir aciertos en el pasado haría
falta guardar la foto de cada día (vintages) y anonimizar fechas o comparar con un control.

## Pendiente

- Refresco diario automático (un GitHub Action que lance `scripts.precompute_ecb` y haga commit de `data/ecb`): hoy
  se lanza a mano. Necesitaría `KIMI_API_KEY` como secreto del repositorio.
