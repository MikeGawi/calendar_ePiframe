from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from calendar_ePiframe.agenda import (
    PHRASES,
    Cache,
    Day,
    Event,
    Row,
    agenda,
    merged,
    phrases,
    time_text,
)
from epiframe.tiles.names import LANGUAGES

TODAY = date(2026, 12, 15)
NOW = datetime(2026, 12, 15, 10, 30).astimezone()


def at(days: int, hour: int, minute: int = 0) -> datetime:
    moment = datetime.combine(TODAY + timedelta(days=days), datetime.min.time())
    return moment.replace(hour=hour, minute=minute).astimezone()


def on(days: int) -> date:
    return TODAY + timedelta(days=days)


# -------------------------------------------------------------------- events


def test_all_day_event() -> None:
    event = Event("Ski trip", on(2), on(5))

    assert event.all_day
    assert (event.first_day(), event.last_day()) == (on(2), on(4))
    assert not event.ended(NOW + timedelta(days=30))


@pytest.mark.parametrize(
    ("end", "last"),
    [
        (at(0, 11), on(0)),
        (at(1, 0), on(0)),  # midnight: not the next day
        (at(1, 0, 30), on(1)),
    ],
)
def test_timed_event_days(end: datetime, last: date) -> None:
    event = Event("Party", at(0, 9), end)

    assert not event.all_day
    assert (event.first_day(), event.last_day()) == (on(0), last)


def test_event_ending_at_its_midnight_start_takes_that_day() -> None:
    assert Event("Mark", at(0, 0), at(0, 0)).last_day() == on(0)


def test_ended() -> None:
    event = Event("Dentist", at(0, 9), at(0, 10))

    assert event.ended(at(0, 10))
    assert not event.ended(at(0, 9, 59))


@pytest.mark.parametrize(
    "event",
    [
        Event("Ski trip", on(2), on(5)),
        Event("Zażółć", at(0, 9), at(0, 10)),
    ],
)
def test_json(event: Event) -> None:
    assert Event.from_json(event.to_json()) == event


def test_time_text() -> None:
    assert time_text(at(0, 9, 5)) == "9:05"


# -------------------------------------------------------------------- agenda


def test_today_is_always_shown() -> None:
    assert agenda([], NOW, 14) == [Day(TODAY)]


def test_agenda() -> None:
    events = [
        Event("Swimming", at(0, 17), at(0, 18)),
        Event("Dentist", at(0, 9), at(0, 10)),  # ended
        Event("Birthday", on(0), on(1)),
        Event("Ski trip", on(2), on(4)),
        Event("Car service", at(2, 8), at(2, 9)),
        Event("Far away", at(20, 8), at(20, 9)),  # after the horizon
    ]

    assert agenda(events, NOW, 14) == [
        Day(TODAY, [Row("", "Birthday"), Row("17:00", "Swimming")]),
        Day(on(2), [Row("", "Ski trip"), Row("8:00", "Car service")]),
        Day(on(3), [Row("", "Ski trip")]),
    ]


def test_events_that_began_before() -> None:
    events = [
        Event("Night shift", at(-1, 22), at(0, 11)),
        Event("Holiday", on(-3), on(2)),
        Event("Meeting", at(0, 10, 45), at(0, 11)),
    ]

    assert agenda(events, NOW, 2) == [
        Day(
            TODAY, [Row("", "Holiday"), Row("", "Night shift"), Row("10:45", "Meeting")]
        ),
        Day(on(1), [Row("", "Holiday")]),
    ]


def test_long_event_ends_at_the_horizon() -> None:
    days = agenda([Event("Trip", on(1), on(30))], NOW, 3)

    assert [day.day for day in days] == [on(0), on(1), on(2)]


# --------------------------------------------------------------------- cache


def test_merged() -> None:
    swimming = Event("Swimming", at(0, 16), at(0, 17))
    trip = Event("Trip", TODAY + timedelta(days=1), TODAY + timedelta(days=3))
    dentist = Event("Dentist", at(1, 9), at(1, 10))
    concert = Event("Concert", at(2, 20), at(2, 22))
    family = [swimming, dentist, concert]
    work = [trip, swimming]  # an invitation in both calendars

    assert merged([family, work], 10) == [swimming, trip, dentist, concert]
    assert merged([family, work], 2) == [swimming, trip]
    assert merged([], 10) == []


def test_cache(tmp_path: Path) -> None:
    cache = Cache(tmp_path / "events.json")
    events = [Event("Ski trip", on(2), on(5)), Event("Kawa", at(0, 9), at(0, 10))]

    cache.save(NOW, events)

    assert cache.read() == (NOW, events)
    assert "Kawa" in cache.path.read_text()


@pytest.mark.parametrize("content", [None, "broken", "[]", '{"fetched": "x"}'])
def test_no_cache(tmp_path: Path, content: str | None) -> None:
    path = tmp_path / "events.json"
    if content is not None:
        path.write_text(content)

    assert Cache(path).read() == (None, [])


# ------------------------------------------------------------------- phrases


def test_phrases() -> None:
    assert phrases("pl").no_events == "Brak wydarzeń"
    assert phrases("xx") == PHRASES["en"]


def test_phrases_of_all_languages_of_epiframe() -> None:
    assert set(PHRASES) == set(LANGUAGES)
    for texts in PHRASES.values():
        assert "{count}" in texts.more
        assert "{when}" in texts.as_of
