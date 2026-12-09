"""De objetos del dominio a JSON y de vuelta, guiado por las anotaciones de tipo. Para la caché y la semilla.

JSON y no pickle: la semilla va en el repositorio y tiene que poder leerse y revisarse a mano.
"""

from __future__ import annotations

import types
from dataclasses import fields, is_dataclass
from datetime import date, datetime
from enum import Enum
from typing import Any, Union, get_args, get_origin, get_type_hints


def to_jsonable(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return {f.name: to_jsonable(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (datetime, date)):   # datetime antes que date: es una subclase
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return [to_jsonable(v) for v in value]
    if isinstance(value, dict):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    return value


def from_jsonable(value_type: Any, data: Any) -> Any:
    origin = get_origin(value_type)
    if value_type is Any:
        return data
    if origin in (Union, types.UnionType):
        if data is None:
            return None
        options = [a for a in get_args(value_type) if a is not type(None)]
        if len(options) != 1:
            raise TypeError(f"Solo se admiten uniones con None: {value_type}")
        return from_jsonable(options[0], data)
    if origin is tuple:
        args = get_args(value_type)
        if len(args) == 2 and args[1] is Ellipsis:
            return tuple(from_jsonable(args[0], item) for item in data)
        return tuple(from_jsonable(a, item) for a, item in zip(args, data))
    if origin is list:
        return [from_jsonable(get_args(value_type)[0], item) for item in data]
    if isinstance(value_type, type) and is_dataclass(value_type):
        hints = get_type_hints(value_type)
        return value_type(**{f.name: from_jsonable(hints[f.name], data[f.name])
                             for f in fields(value_type) if f.name in data})
    if isinstance(value_type, type) and issubclass(value_type, Enum):
        return value_type(data)
    if value_type is datetime:
        return datetime.fromisoformat(data)
    if value_type is date:
        return date.fromisoformat(data)
    if value_type in (float, int, str, bool):
        return value_type(data)
    raise TypeError(f"Tipo no soportado: {value_type}")
