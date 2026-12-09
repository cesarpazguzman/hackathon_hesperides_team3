# core/ecb: reglas del módulo BCE

Se suma al `AGENTS.md` de la raíz (idioma, ramas, tests, claves); aquí, lo propio de este módulo. Las fuentes y
las decisiones, explicadas para personas, están en `docs/bce.md`.

## Qué es

La foto del día de la política monetaria del BCE para el servidor MCP: inflación, paro, PIB, regla de Taylor,
tipo de depósito, €STR, curva OIS, swaps de inflación, calendario, comunicado, actas y mercados de predicción. **El código decide qué
datos se sirven y cuándo se refrescan; ningún agente elige series, fechas ni enlaces.**

## Arquitectura (hexagonal)

```
domain/          Python puro: modelos inmutables y cálculos. Sin red, sin archivos, sin reloj del sistema.
application/     puertos (Protocol), casos de uso (uno por cálculo), refresco de fuentes y orquestador.
infrastructure/  adaptadores: uno por fuente (Eurostat, BCE, Eurex, Kalshi, Polymarket, web del BCE), HTTP, caché.
interface/       la salida: presenter (la foto), predictor_package (lo que recibe Kimi), analyst_view (lo que lee
                 el analista con la herramienta `ecb_outlook`, data/ecb/analyst.json).
config.py        series, URLs, constantes y políticas. Sin números mágicos fuera de aquí.
composition.py   el único sitio que conoce las clases concretas y las une.
```

- **Regla de dependencias:** `domain` no importa nada de las otras capas; `application` solo importa `domain`;
  `infrastructure` implementa los puertos de `application`. Nunca al revés.
- **SOLID:** una responsabilidad por clase y por módulo; un puerto pequeño por tipo de dato; una fuente nueva es un
  adaptador nuevo, sin tocar casos de uso ni orquestador; todo adaptador de un puerto cumple el mismo contrato (hay
  tests de contrato); se inyectan las dependencias, no se instancian dentro.
- **OOP y Clean Code:** objetos de valor `@dataclass(frozen=True)`; tipos en todas las firmas; funciones cortas con
  nombres que dicen lo que hacen; sin estado global ni singletons.

## Datos

- **Nunca inventar un dato.** Cada fuente acaba en `ok`, `stale` (dato viejo o sin refrescar, con aviso) o `missing`.
  Un adaptador que falla lanza una excepción; el refresco la contiene y nunca rellena el hueco.
- **Trazabilidad:** cada cifra lleva unidad, periodo, fuente, URL y si es provisional.
- **Frescura:** cada fuente se consulta como mucho una vez al día (UTC); su `FreshnessPolicy` dice cuándo el dato es
  viejo. El orquestador tiene un presupuesto de tiempo (`REFRESH_BUDGET_SECONDS`): lo que no llega se sirve de caché.
- **Composición de la zona del euro:** no se corrige. Se usa el agregado que publica cada fuente y se avisa en la
  salida (`COMPOSITION_NOTE`). Los agentes lo tienen en cuenta al leer.
- **Textos del BCE:** cuenta la fecha de PUBLICACIÓN, no la de la reunión. Son HTML: `html.parser`, sin librerías.

## Predictor (Kimi)

- Kimi recibe el paquete de `interface/predictor_package.py` (la foto SIN la predicción) y los textos del BCE; su
  respuesta se valida en `application/prediction_parser.py`. Nada de lo que diga se guarda sin validar.
- Control de fugas: nunca la reunión del día de corte ni anteriores; documentos solo anteriores al corte y a la
  reunión; caché del futuro ignorada. Ver «Control de fugas» en `docs/bce.md`. Un cambio aquí lleva su test.
- La clave solo en `KIMI_API_KEY`; el POST no sigue redirecciones.

## Rigor financiero

- No redondear al calcular; solo en `interface/presenter.py`.
- `%` para niveles y tasas; `pp` para variaciones de una tasa.
- Curva: tipo cero en capitalización continua, base ACT/360 (`Z = -ln(DF) / (t / 360)`); forwards encadenados
  cada 3 meses hasta 3 años, `F = ln(DF(t1) / DF(t2)) / ((t2 - t1) / 360)`. Sin DF exacto no se interpola.
- Swaps de inflación: `π = ln(I_T / I_0) / τ` con τ = meses / 12 (índices mensuales, 3 meses de retraso);
  pérdida `(π − 2)²` en pp², siempre con la distancia con signo al lado.
- Anualización compuesta: trimestral `(1 + q)^4 - 1`; índice `(I_t / I_t-3)^4 - 1` sobre índice desestacionalizado.
- Taylor: variante con brecha de CRECIMIENTO (no la original), banda de r*, todas las medidas de inflación.

## Tests

- Dominio: valores esperados calculados a mano o de una fuente independiente, nunca con la función que se prueba.
- Adaptadores: respuestas reales grabadas en `tests/ecb/fixtures`, sin red.
- Aplicación: fakes de los puertos; probar también la fuente caída y la fuente lenta.
- Si rompes una línea a propósito, algún test tiene que ponerse en rojo.

## Entorno y dependencias

- **uv, nunca pip:** `uv sync`, `uv add <paquete>==<versión>`, `uv run ...`. Una dependencia nueva va también, con
  la misma versión, a `requirements.txt`: es lo que instala Vercel.
- Solo la biblioteca estándar (más `certifi`, que ya estaba). Nada de pandas.
- Claves solo en variables de entorno; nunca en el código, los logs ni la salida.

## Contrato de salida

`interface/presenter.py` define el JSON que ven el analista y el revisor. Si cambia su forma, sube `SCHEMA_VERSION`
y avisa al equipo.

## Añadir una fuente

1. Modelo en `domain/models.py` si hace falta uno nuevo.
2. Puerto en `application/ports.py`.
3. Adaptador en `infrastructure/`, con respuestas grabadas y su test.
4. Clave en `SourceKey`, `SourceSpec` en el orquestador, política en `config.POLICIES`.
5. Montaje en `composition.py` y salida en `presenter.py`.

## Comandos

```bash
uv sync                                        # entorno
uv run pytest -q                               # todos los tests, sin red
uv run python -m core.ecb                      # la foto del día por consola (con red)
uv run python -m core.ecb --cache-dir data/ecb/seed --budget 120   # refrescar la semilla del repositorio
uv run python -m core.ecb.predict              # predicción del día con Kimi (KIMI_API_KEY; tarda minutos)
uv run python -m scripts.precompute_ecb        # todo lo anterior y data/ecb/analyst.json (lo que lee el analista)
```
