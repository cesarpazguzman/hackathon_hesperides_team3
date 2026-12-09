"""Comprobar lo que cita el modelo contra el paquete que recibió (como `core/verify.py` hace con las cifras).

- Rutas: `policy.deposit_facility_rate.value`, `ois_curve.points[1].zero_rate_pct`. Puntos para las claves y
  `[n]` para las listas. Una ruta existe si lleva a un valor que no es nulo: un dato ausente no es evidencia.
- Cifras: cada número del texto del modelo tiene que estar en el paquete o en los documentos que recibió. Si no,
  sale de su memoria (fuga de información) o es inventado: se apunta para que lo vea quien lea la predicción.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

_PATH = re.compile(r"^[A-Za-z_]\w*(\[\d+\])*(\.[A-Za-z_]\w*(\[\d+\])*)*$")
_STEP = re.compile(r"([A-Za-z_]\w*)|\[(\d+)\]")
_NUMBER = re.compile(r"(?<![\w.])-?\d+(?:[.,]\d+)?")
SMALL_INTEGERS = 31   # días, meses, plazos («6 meses», «2 años»): demasiado comunes para decir nada


def path_exists(package: Any, path: str) -> bool:
    if not isinstance(path, str) or not _PATH.match(path):
        return False
    node = package
    for key, index in _STEP.findall(path):
        if key:
            if not isinstance(node, dict) or key not in node:
                return False
            node = node[key]
        else:
            position = int(index)
            if not isinstance(node, list) or position >= len(node):
                return False
            node = node[position]
    return node is not None


def numbers_in(value: Any) -> Iterable[str]:
    """Todos los números de un JSON (valores y dentro de los textos), como texto."""
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, (int, float)):
        yield repr(value)
    elif isinstance(value, str):
        yield from (m.replace(",", ".") for m in _NUMBER.findall(value))
    elif isinstance(value, dict):
        for item in value.values():
            yield from numbers_in(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from numbers_in(item)


def _decimals(number: str) -> int:
    return len(number.split(".")[1]) if "." in number else 0


class NumberIndex:
    """Las cifras conocidas (paquete y documentos). Una cifra del texto vale si coincide redondeando a sus decimales."""

    def __init__(self, sources: Iterable[Any]) -> None:
        self._known = [float(n) for source in sources for n in numbers_in(source)]

    def including(self, values: Iterable[float]) -> NumberIndex:
        """Otro índice con estas cifras de más (p. ej. las probabilidades del propio modelo, que puede citar)."""
        extended = NumberIndex(())
        extended._known = [*self._known, *values]
        return extended

    def is_known(self, number: str) -> bool:
        number = number.replace(",", ".")   # «3,7» y «3.7» son la misma cifra (y tienen un decimal)
        value = float(number)
        if value.is_integer() and abs(value) <= SMALL_INTEGERS and _decimals(number) == 0:
            return True
        places = _decimals(number)
        return any(round(k, places) == round(value, places) or round(abs(k), places) == round(abs(value), places)
                   for k in self._known)

    def unknown_in(self, texts: Iterable[str]) -> tuple[str, ...]:
        found = []
        for text in texts:
            for number in _NUMBER.findall(text):
                if not self.is_known(number) and number not in found:
                    found.append(number)
        return tuple(found)
