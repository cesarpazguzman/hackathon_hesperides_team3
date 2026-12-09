"""Lo que la web enseña sin preguntar a ningún modelo: las tres opciones para un importe y el BCE en una tarjeta.

Python hace todas las cuentas con las MISMAS herramientas que usa el analista (`net_return`, `real_return`) y los
mismos datos precalculados (`data/panel.json`, `data/ecb/analyst.json`). La web solo pinta (AGENTS.md).

Para comparar Letras (371 días) con un depósito (365) se usa el neto ANUALIZADO: comparar los euros de plazos distintos
favorece al más largo. La rentabilidad real sale de ese neto anual y del último IPC (Fisher, `real_return`).
"""

from __future__ import annotations

import json

from core import tools

MIN_AMOUNT, MAX_AMOUNT = 1_000, 1_000_000   # las Letras van en múltiplos de 1.000 € de nominal
TAX_PCT = 19   # IRPF del ahorro hasta 6.000 € de rendimiento (docs/decisiones.md, convenciones)

# key del panel, nombre, cómo se dice en una frase, base de días (Letras 360; depósito y cuenta 365) y qué hay que saber de cada una.
OPTIONS = [
    ("treasury_bill_12m", "Letras del Tesoro a 12 meses", "las Letras del Tesoro", 360,
     "Pagas menos hoy y cobras el nominal al vencimiento. Sin retención: el impuesto va en la declaración."),
    ("deposit_12m", "Depósito a plazo a 1 año", "el depósito a plazo", 365,
     "Tipo medio del mercado, no la mejor oferta. El banco retiene el 19 % al pagar. Garantizado hasta 100.000 €."),
    ("current_account", "Cuenta remunerada", "la cuenta remunerada", 365,
     "Disponible cuando quieras. Es la referencia: lo que ganas sin atar el dinero."),
]
DIRECTIONS = {"hike": "Subida", "hold": "Mantener", "cut": "Bajada"}


def _number(value: float, decimals: int) -> str:
    """1234.5 -> «1.234,50» (formato español, para las frases que escribe Python)."""
    return f"{value:,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _eur(value: float) -> str:
    return f"{_number(value, 0 if float(value).is_integer() else 2)} €"


def _pct(value: float) -> str:
    return f"{_number(value, 2).rstrip('0').rstrip(',')} %"


def _panel() -> dict:
    return {m["key"]: m for m in json.loads((tools.DATA_DIR / "panel.json").read_text(encoding="utf-8"))["metrics"]}


def compare(amount: float) -> dict:
    """Las tres opciones para `amount` euros, de más a menos neto anual, y cuál deja más."""
    if not MIN_AMOUNT <= amount <= MAX_AMOUNT:
        raise ValueError(f"El importe tiene que estar entre {MIN_AMOUNT:,} y {MAX_AMOUNT:,} €".replace(",", "."))
    panel = _panel()
    cpi = panel["cpi_yoy"]
    options = []
    for key, name, phrase, day_count, note in OPTIONS:
        metric = panel[key]
        days = metric.get("days", 365)
        result = tools.net_return(amount, metric["value"], days, TAX_PCT, day_count)
        annual_net_pct = round(((1 + result["net"] / amount) ** (365 / days) - 1) * 100, 2)
        real = tools.real_return(annual_net_pct, cpi["value"])
        options.append({
            "key": key, "name": name, "phrase": phrase, "note": note,
            "rate_pct": metric["value"], "rate_unit": metric["unit"], "tae_pct": metric.get("tae_pct"),
            "days": days, "gross_eur": result["gross"], "tax_eur": result["tax"], "net_eur": result["net"],
            "annual_net_pct": annual_net_pct, "real_pct": real["real_pct"], "loses_purchasing_power": real["real_pct"] < 0,
            "date": metric["date"], "source": metric["source"], "url": metric.get("url", ""),
        })
    options.sort(key=lambda o: o["annual_net_pct"], reverse=True)
    best = options[0]
    beats_inflation = [o for o in options if not o["loses_purchasing_power"]]
    headline = (f"Con {_eur(amount)}, lo que más te deja: {best['phrase']}, con {_eur(best['net_eur'])} netos "
                f"(un {_pct(best['annual_net_pct'])} al año). ")
    headline += ("Con la inflación al " + _pct(cpi["value"]) + ", ninguna de las tres te protege: todas pierden poder "
                 "de compra." if not beats_inflation else
                 f"Con la inflación al {_pct(cpi['value'])}, solo {len(beats_inflation)} de las tres le gana.")
    return {"amount": amount, "tax_pct": TAX_PCT, "best": best["key"], "headline": headline, "options": options,
            "inflation": {"value": cpi["value"], "date": cpi["date"], "source": cpi["source"], "url": cpi.get("url", "")}}


def ecb_card() -> dict:
    """El BCE en una tarjeta: tipo de depósito, próxima reunión y la predicción del modelo (Kimi), con su fecha."""
    path = tools.DATA_DIR / "ecb" / "analyst.json"
    if not path.exists():
        return {"available": False}
    from core.ecb.interface.analyst_view import tool_view
    view = tool_view(json.loads(path.read_text(encoding="utf-8")), "")
    policy, prediction = view.get("policy", {}), view.get("prediction", {})
    rate = policy.get("deposit_facility_rate", {})
    probabilities = prediction.get("probabilities") or {}
    rationale = (prediction.get("rationale") or "").split("\n")
    texts = view.get("central_bank_texts", {})
    return {
        "available": True,
        "deposit_rate": {"value": rate.get("value"), "date": rate.get("period"), "source": rate.get("source"),
                         "url": rate.get("url")},
        "next_meeting": (policy.get("next_meetings") or [None])[0],
        "prediction": None if prediction.get("status") != "ok" else {
            "meeting_date": prediction.get("meeting_date"),
            "direction": DIRECTIONS.get(prediction.get("direction"), prediction.get("direction")),
            "probabilities_pct": [{"label": DIRECTIONS[k], "key": k, "pct": round(probabilities.get(k, 0) * 100)}
                                  for k in ("hike", "hold", "cut")],
            "model": prediction.get("model"), "as_of": prediction.get("as_of"),
            "headline": rationale[0], "rationale": rationale[1:],
            "note": prediction.get("note"),
        },
        "documents": [{"title": d.get("title"), "published": d.get("published"), "url": d.get("url")}
                      for d in (texts.get("statement"), texts.get("account")) if d],
    }
