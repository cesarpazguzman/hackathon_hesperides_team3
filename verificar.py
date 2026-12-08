"""Quién comprueba al final: Python, no el modelo (sesiones 2, 5 y 8).

Cada número de la respuesta tiene que haber salido de una herramienta (o estar en la pregunta). Si no, la respuesta
se devuelve al modelo con las cifras señaladas, y si insiste, se enseña marcada como NO verificada.
Límite conocido: comprueba que el número existe en las fuentes, no que sea el número correcto para esa frase.
Eso lo mide `medir.py` con respuestas conocidas.
"""

from __future__ import annotations

import re


def numeros_de(texto: str) -> list[str]:
    """Los números del texto escritos de una sola forma: «3,25» y «3.25» salen «3,25»; «19.336,30», «19336,3»."""
    texto = re.sub(r"(?<=\d)[   ](?=\d{3}(?!\d))", "", texto)
    numeros = []
    for n in re.findall(r"\d+(?:[.,]\d+)*", texto):
        separadores = [s for s in n if s in ".,"]
        if len(set(separadores)) == 2:
            decimal = separadores[-1]
            entero, _, parte = n.rpartition(decimal)
            entero = entero.replace("." if decimal == "," else ",", "")
        elif len(separadores) == 1:
            entero, _, parte = n.replace(",", ".").partition(".")
        else:
            entero, parte = n.replace(".", "").replace(",", ""), ""
        entero, parte = entero.lstrip("0") or "0", parte.rstrip("0")
        numeros.append(f"{entero},{parte}" if parte else entero)
    return numeros


def _redondeos(numero: str) -> set[str]:
    """Las formas aceptables de un número de las fuentes: tal cual, a entero, a 1 y a 2 decimales."""
    valor = float(numero.replace(",", "."))
    formas = {numero, str(round(valor))}
    for decimales in (1, 2):
        texto = f"{valor:.{decimales}f}".rstrip("0").rstrip(".").replace(".", ",")
        formas.add(texto)
    return formas


def sin_respaldo(respuesta: str, fuentes: list[str]) -> list[str]:
    """Los números de la respuesta que no están en ninguna fuente, ni tal cual ni redondeados."""
    validos: set[str] = set()
    for n in numeros_de("\n".join(fuentes)):
        validos |= _redondeos(n)
    return list(dict.fromkeys(n for n in numeros_de(respuesta) if n not in validos))
