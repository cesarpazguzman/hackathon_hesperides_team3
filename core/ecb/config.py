"""Todo lo que se puede cambiar sin tocar la lógica: series, URLs, constantes y políticas. Sin números mágicos.

Cada constante lleva su porqué o su fuente. Las fuentes, explicadas para personas, están en docs/bce.md.
"""

from __future__ import annotations

from core.ecb.application.orchestrator import SourceKey
from core.ecb.domain.freshness import FreshnessPolicy
from core.ecb.infrastructure.ecb_data import EcbSeriesQuery
from core.ecb.infrastructure.eurostat import EurostatQuery

# ---------- HTTP ----------
HTTP_TIMEOUT_SECONDS = 15.0
HTTP_RETRIES = 2              # el portal del BCE da 503 de vez en cuando
HTTP_BACKOFF_SECONDS = 0.5
HTTP_USER_AGENT = "hackathon-team3-ecb/0.1"
REFRESH_BUDGET_SECONDS = 8.0  # el cliente MCP del analista corta a los 10 s

# ---------- zona del euro ----------
# No se corrige nada por los cambios de composición (decisión del equipo): se usa el agregado que publica cada
# fuente y se avisa en la salida. Eurostat publica el paro solo con la composición vigente (EA21).
EURO_AREA_GEO = "EA"
EURO_AREA_LABOUR_GEO = "EA21"
COMPOSITION_NOTE = ("Zona del euro: cada fuente usa su propio agregado (Eurostat: EA, de composición cambiante, para "
                    "inflación y PIB; EA21 para el paro). Cuando entra un país, el nivel puede saltar: al comparar "
                    "periodos de antes y después de una ampliación, tenlo en cuenta.")

# ---------- Eurostat ----------
EUROSTAT_API = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data"
# prc_hicp_minr (clasificación ECOICOP 2) sustituye a prc_hicp_manr, que se quedó en diciembre de 2025.
HICP_HEADLINE_ANNUAL = EurostatQuery(
    SourceKey.HEADLINE_ANNUAL, "IPC armonizado general, tasa interanual", "%", "prc_hicp_minr",
    (("geo", EURO_AREA_GEO), ("unit", "RCH_A"), ("coicop18", "TOTAL")), last_periods=14)
HICP_CORE_ANNUAL = EurostatQuery(
    SourceKey.CORE_ANNUAL, "IPC armonizado sin energía ni alimentos, tasa interanual", "%", "prc_hicp_minr",
    (("geo", EURO_AREA_GEO), ("unit", "RCH_A"), ("coicop18", "TOT_X_NRG_FOOD")), last_periods=14)
UNEMPLOYMENT = EurostatQuery(
    SourceKey.UNEMPLOYMENT, "Tasa de paro, desestacionalizada", "%", "une_rt_m",
    (("geo", EURO_AREA_LABOUR_GEO), ("s_adj", "SA"), ("age", "TOTAL"), ("sex", "T"), ("unit", "PC_ACT")),
    last_periods=30)   # 24 meses para comparar dos medias de 12, más el trimestre en curso
REAL_GDP = EurostatQuery(
    SourceKey.REAL_GDP, "PIB real, volúmenes encadenados (2020), desestacionalizado", "millones de euros",
    "namq_10_gdp", (("geo", EURO_AREA_GEO), ("unit", "CLV20_MEUR"), ("s_adj", "SCA"), ("na_item", "B1GQ")),
    last_periods=8)

# ---------- portal de datos del BCE ----------
ECB_DATA_API = "https://data-api.ecb.europa.eu/service/data"
DEPOSIT_FACILITY_RATE = EcbSeriesQuery(
    SourceKey.DEPOSIT_RATE, "Tipo de la facilidad de depósito", "%", "FM", "D.U2.EUR.4F.KR.DFR.LEV",
    last_observations=5)
ESTR = EcbSeriesQuery(SourceKey.ESTR, "€STR (tipo a un día)", "%", "EST", "B.EU000A2X2A25.WT", last_observations=5)
# Conjunto HICP (el antiguo ICP se quedó en diciembre de 2025). Ajuste "Y": desestacionalizado y de calendario.
HICP_HEADLINE_ADJUSTED = EcbSeriesQuery(
    SourceKey.HEADLINE_INDEX, "IPC armonizado general, índice desestacionalizado", "índice", "HICP",
    "M.U2.Y.000000.4F0.INX", last_observations=8)
HICP_CORE_ADJUSTED = EcbSeriesQuery(
    SourceKey.CORE_INDEX, "IPC armonizado sin energía ni alimentos, índice desestacionalizado", "índice", "HICP",
    "M.U2.Y.XEF000.4F0.INX", last_observations=8)

# ---------- curva OIS ----------
EUREX_SETTLEMENT_PAGE = "https://www.eurex.com/ec-en/clear/eurex-otc-clear/settlement-prices"
ESTR_CURVE_ID = "EUR.ESTR.1D"
CURVE_TENORS_MONTHS = {"3M": 3, "6M": 6, "1Y": 12, "2Y": 24}   # tipos cero (para comparar con la Letra a 12 meses)
FORWARD_STEP_MONTHS = 3        # forwards encadenados cada 3 meses...
FORWARD_HORIZON_MONTHS = 36    # ...hasta 3 años: la senda que descuenta el mercado

# ---------- swaps de inflación (mismo archivo de Eurex) ----------
# HICP de la zona del euro sin tabaco (el índice de los swaps de inflación del euro), con 3 meses de retraso.
HICP_SWAP_CURVE_ID = "EUR.HICPXT.0D"
INFLATION_SWAP_TENORS_MONTHS = {"6M": 6, "1Y": 12, "2Y": 24}
INFLATION_SWAP_LAG_MONTHS = 3
INFLATION_SWAPS_NOTE = ("Swaps de inflación (Eurex, HICP de la zona del euro sin tabaco): π = ln(I_T/I_0)/τ en "
                        "capitalización continua y pérdida = (π − 2)² en pp². Por el retraso de 3 meses, cada plazo "
                        "mide la inflación entre índices de hace 3 meses y de dentro de τ − 3 meses (ver «period»), "
                        "no desde hoy. El índice NO está desestacionalizado: el plazo de 6 meses lleva "
                        "estacionalidad. La inflación implícita incluye primas de riesgo y de liquidez: es lo que "
                        "descuenta el mercado, no una previsión pura.")

# ---------- web del BCE ----------
ECB_WEBSITE = "https://www.ecb.europa.eu"
ECB_CALENDAR_PATH = "/press/calendars/mgcgc/html/index.en.html"
ECB_STATEMENTS_LISTING = "/press/govcdec/mopo/{year}/html/index_include.en.html"
ECB_ACCOUNTS_LISTING = "/press/accounts/{year}/html/index_include.en.html"

# ---------- mercados de predicción ----------
KALSHI_API = "https://api.elections.kalshi.com/trade-api/v2"
KALSHI_SERIES = "KXCBDECISIONEU"
KALSHI_PAGE = "https://kalshi.com/markets/kxcbdecisioneu"
POLYMARKET_API = "https://gamma-api.polymarket.com"
POLYMARKET_QUERY = "ECB Interest Rates"
POLYMARKET_TITLE_PREFIX = "ECB Interest Rates:"
POLYMARKET_EVENT_URL = "https://polymarket.com/event/{slug}"
MARKETS_NOTE = ("Kalshi y Polymarket están bloqueados en España por la Dirección General de Ordenación del Juego: "
                "sus precios se usan solo como dato de lo que descuenta el mercado, nunca como invitación a operar. "
                "Las probabilidades están NORMALIZADAS (los resultados de cada reunión suman 100 %) a partir del "
                "punto medio entre oferta y demanda; dependen de la liquidez de cada mercado.")

# ---------- predictor (Kimi, de Moonshot) ----------
# La clave, en la variable de entorno KIMI_API_KEY (.env de la raíz o Vercel). Nunca aquí.
KIMI_API_BASE = "https://api.moonshot.ai/v1"
KIMI_MODEL = "kimi-k3.1-pro"           # se puede cambiar con la variable de entorno KIMI_MODEL
KIMI_MAX_TOKENS = 16000                # incluye el razonamiento del modelo, que cuenta como salida
KIMI_TIMEOUT_SECONDS = 120.0           # entre dos trozos de la respuesta (se pide en streaming)
KIMI_DEADLINE_SECONDS = 900.0          # tope total: razona durante minutos, por eso no se llama al preguntar
KIMI_RETRIES = 0                       # nunca reintentar: un POST repetido se cobra dos veces
PREDICTION_MAX_AGE_DAYS = 3            # a partir de aquí la predicción guardada sale como «stale»
# De las actas, al predictor solo van las secciones de la decisión (encabezados del acta del 26-11-2026).
ACCOUNT_SECTIONS = ("Monetary policy considerations and policy options",
                    "Monetary policy stance and policy considerations",
                    "Monetary policy decisions and communication")
ACCOUNT_HEADINGS = ("Financial market developments",
                    "The global environment and economic and monetary developments in the euro area",
                    *ACCOUNT_SECTIONS, "Economic, monetary and financial analyses", "Members")
MAX_DOCUMENT_CHARS = 40000

# ---------- regla de Taylor (variante con brecha de crecimiento) ----------
# r* real: banda de -0,5 % a +0,5 % (BCE, Economic Bulletin 1/2025, recuadro de Brand, Lisack y Mazelis).
R_STAR_LOW, R_STAR_CENTRAL, R_STAR_HIGH = -0.5, 0.0, 0.5
INFLATION_TARGET = 2.0        # objetivo simétrico del BCE
TREND_GROWTH = 1.5            # crecimiento de largo plazo del PIB real (decisión del equipo)
TAYLOR_NOTE = ("Regla de Taylor, variante con brecha de CRECIMIENTO: i = r* + π + 0,5·(π − 2) + 0,5·(g − 1,5), con "
               "g el crecimiento del PIB real del último trimestre anualizado. No es la regla original (brecha de "
               "producción en nivel). Es una referencia, no una previsión.")

# ---------- frescura: a partir de cuántos días desde el final del periodo del dato se avisa ----------
POLICIES = {
    SourceKey.HEADLINE_ANNUAL: FreshnessPolicy(max_age_days=45),   # avance a final de mes
    SourceKey.CORE_ANNUAL: FreshnessPolicy(max_age_days=45),
    SourceKey.HEADLINE_INDEX: FreshnessPolicy(max_age_days=60),
    SourceKey.CORE_INDEX: FreshnessPolicy(max_age_days=60),
    SourceKey.UNEMPLOYMENT: FreshnessPolicy(max_age_days=75),      # sale con unos 30-35 días de retraso
    SourceKey.REAL_GDP: FreshnessPolicy(max_age_days=150),         # trimestral, avance a los 30 días
    SourceKey.DEPOSIT_RATE: FreshnessPolicy(max_age_days=5),
    SourceKey.ESTR: FreshnessPolicy(max_age_days=5),
    SourceKey.OIS_CURVE: FreshnessPolicy(max_age_days=5),          # diario, días hábiles
    SourceKey.INFLATION_SWAPS: FreshnessPolicy(max_age_days=5),    # mismo archivo diario de Eurex
    SourceKey.CALENDAR: FreshnessPolicy(max_age_days=365),
    SourceKey.STATEMENT: FreshnessPolicy(max_age_days=60),         # una reunión cada 6-7 semanas
    SourceKey.ACCOUNT: FreshnessPolicy(max_age_days=75),
    SourceKey.MARKETS: FreshnessPolicy(max_age_days=3),
}
