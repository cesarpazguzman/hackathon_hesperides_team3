"""Medid antes de mejorar (sesión 9). La tabla de antes y después sale de aquí.

    python medir.py --etiqueta antes          corre evaluacion/preguntas.json y guarda evaluacion/resultados/antes.json
    (cambiáis UNA pieza: el prompt, una herramienta, el modelo...)
    python medir.py --etiqueta despues
    python medir.py --comparar antes despues  imprime la tabla en Markdown para docs/medicion.md

Buenas preguntas: con respuesta conocida y calculada por Python, y que el modelo NO pueda saberse de memoria
(posteriores a su fecha de corte). Si todas salen bien antes de mejorar nada, son demasiado fáciles.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import agente
import verificar

AQUI = Path(__file__).resolve().parent
PREGUNTAS = AQUI / "evaluacion" / "preguntas.json"
RESULTADOS = AQUI / "evaluacion" / "resultados"


def acierta(respuesta: str, esperado: float | None, tolerancia: float) -> bool | None:
    """¿Aparece en la respuesta algún número a menos de `tolerancia` del esperado? None si no hay esperado."""
    if esperado is None:
        return None
    for n in verificar.numeros_de(respuesta):
        if abs(float(n.replace(",", ".")) - esperado) <= tolerancia:
            return True
    return False


def correr(etiqueta: str) -> dict:
    preguntas = json.loads(PREGUNTAS.read_text(encoding="utf-8"))
    filas = []
    for p in preguntas:
        try:
            r = agente.investigar(p["pregunta"])
        except RuntimeError as e:
            r = {"respuesta": f"ERROR: {e}", "verificada": False, "pasos": [], "tokens": {"entrada": 0, "salida": 0},
                 "segundos": 0, "incompleta": True, "modelo": None}
        fila = {"id": p["id"], "acierta": acierta(r["respuesta"], p.get("esperado"), p.get("tolerancia", 0.01)),
                "verificada": r["verificada"], "incompleta": r.get("incompleta", False),
                "herramientas": sum(1 for s in r["pasos"] if s["tipo"] == "herramienta"),
                "tokens": r["tokens"]["entrada"] + r["tokens"]["salida"], "segundos": r["segundos"],
                "modelo": r.get("modelo"), "respuesta": r["respuesta"]}
        filas.append(fila)
        print(f"{p['id']}: acierta={fila['acierta']} verificada={fila['verificada']} "
              f"tokens={fila['tokens']} {fila['segundos']}s")
        time.sleep(1)  # sin ráfagas: los gratuitos cortan con 429
    resumen = resumir(filas)
    RESULTADOS.mkdir(parents=True, exist_ok=True)
    (RESULTADOS / f"{etiqueta}.json").write_text(
        json.dumps({"etiqueta": etiqueta, "resumen": resumen, "filas": filas}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    print(json.dumps(resumen, ensure_ascii=False, indent=2))
    return resumen


def resumir(filas: list[dict]) -> dict:
    con_esperado = [f for f in filas if f["acierta"] is not None]
    n = len(filas) or 1
    return {
        "preguntas": len(filas),
        "aciertos": f"{sum(f['acierta'] for f in con_esperado)}/{len(con_esperado)}",
        "verificadas": f"{sum(f['verificada'] for f in filas)}/{len(filas)}",
        "incompletas": sum(f["incompleta"] for f in filas),
        "tokens_medios": round(sum(f["tokens"] for f in filas) / n),
        "segundos_medios": round(sum(f["segundos"] for f in filas) / n, 1),
        "modelos": sorted({f["modelo"] for f in filas if f["modelo"]}),
    }


def comparar(antes: str, despues: str) -> str:
    a = json.loads((RESULTADOS / f"{antes}.json").read_text(encoding="utf-8"))["resumen"]
    d = json.loads((RESULTADOS / f"{despues}.json").read_text(encoding="utf-8"))["resumen"]
    lineas = [f"| Métrica | {antes} | {despues} |", "|---|---|---|"]
    lineas += [f"| {k} | {a[k]} | {d[k]} |" for k in a]
    return "\n".join(lineas)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--etiqueta", help="nombre de esta medición, p. ej. antes o v2-prompt")
    parser.add_argument("--comparar", nargs=2, metavar=("ANTES", "DESPUES"))
    args = parser.parse_args()
    if args.comparar:
        print(comparar(*args.comparar))
    elif args.etiqueta:
        correr(args.etiqueta)
    else:
        parser.print_help()
