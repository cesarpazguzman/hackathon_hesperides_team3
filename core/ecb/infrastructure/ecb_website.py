"""Adaptador de la web del BCE: calendario de reuniones, comunicado de la última decisión y actas.

- Calendario: la tabla <dl> de la página de calendarios. Una fecha de decisión es el día de una reunión de
  política monetaria que no es «Day 1» (el segundo día, o el único si la reunión dura uno).
- Comunicado y actas: los listados anuales (`.../{año}/html/index_include.en.html`) traen cada entrada con su fecha
  de PUBLICACIÓN en `isoDate`. Se toma la más reciente en inglés; en enero, si el año aún no tiene ninguna, la del
  anterior.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from urllib.parse import urljoin

from core.ecb.application.ports import Clock
from core.ecb.domain.models import CentralBankText, MeetingCalendar, Provenance, TextKind
from core.ecb.infrastructure.html_text import DefinitionEntry, definition_entries, main_text
from core.ecb.infrastructure.http import HttpGateway, HttpStatusError

MEETING_OF = re.compile(r"Meeting of (.+?\d{4})")


def decision_dates(entries: list[DefinitionEntry]) -> tuple[date, ...]:
    dates = set()
    for entry in entries:
        text = entry.description.lower()
        if "monetary policy meeting" in text and "non-monetary" not in text and "day 1" not in text:
            dates.add(datetime.strptime(entry.term, "%d/%m/%Y").date())
    return tuple(sorted(dates))


class EcbWebsite:
    """MeetingCalendarSource y CentralBankTextSource."""

    def __init__(self, http: HttpGateway, clock: Clock, base_url: str, calendar_path: str,
                 statements_listing: str, accounts_listing: str) -> None:
        self._http = http
        self._clock = clock
        self._base_url = base_url
        self._calendar_path = calendar_path
        self._statements_listing = statements_listing
        self._accounts_listing = accounts_listing

    def meeting_calendar(self) -> MeetingCalendar:
        url = urljoin(self._base_url, self._calendar_path)
        dates = decision_dates(definition_entries(self._get(url)))
        if not dates:
            raise ValueError("El calendario del BCE no tiene ninguna reunión de política monetaria")
        return MeetingCalendar(dates, Provenance("BCE, calendario de reuniones del Consejo de Gobierno", url))

    def latest_statement(self) -> CentralBankText:
        return self._latest(TextKind.STATEMENT, self._statements_listing)

    def latest_account(self) -> CentralBankText:
        return self._latest(TextKind.ACCOUNT, self._accounts_listing)

    def _latest(self, kind: TextKind, listing_template: str) -> CentralBankText:
        year = self._clock.now().year
        for listing_year in (year, year - 1):
            entry = self._newest_english_entry(urljoin(self._base_url, listing_template.format(year=listing_year)))
            if entry is not None:
                break
        else:
            raise LookupError(f"El BCE no tiene publicado ningún texto de tipo {kind.value} en {year - 1}-{year}")
        url = urljoin(self._base_url, entry.first_link or "")
        meeting = MEETING_OF.search(entry.first_link_text)
        return CentralBankText(kind=kind, title=entry.first_link_text, published=date.fromisoformat(
            entry.term_attrs["isodate"]), url=url, text=main_text(self._get(url)),
            meeting=meeting[1] if meeting else "")

    def _newest_english_entry(self, listing_url: str) -> DefinitionEntry | None:
        try:
            entries = definition_entries(self._get(listing_url))
        except HttpStatusError as error:
            if error.status == 404:
                return None
            raise
        dated = [e for e in entries if e.term_attrs.get("isodate") and (e.first_link or "").endswith(".en.html")]
        return max(dated, key=lambda e: e.term_attrs["isodate"], default=None)

    def _get(self, url: str) -> str:
        return self._http.get(url).decode("utf-8", errors="replace")
