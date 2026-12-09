"""Quién comprueba al final: Python, no el modelo (sesiones 2, 5 y 8).

Cada número de la respuesta tiene que haber salido de una herramienta (o estar en la pregunta). Si no, la respuesta
se devuelve al modelo con las cifras señaladas, y si insiste, se enseña marcada como NO verificada.
Límite conocido: comprueba que el número existe en las fuentes, no que sea el número correcto para esa frase.
Eso lo mide `scripts/evaluate.py` con respuestas conocidas.
"""

from __future__ import annotations

import re


def extract_numbers(text: str, spanish: bool = False) -> list[str]:
    """Los números del texto escritos de una sola forma: «3,25» y «3.25» salen «3,25»; «19.336,30», «19336,3».

    Con `spanish=True` (el texto que escribe el modelo), un punto seguido de tres cifras es de miles: «10.000» sale
    «10000». Sin él (el JSON de las herramientas), el punto es decimal: «3.071» sale «3,071».
    """
    text = re.sub(r"(?<=\d)[   ](?=\d{3}(?!\d))", "", text)
    numbers = []
    for n in re.findall(r"\d+(?:[.,]\d+)*", text):
        separators = [s for s in n if s in ".,"]
        if spanish and re.fullmatch(r"\d{1,3}(?:\.\d{3})+", n):
            integer, fraction = n.replace(".", ""), ""
        elif len(set(separators)) == 2:
            decimal = separators[-1]
            integer, _, fraction = n.rpartition(decimal)
            integer = integer.replace("." if decimal == "," else ",", "")
        elif len(separators) == 1:
            integer, _, fraction = n.replace(",", ".").partition(".")
        else:
            integer, fraction = n.replace(".", "").replace(",", ""), ""
        integer, fraction = integer.lstrip("0") or "0", fraction.rstrip("0")
        numbers.append(f"{integer},{fraction}" if fraction else integer)
    return numbers


def _roundings(number: str) -> set[str]:
    """Las formas aceptables de un número de las fuentes: tal cual, a entero, a 1 y a 2 decimales."""
    value = float(number.replace(",", "."))
    forms = {number, str(round(value))}
    for decimals in (1, 2):
        forms.add(f"{value:.{decimals}f}".rstrip("0").rstrip(".").replace(".", ","))
    return forms


def unsupported_numbers(answer: str, sources: list[str]) -> list[str]:
    """Los números de la respuesta que no están en ninguna fuente, ni tal cual ni redondeados."""
    valid: set[str] = set()
    for n in extract_numbers("\n".join(sources)):
        valid |= _roundings(n)
    # En el texto del modelo, «3.071» es ambiguo: 3071 en español o 3,071 con punto decimal (gpt-oss escribe así a
    # veces, y el tipo de la subasta tiene justo tres decimales). Vale si CUALQUIERA de las dos lecturas tiene
    # respaldo. Las dos listas salen de los mismos números, en el mismo orden.
    readings = zip(extract_numbers(answer, spanish=True), extract_numbers(answer))
    return list(dict.fromkeys(spanish for spanish, plain in readings if spanish not in valid and plain not in valid))
