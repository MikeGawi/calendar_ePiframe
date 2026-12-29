"""Calendar_ePiframe: the next events of Google Calendars in a tile (ePiframe 2.4+).

The events are read at every photo change (``refresh_minutes=0``: when the tile
is drawn, not more often than once a minute) or every ``refresh_minutes`` (the
service, :meth:`Plugin.refresh`), and at midnight; they are kept in
``events.json`` and drawn in the tile placed on the *Tiles* page
(:meth:`Plugin.draw_tile`).
The events of all the calendars (``calendar_id``: IDs separated with commas)
are drawn together. When any calendar can't be read, the last events of all
are drawn with "as of" (none goes missing without a word) and the problem is
reported to ePiframe (the diagnostics, Home Assistant, Telegram after an hour).
"""

from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from epiframe.config.property import ConfigProperty, PropertyType
from epiframe.plugins import google
from epiframe.plugins.base import Plugin as PluginBase
from epiframe.plugins.schedule import Schedule
from epiframe.tiles.model import Tile, TileSize
from epiframe.tiles.names import as_of_text
from epiframe.web.extensions import Action

from .agenda import DAY, Cache, Day, Event, agenda, merged, phrases
from .drawing import CalendarPainter
from .google_calendar import CalendarClient, CalendarError

if TYPE_CHECKING:
    from epiframe.service.frame import Frame

CACHE_FILE = "events.json"
MIDNIGHT = "0:00"  # "today" moves
AT_PHOTO = 0  # refresh_minutes: read the events at every photo change
FRESH = timedelta(minutes=1)  # AT_PHOTO: the events read so recently are used
SHORTEST = 5  # refresh_minutes other than AT_PHOTO


def _now() -> datetime:
    return datetime.now().astimezone()


def check_refresh(value: str) -> None:
    if AT_PHOTO < int(value) < SHORTEST:
        raise ValueError(f"0 (at every photo change) or at least {SHORTEST}")


class Plugin(PluginBase):
    name = "Calendar"
    author = "MikeGawi"
    description = "The next events of Google Calendars in a tile"
    site = "https://github.com/MikeGawi/calendar_ePiframe"
    info = "Google Calendar API with a service account key, LGPL-2.1"
    requires = "2.6"  # the tile of any cells
    # what the tile showed at the last refresh
    _shown: tuple[list[Day], str | None] | None = None

    def settings(self) -> list[ConfigProperty]:
        return [
            *super().settings(),  # is_enabled
            ConfigProperty(
                "calendar_id",
                PropertyType.STRING_LIST,
                dependency="is_enabled",
                delimiter=",",
            ),
            # empty: the key of Google Drive (drive_key_file of ePiframe)
            ConfigProperty("key_file", PropertyType.FILE, not_empty=False),
            ConfigProperty(
                "horizon_days", PropertyType.INTEGER, min_value=1, max_value=60
            ),
            ConfigProperty(
                "max_events", PropertyType.INTEGER, min_value=1, max_value=250
            ),
            ConfigProperty(
                "refresh_minutes",
                PropertyType.INTEGER,
                min_value=AT_PHOTO,
                check=check_refresh,
            ),
        ]

    # ------------------------------------------------------------------ data

    @property
    def cache(self) -> Cache:
        return Cache(self.path / CACHE_FILE)

    @property
    def key_file(self) -> str:
        return google.key_file(self.config.get("key_file"), self.global_config)

    @property
    def calendar_ids(self) -> list[str]:
        ids = self.config.get("calendar_id").split(",")
        return [stripped for calendar in ids if (stripped := calendar.strip())]

    @property
    def refresh_minutes(self) -> int:
        return self.config.getint("refresh_minutes")

    def schedule(self) -> Schedule | None:
        if self.refresh_minutes == AT_PHOTO:
            return Schedule(at=(MIDNIGHT,))
        every = timedelta(minutes=self.refresh_minutes)
        return Schedule(every=every, at=(MIDNIGHT,))

    def refresh(self, frame: "Frame") -> bool:
        """Read the events; return whether the tile looks different from the
        last refresh (at the start of the service: from the kept events)."""
        now = _now()
        before = self._shown if self._shown is not None else self._picture(now)
        self._read(now)
        self._shown = self._picture(now)
        return self._shown != before

    def _read(self, now: datetime) -> None:
        """Read the events; an error is logged and reported."""
        try:
            self.update(now)
        except CalendarError as error:
            self.logger.error(f"Can't read the calendars: {error}")
            self.report_problem(f"Can't read the calendars: {error}")

    def update(self, now: datetime) -> list[Event]:
        """Read the events of all the calendars from today on and keep them;
        raise ``CalendarError`` (then nothing is kept)."""
        client = CalendarClient.from_key_file(self.key_file)
        start = datetime.combine(now.date(), datetime.min.time()).astimezone()
        end = start + DAY * self.config.getint("horizon_days")
        limit = self.config.getint("max_events")
        calendars = [
            client.events(calendar, start, end, limit) for calendar in self.calendar_ids
        ]
        events = merged(calendars, limit)
        self.cache.save(now, events)
        self.report_success()
        return events

    def _picture(self, now: datetime) -> tuple[list[Day], str | None]:
        """What the tile shows at ``now``: the agenda and its note."""
        fetched, events = self.cache.read()
        days = agenda(events, now, self.config.getint("horizon_days"))
        return days, self._note(fetched, now)

    def _note(self, fetched: datetime | None, now: datetime) -> str | None:
        """ "as of ..." when the events are older than two refreshes (at every
        photo change: when the last reading failed)."""
        if fetched is None:
            return None
        late = timedelta(minutes=2 * self.refresh_minutes) or 2 * FRESH
        if now - fetched <= late:
            return None
        return as_of_text(fetched.astimezone(), self.global_config.get("language"))

    # ------------------------------------------------------------------- tile

    def tile_sizes(self) -> list[TileSize]:
        return [
            TileSize.SMALL,
            TileSize.WIDE,
            TileSize.LARGE,
            TileSize.STRIP,
            TileSize.CELLS,
        ]

    def draw_tile(self, tile: Tile) -> None:
        now = _now()
        if self.refresh_minutes == AT_PHOTO:
            fetched = self.cache.read()[0]
            if fetched is None or now - fetched >= FRESH:
                self._read(now)
        days, note = self._picture(now)
        painter = CalendarPainter(tile, now.date(), phrases(tile.language))
        painter.draw(days, note)

    # ----------------------------------------------------------------- action

    def add_action(self, frame: "Frame") -> list[Action]:
        def read_now() -> None:
            self.update(_now())  # an error is the answer
            frame.overlays()

        return [
            Action(
                "calendar",
                "Refresh Calendar",
                read_now,
                "bi bi-calendar-event",
                description="Read the calendars again and show them",
            )
        ]
