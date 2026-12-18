"""The tile of the calendar, drawn with ePiframe's drawing kit.

- ``small``: today; ``wide``: today and tomorrow side by side;
- ``large`` and a column strip: the agenda, day after day;
- a row strip (top, bottom): the days of the agenda side by side.

A day starts with its header ("Today, 15 Dec"; today inverted), then its events
("9:00 Dentist", all-day ones without the time). What doesn't fit ends with
"+3 more"; old events (the calendar couldn't be read) get "as of 15 Dec 18:00".
"""

from dataclasses import dataclass
from datetime import date, datetime

from PIL import ImageFont

from epiframe import fonts
from epiframe.tiles import names
from epiframe.tiles.model import Edge, Tile, TileSize
from epiframe.tiles.paint import MIN_TEXT, SPACING, Box, Painter, shorten
from epiframe.tiles.theme import Ink, text_on

from .agenda import DAY, Day, Phrases, Row, time_text

TEXT = 0.12  # the text size, of a cell
MIN_SIZE = 16  # px: smaller is hard to read across a room
TIME_SAMPLE = "00:00"  # the width of the time column


@dataclass(frozen=True)
class Header:
    day: date


@dataclass(frozen=True)
class More:
    count: int


@dataclass(frozen=True)
class Empty:
    pass


Item = Header | Row | More | Empty


def text_size(tile: Tile) -> int:
    """The size of the texts: a part of one cell of the grid."""
    if tile.size is TileSize.STRIP:
        cell = min(tile.width, tile.height)
    else:
        columns, rows = tile.size.cells
        cell = min(tile.width // columns, tile.height // rows)
    return max(MIN_SIZE, MIN_TEXT, round(cell * TEXT))


def date_labels(day: date, today: date, code: str) -> list[str]:
    """The header of ``day``, from the longest: ``Monday, 21 Dec``, ``Mon, 21
    Dec``, ``Mon`` (``Today, 15 Dec``, ``Today``)."""
    month = names.month_name(day, code, short=True)
    when = names.language(code).date.format(day=day.day, month=month)
    full, short = (
        _capital(names.day_label(day, today, code, brief)) for brief in (False, True)
    )
    return list(dict.fromkeys([f"{full}, {when}", f"{short}, {when}", short]))


def _capital(text: str) -> str:
    """``czwartek`` at the start of a header: ``Czwartek``."""
    return text[:1].upper() + text[1:]


def first_fitting(texts: list[str], font: ImageFont.FreeTypeFont, width: int) -> str:
    """The first of ``texts`` that fits in ``width``, else the last one shortened."""
    found = next((text for text in texts if font.getlength(text) <= width), None)
    return found if found is not None else shorten(texts[-1], font, width)


def note_text(fetched: datetime, code: str, texts: Phrases) -> str:
    """``as of 15 Dec 18:00``."""
    month = names.month_name(fetched, code, short=True)
    day = names.language(code).date.format(day=fetched.day, month=month)
    return texts.as_of.format(when=f"{day} {time_text(fetched)}")


def items_of(days: list[Day]) -> list[Item]:
    items: list[Item] = []
    for day in days:
        items.append(Header(day.day))
        items.extend(day.rows or [Empty()])
    return items


def fitting(items: list[Item], capacity: int) -> list[Item]:
    """The items that fit in ``capacity`` lines, the last one "+N more" when
    some events are left out (never a header without its events)."""
    if len(items) <= capacity:
        return items
    kept = items[: max(0, capacity - 1)]
    while kept and isinstance(kept[-1], Header):
        kept.pop()
    hidden = sum(isinstance(item, Row) for item in items[len(kept) :])
    return [*kept, More(hidden)] if capacity else []


class CalendarPainter:
    """Draws the ``days`` of the agenda on ``tile``."""

    def __init__(self, tile: Tile, today: date, texts: Phrases) -> None:
        self.tile = tile
        self.today = today
        self.texts = texts
        self.paint = Painter(tile)
        self.size = text_size(tile)
        self.step = round(self.size * (1 + SPACING))

    def draw(self, days: list[Day], note: str | None = None) -> None:
        paint = self.paint
        paint.card()
        left, top, right, bottom = paint.inner
        if note is not None:
            bottom -= self.step
            self._line((left, bottom, right, bottom + self.step), note, ink=Ink.MUTED)
        box = (left, top, right, bottom)
        columns = self._columns(days)
        if columns is None:
            self._list(box, days)
            return
        gap = paint.padding
        width = (right - left - gap * (len(columns) - 1)) // len(columns)
        for number, day in enumerate(columns):
            start = left + number * (width + gap)
            self._list((start, top, start + width, bottom), [day])

    def _columns(self, days: list[Day]) -> list[Day] | None:
        """The days side by side, ``None``: one list."""
        tile = self.tile
        if tile.size is TileSize.SMALL:
            return [self._day(days, self.today)]
        if tile.size is TileSize.WIDE:
            return [self._day(days, self.today), self._day(days, self.today + DAY)]
        if tile.size is TileSize.STRIP and tile.edge in (Edge.TOP, Edge.BOTTOM):
            count = max(1, tile.width // (2 * tile.height))
            return days[:count]
        return None

    @staticmethod
    def _day(days: list[Day], day: date) -> Day:
        return next((found for found in days if found.day == day), Day(day))

    # ---------------------------------------------------------------- a list

    def _list(self, box: Box, days: list[Day]) -> None:
        left, top, right, bottom = box
        capacity = (bottom - top) // self.step
        for number, item in enumerate(fitting(items_of(days), capacity)):
            line_top = top + number * self.step
            self._item((left, line_top, right, line_top + self.step), item)

    def _item(self, box: Box, item: Item) -> None:
        texts = self.texts
        if isinstance(item, Header):
            self._header(box, item.day)
        elif isinstance(item, Row):
            self._row(box, item)
        elif isinstance(item, More):
            self._line(box, texts.more.format(count=item.count), ink=Ink.MUTED)
        else:
            self._line(box, texts.no_events, ink=Ink.MUTED)

    def _header(self, box: Box, day: date) -> None:
        left, top, right, bottom = box
        font = fonts.text_font(self.size, bold=True)
        labels = date_labels(day, self.today, self.tile.language)
        label = first_fitting(labels, font, right - left)
        if day != self.today:
            self._line(box, label, bold=True, ink=Ink.ACCENT)
            return
        # today: inverted
        theme = self.paint.theme
        side = self.paint.padding // 2
        fill = theme.text
        self.paint.draw.rectangle(
            (left - side, top, right + side - 1, bottom - 1), fill
        )
        middle = (top + bottom) / 2
        self.paint.draw.text((left, middle), label, text_on(fill), font, "lm")

    def _row(self, box: Box, row: Row) -> None:
        left, top, right, bottom = box
        title = row.title or self.texts.untitled
        if not row.time:
            self._line(box, title)
            return
        font = fonts.text_font(self.size, bold=True)
        self._line(box, row.time, bold=True)
        start = left + round(font.getlength(TIME_SAMPLE + " "))
        self._line((start, top, right, bottom), title)

    def _line(
        self, box: Box, text: str, *, bold: bool = False, ink: Ink = Ink.TEXT
    ) -> None:
        """``text`` at the left of ``box``, shortened to its width."""
        left, top, right, bottom = box
        font = fonts.text_font(self.size, bold)
        line = shorten(text, font, right - left)
        self.paint.text(
            (left, (top + bottom) / 2), line, self.size, bold=bold, ink=ink, anchor="lm"
        )
