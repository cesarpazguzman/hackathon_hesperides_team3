"""Lo que está calculado DE ANTEMANO (pregunta 4 del tribunal). Python, sin modelo, sin tokens (sesión 6).

    python -m scripts.precompute   descarga los datos oficiales, calcula y escribe data/panel.json

La web y el agente solo LEEN data/panel.json; no recalculan nada de esto en cada visita.
Cada cifra lleva key, name, value, unit, date, source y url (el contrato de docs/decisiones.md).

De dónde sale cada cifra (convenciones en docs/decisiones.md):
  - Letras a 12 meses: Tesoro Público. Su web se pinta con JavaScript y no se puede descargar con Python sin un
    navegador, así que la última subasta se copia a mano en data/raw/tesoro_letras_12m.csv, con URL y fecha.
  - Depósitos y cuenta: Banco de España, Boletín Estadístico, tabla 19.7 (CSV que se descarga).
  - Inflación: INE, API JSON, serie IPC290750 (variación anual del IPC general).
Lo que se descarga se guarda también en data/raw/. Si la descarga falla, se usa esa copia y se dice.
"""

from __future__ import annotations

import csv
import io
import json
import ssl
import sys
import urllib.request
from datetime import date
from pathlib import Path

import certifi

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "data" / "panel.json"
RAW = ROOT / "data" / "raw"
SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())

TESORO_CSV = RAW / "tesoro_letras_12m.csv"
BDE_URL = "https://www.bde.es/webbe/es/estadisticas/compartido/datos/csv/be1907.csv"
BDE_RAW = RAW / "bde_be1907.csv"
BDE_TERM_UP_TO_1Y = "DN_1TI2T0025"   # TEDR, hogares e ISFLSH, depósitos a plazo hasta 1 año, nuevas operaciones
BDE_SIGHT = "DN_1TI1T0010"           # TEDR, hogares e ISFLSH, depósitos a la vista, nuevas operaciones
INE_URL = "https://servicios.ine.es/wstempus/js/ES/DATOS_SERIE/IPC290750?nult=1&tip=A"
INE_RAW = RAW / "ine_ipc290750.json"
MONTHS = {m: i for i, m in enumerate(["ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV",
                                      "DIC"], start=1)}


def download(url: str, copy: Path) -> tuple[bytes, str]:
    """(contenido, fecha de consulta). Guarda una copia; si la red falla, usa la última copia y lo dice."""
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "hackathon-team3"})
        with urllib.request.urlopen(request, timeout=30, context=SSL_CONTEXT) as response:
            content = response.read()
        copy.write_bytes(content)
        return content, date.today().isoformat()
    except OSError as e:
        print(f"[precompute] No se pudo descargar {url} ({e}). Uso la copia {copy.name}.", file=sys.stderr)
        return copy.read_bytes(), "copia guardada"


# ---------- leer cada fuente (sin red: los tests las prueban con las copias de data/raw) ----------

def treasury_bill(path: Path = TESORO_CSV) -> dict:
    """La última subasta de Letras a 12 meses, con días y TAE calculados por Python."""
    row = max(csv.DictReader(path.read_text(encoding="utf-8").splitlines()), key=lambda r: r["auction_date"])
    days = (date.fromisoformat(row["maturity_date"]) - date.fromisoformat(row["settlement_date"])).days
    price = float(row["average_price_pct"])
    tae = round(((100 / price) ** (365 / days) - 1) * 100, 2)
    # El tipo de subasta es simple en base 360 y los depósitos se publican en TAE: la TAE va al lado para que la
    # página no invite a comparar dos medidas distintas.
    detail = f"TAE {_spanish(f'{tae:.2f}')} %: la que se compara con los depósitos"
    return {"key": "treasury_bill_12m", "value": float(row["average_rate_pct"]), "unit": "%",
            "name": "Letras del Tesoro a 12 meses: tipo medio de la última subasta (interés simple, base 360)",
            "date": row["auction_date"], "source": "Tesoro Público, resultado de la última subasta de Letras",
            "url": row["url"], "retrieved": row["retrieved"],
            "price_pct": price, "settlement_date": row["settlement_date"], "maturity_date": row["maturity_date"],
            "days": days, "tae_pct": tae, "detail": detail}


def _spanish(number: str) -> str:
    """Coma decimal para el texto que lee el usuario."""
    return number.replace(".", ",")


def bde_last(content: bytes, series: str) -> tuple[float, str]:
    """(último valor, «AAAA-MM») de una serie del CSV del Banco de España."""
    rows = list(csv.reader(io.StringIO(content.decode("latin-1"))))
    column = rows[0].index(series)
    for row in reversed(rows):
        month, _, year = row[0].partition(" ")
        if month in MONTHS and row[column] not in ("", "_"):
            return float(row[column]), f"{year}-{MONTHS[month]:02d}"
    raise ValueError(f"Sin datos para {series}")


def deposits(content: bytes, retrieved: str) -> list[dict]:
    common = {"unit": "% TAE", "url": BDE_URL, "retrieved": retrieved}
    term, term_month = bde_last(content, BDE_TERM_UP_TO_1Y)
    sight, sight_month = bde_last(content, BDE_SIGHT)
    return [
        {"key": "deposit_12m", "value": round(term, 2), "date": term_month, **common,
         "name": "Depósitos a plazo de hogares hasta 1 año: tipo medio de las nuevas operaciones",
         "source": f"Banco de España, Boletín Estadístico, tabla 19.7, serie {BDE_TERM_UP_TO_1Y} (TEDR)"},
        {"key": "current_account", "value": round(sight, 2), "date": sight_month, **common,
         "name": "Depósitos a la vista de hogares (cuentas): tipo medio de las nuevas operaciones",
         "source": f"Banco de España, Boletín Estadístico, tabla 19.7, serie {BDE_SIGHT} (TEDR)"},
    ]


def inflation(content: bytes, retrieved: str) -> dict:
    point = json.loads(content.decode("utf-8"))["Data"][-1]
    month = int(point["T3_Periodo"].lstrip("M"))
    provisional = point.get("T3_TipoDato") == "Avance"
    return {"key": "cpi_yoy", "value": point["Valor"], "unit": "%", "date": f"{point['Anyo']}-{month:02d}",
            "name": "IPC: variación anual" + (" (indicador adelantado)" if provisional else ""),
            "source": "INE, Índice de Precios de Consumo, serie IPC290750", "url": INE_URL, "retrieved": retrieved}


def metrics() -> list[dict]:
    bde, bde_retrieved = download(BDE_URL, BDE_RAW)
    ine, ine_retrieved = download(INE_URL, INE_RAW)
    return [treasury_bill(), *deposits(bde, bde_retrieved), inflation(ine, ine_retrieved)]


def build() -> dict:
    return {"title": "¿Dónde dejo mis ahorros a 12 meses?",
            "subtitle": "Letras del Tesoro, depósito o cuenta: cuánto te queda neto y después de la inflación",
            "generated": date.today().isoformat(), "metrics": metrics()}


if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    # newline="\n": el mismo archivo en Windows, Mac y Linux (si no, Git lo ve entero cambiado)
    OUTPUT.write_text(json.dumps(build(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Escrito {OUTPUT.relative_to(ROOT)}")
