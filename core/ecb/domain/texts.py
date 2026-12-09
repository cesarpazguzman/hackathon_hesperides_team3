"""Quedarse con las secciones de un texto del BCE que importan para la decisión. Python puro.

Las actas del BCE pesan ~75.000 caracteres; para la decisión cuentan la propuesta del economista jefe, la discusión
del Consejo y la decisión. El resto (mercados, análisis económico) repite datos que el paquete ya trae en cifras.
Si no aparece ningún encabezado, se usa el texto entero hasta un máximo, y se dice.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SectionFocus:
    headings: tuple[str, ...]     # secciones que se quedan (cada una llega hasta el siguiente encabezado conocido)
    all_headings: tuple[str, ...]  # todos los encabezados que marcan dónde acaba una sección
    max_chars: int

    def apply(self, text: str) -> tuple[str, str]:
        """(texto recortado, nota de lo que se ha hecho)."""
        lines = text.splitlines()
        starts = [i for i, line in enumerate(lines) if line.strip() in self.all_headings]
        kept: list[str] = []
        for i in starts:
            if lines[i].strip() in self.headings:
                end = next((j for j in starts if j > i), len(lines))
                kept.extend(lines[i:end])
        if kept:
            focused = "\n".join(kept)[: self.max_chars]
            return focused, (f"secciones {', '.join(self.headings)} ({len(focused)} de {len(text)} caracteres)")
        return text[: self.max_chars], (f"sin las secciones esperadas: primeros {min(len(text), self.max_chars)} "
                                        f"de {len(text)} caracteres")
