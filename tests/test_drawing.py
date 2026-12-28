from datetime import date

import pytest
from PIL import Image

from calendar_ePiframe.agenda import Day, Row, phrases
from calendar_ePiframe.drawing import (
    CalendarPainter,
    Empty,
    Header,
    Item,
    More,
    date_labels,
    first_fitting,
    fitting,
    items_of,
    text_size,
)
from epiframe import fonts
from epiframe.tiles.model import Edge, Tile, TileSize
from epiframe.tiles.theme import BLACK, WHITE, Palette, Theme, ThemeName

TODAY = date(2026, 12, 15)
TOMORROW = date(2026, 12, 16)
THURSDAY = date(2026, 12, 17)
EN = phrases("en")


def tile(
    size: TileSize,
    width: int,
    height: int,
    edge: Edge | None = None,
    *,
    theme: ThemeName = ThemeName.LIGHT,
    language: str = "en",
    cells: tuple[int, int] = (0, 0),
) -> Tile:
    image = Image.new("RGB", (width, height), (90, 160, 200))
    palette = Palette((200, 30, 30), None)
    theme_of = Theme.make(theme, palette)
    return Tile(image, size, edge, None, theme_of, language, cells=cells)


# ------------------------------------------------------------------- texts


@pytest.mark.parametrize(
    ("made", "size"),
    [
        (tile(TileSize.SMALL, 160, 160), 19),
        (tile(TileSize.WIDE, 320, 160), 19),
        (tile(TileSize.LARGE, 320, 320), 19),
        (tile(TileSize.STRIP, 160, 480, Edge.LEFT), 19),
        (tile(TileSize.STRIP, 800, 160, Edge.TOP), 19),
        (tile(TileSize.SMALL, 48, 48), 16),
        (tile(TileSize.CELLS, 480, 320, cells=(3, 2)), 19),
        (tile(TileSize.CELLS, 160, 480, cells=(1, 3)), 19),
    ],
)
def test_text_size(made: Tile, size: int) -> None:
    assert text_size(made) == size


def test_date_labels() -> None:
    assert date_labels(TODAY, TODAY, "en") == ["Today, 15 Dec", "Today"]
    assert date_labels(THURSDAY, TODAY, "en") == [
        "Thursday, 17 Dec",
        "Thu, 17 Dec",
        "Thu",
    ]
    assert date_labels(THURSDAY, TODAY, "pl")[0] == "Czwartek, 17 gru"


def test_first_fitting() -> None:
    font = fonts.text_font(19, bold=True)
    texts = date_labels(THURSDAY, TODAY, "en")
    widths = [round(font.getlength(text)) + 1 for text in texts]

    assert first_fitting(texts, font, widths[0]) == "Thursday, 17 Dec"
    assert first_fitting(texts, font, widths[1]) == "Thu, 17 Dec"
    assert first_fitting(texts, font, widths[2]) == "Thu"
    assert first_fitting(texts, font, 20).endswith("…")


# ----------------------------------------------------------------- fitting

DAYS = [
    Day(TODAY, [Row("", "Birthday"), Row("17:00", "Swimming")]),
    Day(THURSDAY, [Row("8:00", "Car service")]),
]
ITEMS: list[Item] = [
    Header(TODAY),
    Row("", "Birthday"),
    Row("17:00", "Swimming"),
    Header(THURSDAY),
    Row("8:00", "Car service"),
]


def test_items_of() -> None:
    assert items_of(DAYS) == ITEMS
    assert items_of([Day(TODAY)]) == [Header(TODAY), Empty()]


@pytest.mark.parametrize(
    ("capacity", "kept"),
    [
        (5, ITEMS),
        (9, ITEMS),
        (4, [*ITEMS[:3], More(1)]),
        (3, [*ITEMS[:2], More(2)]),
        (1, [More(3)]),
        (0, []),
    ],
)
def test_fitting(capacity: int, kept: list[Item]) -> None:
    assert fitting(ITEMS, capacity) == kept


def test_no_header_without_its_events() -> None:
    items = [*ITEMS, Row("9:00", "Gym")]

    assert fitting(items, 5) == [*ITEMS[:3], More(2)]


# ----------------------------------------------------------------- drawing


@pytest.fixture
def lines(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The texts drawn by ``_line`` (all but today's header)."""
    drawn: list[str] = []
    original = CalendarPainter._line

    def record(
        self: CalendarPainter,
        box: tuple[int, int, int, int],
        text: str,
        **options: object,
    ) -> None:
        drawn.append(text)
        original(self, box, text, **options)  # type: ignore[arg-type]

    monkeypatch.setattr(CalendarPainter, "_line", record)
    return drawn


def test_small_shows_today(lines: list[str]) -> None:
    CalendarPainter(tile(TileSize.SMALL, 160, 160), TODAY, EN).draw(DAYS)

    assert lines == ["Birthday", "17:00", "Swimming"]


def test_wide_shows_today_and_tomorrow(lines: list[str]) -> None:
    CalendarPainter(tile(TileSize.WIDE, 320, 160), TODAY, EN).draw(DAYS)

    # the header without the date: it fits
    assert lines == ["Birthday", "17:00", "Swimming", "Tomorrow", "No events"]


def test_large_shows_the_agenda(lines: list[str]) -> None:
    CalendarPainter(tile(TileSize.LARGE, 320, 320), TODAY, EN).draw(DAYS)

    assert lines == [
        "Birthday",
        "17:00",
        "Swimming",
        "Thursday, 17 Dec",
        "8:00",
        "Car service",
    ]


def test_what_does_not_fit(lines: list[str]) -> None:
    rows = [Row("", "Birthday"), Row("17:00", "Swimming"), Row("19:00", "Dinner")]

    CalendarPainter(tile(TileSize.SMALL, 160, 80), TODAY, EN).draw([Day(TODAY, rows)])

    assert lines == ["Birthday", "+2 more"]


def test_row_strip_shows_days_side_by_side(lines: list[str]) -> None:
    painter = CalendarPainter(tile(TileSize.STRIP, 800, 160, Edge.BOTTOM), TODAY, EN)

    painter.draw(DAYS)

    assert lines == [
        "Birthday",
        "17:00",
        "Swimming",
        "Thursday, 17 Dec",
        "8:00",
        "Car service",
    ]


def test_narrow_row_strip_shows_one_day(lines: list[str]) -> None:
    painter = CalendarPainter(tile(TileSize.STRIP, 250, 160, Edge.TOP), TODAY, EN)

    painter.draw(DAYS)

    assert lines == ["Birthday", "17:00", "Swimming"]


def test_cells_show_a_day_in_each_column(lines: list[str]) -> None:
    made = tile(TileSize.CELLS, 480, 320, cells=(3, 2))

    CalendarPainter(made, TODAY, EN).draw(DAYS)

    assert lines == [
        "Birthday",
        "17:00",
        "Swimming",
        "Thursday, 17 Dec",
        "8:00",
        "Car service",
    ]


def test_one_column_of_cells_is_the_agenda(lines: list[str]) -> None:
    made = tile(TileSize.CELLS, 160, 480, cells=(1, 3))

    CalendarPainter(made, TODAY, EN).draw(DAYS)

    # the agenda day after day, the headers as short as the column needs
    assert lines == [
        "Birthday",
        "17:00",
        "Swimming",
        "Thu, 17 Dec",
        "8:00",
        "Car service",
    ]


def test_column_strip_shows_the_agenda(lines: list[str]) -> None:
    painter = CalendarPainter(tile(TileSize.STRIP, 160, 480, Edge.RIGHT), TODAY, EN)

    painter.draw(DAYS)

    assert lines[-1] == "Car service"


def test_untitled_event_and_note(lines: list[str]) -> None:
    days = [Day(TODAY, [Row("9:00", ""), Row("", "")])]

    CalendarPainter(tile(TileSize.LARGE, 320, 320), TODAY, EN).draw(
        days, "as of 15 Dec 7:30"
    )

    assert lines == ["as of 15 Dec 7:30", "9:00", "(No title)", "(No title)"]


@pytest.mark.parametrize(
    ("theme", "bar", "text"),
    [
        (ThemeName.LIGHT, BLACK, WHITE),
        (ThemeName.DARK, WHITE, BLACK),
        (ThemeName.CLEAR, WHITE, BLACK),
    ],
)
def test_today_is_inverted(
    theme: ThemeName, bar: tuple[int, int, int], text: tuple[int, int, int]
) -> None:
    made = tile(TileSize.LARGE, 320, 320, theme=theme)
    painter = CalendarPainter(made, TODAY, EN)

    painter.draw([Day(TODAY)])

    left, top, right, _ = painter.paint.inner
    header = made.image.crop((left, top, right, top + painter.step))
    colors = {color for _, color in header.getcolors(4096) or []}
    assert bar in colors
    assert text in colors
    # the end of the bar: no text there
    assert header.getpixel((header.width - 2, 1)) == bar
