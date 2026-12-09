"""Lectura de HTML con la biblioteca estándar (`html.parser`): el texto de <main> y las listas <dl>.

Las páginas del BCE son HTML, no PDF: no hace falta ninguna librería de extracción.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

BLOCK_TAGS = {"p", "h1", "h2", "h3", "h4", "li", "br", "div", "tr", "dt", "dd"}
SKIP_TAGS = {"script", "style", "noscript"}


def _clean(text: str) -> str:
    return re.sub(r"[ \t\r\f\v]+", " ", text).strip()


class _MainText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._depth_main = 0
        self._skip = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "main":
            self._depth_main += 1
        elif tag in SKIP_TAGS:
            self._skip += 1
        if self._depth_main and tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == "main":
            self._depth_main = max(0, self._depth_main - 1)
        elif tag in SKIP_TAGS:
            self._skip = max(0, self._skip - 1)

    def handle_data(self, data: str) -> None:
        if self._depth_main and not self._skip:
            self.parts.append(data)


def main_text(html: str) -> str:
    """El texto de <main>, un párrafo por línea."""
    parser = _MainText()
    parser.feed(html)
    lines = (_clean(line) for line in "".join(parser.parts).split("\n"))
    return "\n".join(line for line in lines if line)


@dataclass
class DefinitionEntry:
    """Un par <dt>/<dd>: el texto de cada uno, los atributos del <dt> y el primer enlace del <dd>."""

    term: str = ""
    term_attrs: dict[str, str] = field(default_factory=dict)
    description: str = ""
    first_link: str | None = None
    first_link_text: str = ""


class _DefinitionList(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.entries: list[DefinitionEntry] = []
        self._in: str | None = None
        self._in_first_link = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "dt":
            self.entries.append(DefinitionEntry(term_attrs={k.lower(): v or "" for k, v in attrs}))
            self._in = "dt"
        elif tag == "dd" and self.entries:
            self._in = "dd"
        elif tag == "a" and self._in == "dd" and self.entries and self.entries[-1].first_link is None:
            self.entries[-1].first_link = dict(attrs).get("href")
            self._in_first_link = True

    def handle_endtag(self, tag: str) -> None:
        if tag in ("dt", "dd"):
            self._in = None
        elif tag == "a":
            self._in_first_link = False

    def handle_data(self, data: str) -> None:
        if not self.entries or self._in is None:
            return
        entry = self.entries[-1]
        if self._in == "dt":
            entry.term += data
        else:
            entry.description += data
            if self._in_first_link:
                entry.first_link_text += data


def definition_entries(html: str) -> list[DefinitionEntry]:
    parser = _DefinitionList()
    parser.feed(html)
    for entry in parser.entries:
        entry.term, entry.description = _clean(entry.term), _clean(entry.description)
        entry.first_link_text = _clean(entry.first_link_text)
    return parser.entries
