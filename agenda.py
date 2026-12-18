"""The events of the calendar and the days of the agenda drawn on the tile.

An event is all-day (dates, the end is the day after the last one, as Google
Calendar gives it) or timed (aware datetimes). The agenda starts today: days
without events are left out (except today), all-day events and timed ones that
began on an earlier day come first in their day, without a time; timed events
that have ended are hidden. The events are kept in a file of the plugin folder
(:class:`Cache`): the service fetches them, the photo update draws them.
"""

import json
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from epiframe.core.files import write_text_atomic

DAY = timedelta(days=1)


@dataclass(frozen=True)
class Event:
    title: str  # may be empty: drawn as "(No title)"
    start: date | datetime  # a date: all-day
    end: date | datetime  # exclusive: the day after an all-day event

    @property
    def all_day(self) -> bool:
        return not isinstance(self.start, datetime)

    def first_day(self) -> date:
        return _day(self.start)

    def last_day(self) -> date:
        """The last day the event takes (a timed event ending at midnight
        doesn't take the next day)."""
        if not isinstance(self.end, datetime):
            return self.end - DAY
        end = _local(self.end)
        midnight = end.time() == datetime.min.time()
        return (
            end.date() - DAY
            if midnight and end.date() > self.first_day()
            else end.date()
        )

    def ended(self, now: datetime) -> bool:
        return isinstance(self.end, datetime) and _local(self.end) <= now

    def to_json(self) -> dict[str, str]:
        return {
            "title": self.title,
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "Event":
        return cls(str(data["title"]), _moment(data["start"]), _moment(data["end"]))


def _moment(text: str) -> date | datetime:
    if len(text) == len("2026-12-15"):
        return date.fromisoformat(text)
    return datetime.fromisoformat(text)


def _local(moment: datetime) -> datetime:
    return moment.astimezone()


def _day(moment: date | datetime) -> date:
    return _local(moment).date() if isinstance(moment, datetime) else moment


@dataclass(frozen=True)
class Row:
    """One event in a day: ``time`` is empty for an all-day one."""

    time: str
    title: str


@dataclass
class Day:
    day: date
    rows: list[Row] = field(default_factory=list)


def time_text(moment: datetime) -> str:
    return f"{moment.hour}:{moment.minute:02}"


def agenda(events: list[Event], now: datetime, days: int) -> list[Day]:
    """The days from today on (``days`` of them) with their events."""
    today = now.date()
    dates = [today + DAY * number for number in range(days)]
    agenda_days = {day: Day(day) for day in dates}
    for event in sorted(events, key=_order):
        if event.ended(now):
            continue
        for day in _days(event, today, days):
            agenda_days[day].rows.append(_row(event, day))
    return [day for day in agenda_days.values() if day.rows or day.day == today]


def _order(event: Event) -> tuple[bool, datetime]:
    """All-day events first, then by the start (a timed event that began on an
    earlier day comes before the ones of the day)."""
    start = event.start
    if isinstance(start, datetime):
        return True, _local(start)
    return False, datetime.combine(start, datetime.min.time()).astimezone()


def merged(calendars: list[list[Event]], limit: int) -> list[Event]:
    """The first ``limit`` events of all the calendars by their start (all-day
    events of a day before its timed ones); an event in two calendars once."""
    events = dict.fromkeys(event for events in calendars for event in events)
    return sorted(events, key=_start)[:limit]


def _start(event: Event) -> tuple[datetime, bool]:
    timed, start = _order(event)
    return start, timed


def _days(event: Event, today: date, days: int) -> list[date]:
    first = max(event.first_day(), today)
    last = min(event.last_day(), today + DAY * (days - 1))
    return [first + DAY * number for number in range((last - first).days + 1)]


def _row(event: Event, day: date) -> Row:
    start = event.start
    if isinstance(start, datetime) and _local(start).date() == day:
        return Row(time_text(_local(start)), event.title)
    return Row("", event.title)  # all-day, or the next days of a timed event


# ----------------------------------------------------------------- the cache


@dataclass
class Cache:
    """The last fetched events in the file ``path``."""

    path: Path

    def read(self) -> tuple[datetime | None, list[Event]]:
        """When the events were fetched and the events (``None``: never)."""
        try:
            data = json.loads(self.path.read_text())
            fetched = datetime.fromisoformat(data["fetched"])
            events = [Event.from_json(item) for item in data["events"]]
        except (OSError, ValueError, KeyError, TypeError):
            return None, []
        return fetched, events

    def save(self, fetched: datetime, events: list[Event]) -> None:
        data = {"fetched": fetched.isoformat(), "events": [e.to_json() for e in events]}
        write_text_atomic(self.path, json.dumps(data, ensure_ascii=False, indent=1))


# ----------------------------------------------------------------- the texts


@dataclass(frozen=True)
class Phrases:
    no_events: str
    more: str  # {count}
    as_of: str  # {when}
    untitled: str


PHRASES = {
    "en": Phrases("No events", "+{count} more", "as of {when}", "(No title)"),
    "pl": Phrases("Brak wydarzeń", "+{count} więcej", "stan na {when}", "(Bez tytułu)"),
    "de": Phrases("Keine Termine", "+{count} weitere", "Stand {when}", "(Kein Titel)"),
    "fr": Phrases(
        "Aucun événement", "+{count} autres", "données du {when}", "(Sans titre)"
    ),
    "es": Phrases("Sin eventos", "+{count} más", "datos de {when}", "(Sin título)"),
    "it": Phrases(
        "Nessun evento", "+{count} altri", "dati del {when}", "(Senza titolo)"
    ),
    "nl": Phrases("Geen afspraken", "+{count} meer", "stand {when}", "(Geen titel)"),
    "pt": Phrases("Sem eventos", "+{count} mais", "dados de {when}", "(Sem título)"),
    "cs": Phrases("Žádné události", "+{count} další", "stav k {when}", "(Bez názvu)"),
}


def phrases(code: str) -> Phrases:
    return PHRASES.get(code, PHRASES["en"])
