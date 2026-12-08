"""Tests del precálculo (parte A), sin red: leen las copias de data/raw o datos pequeños escritos aquí.

Esperados calculados a mano, no con las funciones que se prueban.
"""

import json
import urllib.request

from scripts import precompute


def test_treasury_bill_days_and_tae_from_the_official_auction():
    # Subasta del 01/12/2026: liquidación 04/12/2026, vencimiento 10/12/2027 → 365 + 6 = 371 días.
    # TAE = (100 / 96,931) ^ (365 / 371) − 1 = 3,113 % → 3,11 %.
    bill = precompute.treasury_bill()
    assert (bill["value"], bill["price_pct"], bill["days"], bill["tae_pct"]) == (3.071, 96.931, 371, 3.11)
    assert bill["url"].startswith("https://www.tesoro.es/")


def test_treasury_bill_card_shows_the_tae_next_to_the_simple_rate():
    # 3,071 % es interés simple en base 360 y los depósitos se publican en TAE: sin la TAE al lado, la página
    # invita a comparar 3,07 con 2,39, que no son la misma medida.
    bill = precompute.treasury_bill()
    assert bill["detail"] == "TAE 3,11 %: la que se compara con los depósitos"


BDE_SAMPLE = ('"CÓDIGO DE LA SERIE",DN_1TI1T0010,DN_1TI2T0025\n'
              '"SEP 2026",0.1601,2.2964\n'
              '"OCT 2026",0.1661,_\n'
              '"FUENTE","",""\n').encode("latin-1")


def test_bde_takes_the_last_month_with_data_and_skips_placeholders():
    # En OCT 2026 el plazo viene «_» (sin dato): hay que quedarse con SEP 2026.
    assert precompute.bde_last(BDE_SAMPLE, "DN_1TI2T0025") == (2.2964, "2026-09")
    assert precompute.bde_last(BDE_SAMPLE, "DN_1TI1T0010") == (0.1661, "2026-10")


def test_deposits_are_rounded_and_carry_series_and_url():
    term, sight = precompute.deposits(BDE_SAMPLE, "2026-12-08")
    assert (term["key"], term["value"], term["date"]) == ("deposit_12m", 2.3, "2026-09")
    assert (sight["key"], sight["value"]) == ("current_account", 0.17)
    assert "DN_1TI2T0025" in term["source"] and term["url"] == precompute.BDE_URL


def test_inflation_marks_the_flash_estimate():
    content = json.dumps({"Data": [{"T3_TipoDato": "Avance", "T3_Periodo": "M11", "Anyo": 2026,
                                    "Valor": 4.1}]}).encode()
    cpi = precompute.inflation(content, "2026-12-08")
    assert (cpi["value"], cpi["date"]) == (4.1, "2026-11")
    assert "adelantado" in cpi["name"]


def test_download_falls_back_to_the_saved_copy(tmp_path, monkeypatch):
    copy = tmp_path / "copy.csv"
    copy.write_bytes(b"saved")

    def offline(*_args, **_kwargs):
        raise OSError("sin red")
    monkeypatch.setattr(urllib.request, "urlopen", offline)
    assert precompute.download("https://example.invalid", copy) == (b"saved", "copia guardada")


def test_saved_copies_still_parse():
    # Las copias de data/raw son las que se usan si la red falla en la demo: tienen que seguir leyéndose.
    assert precompute.bde_last(precompute.BDE_RAW.read_bytes(), precompute.BDE_TERM_UP_TO_1Y)[0] > 0
    assert precompute.inflation(precompute.INE_RAW.read_bytes(), "copia")["key"] == "cpi_yoy"
