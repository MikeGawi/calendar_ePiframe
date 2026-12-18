import logging
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PIL import Image

from calendar_ePiframe import _plugin
from calendar_ePiframe._plugin import CACHE_FILE, Plugin
from calendar_ePiframe.agenda import Cache, Event
from calendar_ePiframe.google_calendar import CalendarClient, CalendarError
from epiframe.config.property import ConfigError
from epiframe.plugins.base import PluginContext
from epiframe.plugins.problems import ProblemStore
from epiframe.plugins.schedule import Schedule
from epiframe.plugins.testing import MakePlugin, MakeTile, check_plugin
from epiframe.tiles.model import Tile, TileSize

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 15, 10, 30).astimezone()
MIDNIGHT = datetime(2026, 12, 15).astimezone()
EVENTS = [Event("Swimming", NOW + timedelta(hours=6), NOW + timedelta(hours=7))]


class GlobalConfig:
    def __init__(self) -> None:
        self.values = {"drive_key_file": "drive_key.json", "language": "en"}

    def get(self, name: str) -> str:
        return self.values[name]

    def getint(self, name: str) -> int:
        return int(self.values[name])


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    folder = tmp_path / "calendar_ePiframe"
    shutil.copytree(ROOT / "default", folder / "default")
    config = (ROOT / "default" / "config.default").read_text()
    config = config.replace("is_enabled=0", "is_enabled=1")
    config = config.replace("calendar_id=", "calendar_id=family@example.com")
    (folder / "config.cfg").write_text(config)
    return folder


@pytest.fixture
def now(monkeypatch: pytest.MonkeyPatch) -> list[datetime]:
    """The time of the plugin (change the item to move it)."""
    moment = [NOW]
    monkeypatch.setattr(_plugin, "_now", lambda: moment[0])
    return moment


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    mock = MagicMock()
    mock.events.return_value = EVENTS
    read = MagicMock(return_value=mock)
    monkeypatch.setattr(CalendarClient, "from_key_file", read)
    mock.read = read
    return mock


@pytest.fixture
def plugin(folder: Path, now: list[datetime]) -> Plugin:
    context = PluginContext(folder, logging.getLogger("test.calendar"), GlobalConfig())
    return Plugin(context)


def test_plugin_checks(make_plugin: MakePlugin, make_tile: MakeTile) -> None:
    """The checks of ePiframe for every plugin: every tile size in every theme."""
    check_plugin(make_plugin(calendar_id="family@example.com"), make_tile)


def test_metadata(plugin: Plugin) -> None:
    assert plugin.requires == "2.4"
    assert plugin.tile_sizes() == list(TileSize)
    hooks = ["schedule", "refresh", "tile_sizes", "draw_tile", "add_action"]
    assert all(plugin.implements(hook) for hook in hooks)
    assert not plugin.implements("postprocess_photo")


def test_config_file_is_the_default() -> None:
    assert (ROOT / "config.cfg").read_text() == (
        ROOT / "default/config.default"
    ).read_text()


def test_settings_are_valid(plugin: Plugin) -> None:
    assert plugin.config.check() == []  # raises on an error


def test_key_file(plugin: Plugin, folder: Path) -> None:
    assert plugin.key_file == "drive_key.json"  # the key of Google Drive

    config = (folder / "config.cfg").read_text()
    (folder / "config.cfg").write_text(config.replace("key_file=", "key_file=own.json"))
    assert Plugin(plugin.context).key_file == "own.json"


def every(folder: Path, minutes: int) -> None:
    config = folder / "config.cfg"
    text = config.read_text().replace("refresh_minutes=0", f"refresh_minutes={minutes}")
    config.write_text(text)


def test_schedule(plugin: Plugin, folder: Path) -> None:
    assert plugin.schedule() == Schedule(at=("0:00",))  # at every photo change

    every(folder, 30)
    plugin = Plugin(plugin.context)
    assert plugin.schedule() == Schedule(every=timedelta(minutes=30), at=("0:00",))


@pytest.mark.parametrize("minutes", [0, 5])
def test_refresh_minutes(plugin: Plugin, folder: Path, minutes: int) -> None:
    every(folder, minutes)
    assert Plugin(plugin.context).config.check() == []


def test_too_short_refresh(plugin: Plugin, folder: Path) -> None:
    every(folder, 4)
    with pytest.raises(ConfigError, match="or at least 5"):
        Plugin(plugin.context).config.check()


def test_update(plugin: Plugin, client: MagicMock, folder: Path) -> None:
    assert plugin.update(NOW) == EVENTS

    client.read.assert_called_once_with("drive_key.json")
    client.events.assert_called_once_with(
        "family@example.com", MIDNIGHT, MIDNIGHT + timedelta(days=14), 20
    )
    assert Cache(folder / CACHE_FILE).read() == (NOW, EVENTS)


def test_several_calendars(
    plugin: Plugin, client: MagicMock, folder: Path, now: list[datetime]
) -> None:
    config = folder / "config.cfg"
    text = config.read_text().replace(
        "calendar_id=family@example.com",
        "calendar_id=family@example.com, work@example.com,",
    )
    config.write_text(text)
    plugin = Plugin(PluginContext(folder, plugin.logger, GlobalConfig()))
    trip = Event("Trip", date(2026, 12, 15), date(2026, 12, 17))
    client.events.side_effect = [EVENTS, [trip, *EVENTS]]

    assert plugin.calendar_ids == ["family@example.com", "work@example.com"]
    assert plugin.config.check() == []
    assert plugin.update(now[0]) == [trip, *EVENTS]
    assert [call.args[0] for call in client.events.call_args_list] == [
        "family@example.com",
        "work@example.com",
    ]


# ------------------------------------------------------------------ refresh


def test_new_events_change_the_picture(plugin: Plugin, client: MagicMock) -> None:
    assert plugin.refresh(MagicMock()) is True
    assert plugin.refresh(MagicMock()) is False  # the same events


def test_service_start_with_the_same_events(
    plugin: Plugin, client: MagicMock, folder: Path
) -> None:
    every(folder, 30)
    plugin = Plugin(plugin.context)
    Cache(folder / CACHE_FILE).save(NOW - timedelta(minutes=30), EVENTS)

    assert plugin.refresh(MagicMock()) is False


def test_ended_event_changes_the_picture(
    plugin: Plugin, client: MagicMock, now: list[datetime]
) -> None:
    plugin.refresh(MagicMock())
    now[0] = NOW + timedelta(hours=7)

    assert plugin.refresh(MagicMock()) is True


def test_calendar_that_cant_be_read(
    plugin: Plugin,
    client: MagicMock,
    now: list[datetime],
    folder: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    every(folder, 30)
    plugin = Plugin(plugin.context)
    plugin.refresh(MagicMock())
    client.events.side_effect = CalendarError("Calendar not found")

    # the last events are shown, the problem is reported
    assert plugin.refresh(MagicMock()) is False
    assert "Can't read the calendars: Calendar not found" in caplog.messages
    assert ProblemStore().problems()["calendar_ePiframe"].problem == (
        "Can't read the calendars: Calendar not found"
    )

    # after two refreshes they are shown "as of"
    now[0] = NOW + timedelta(minutes=61)
    assert plugin.refresh(MagicMock()) is True
    assert plugin._picture(now[0])[1] == "as of 15 Dec 10:30"

    # read again: the problem ends
    client.events.side_effect = None
    plugin.refresh(MagicMock())
    assert ProblemStore().problems() == {}


# --------------------------------------------------------------------- tile


@pytest.mark.parametrize("cached", [True, False])
def test_draw_tile(plugin: Plugin, folder: Path, cached: bool) -> None:
    every(folder, 30)
    plugin = Plugin(plugin.context)
    if cached:
        Cache(folder / CACHE_FILE).save(NOW - timedelta(hours=3), EVENTS)
    image = Image.new("RGB", (320, 320), "white")

    plugin.draw_tile(Tile(image, TileSize.LARGE, None, None))

    assert image.getcolors() != [(320 * 320, (255, 255, 255))]


def draw(plugin: Plugin) -> None:
    plugin.draw_tile(
        Tile(Image.new("RGB", (320, 320), "white"), TileSize.LARGE, None, None)
    )


def test_tile_reads_at_every_photo_change(
    plugin: Plugin, client: MagicMock, folder: Path, now: list[datetime]
) -> None:
    draw(plugin)  # nothing kept yet
    now[0] = NOW + timedelta(seconds=59)
    draw(plugin)  # read a moment ago (the overlays of the same photo)
    assert client.events.call_count == 1

    now[0] = NOW + timedelta(minutes=1)
    draw(plugin)
    assert client.events.call_count == 2
    assert Cache(folder / CACHE_FILE).read() == (now[0], EVENTS)


def test_tile_that_cant_read(
    plugin: Plugin,
    client: MagicMock,
    now: list[datetime],
    caplog: pytest.LogCaptureFixture,
) -> None:
    draw(plugin)
    client.events.side_effect = CalendarError("Calendar not found")
    now[0] = NOW + timedelta(minutes=1)
    assert plugin._picture(now[0])[1] is None

    draw(plugin)  # the last events are drawn
    assert "Can't read the calendars: Calendar not found" in caplog.messages
    now[0] = NOW + timedelta(minutes=3)
    assert plugin._picture(now[0])[1] == "as of 15 Dec 10:30"


# ------------------------------------------------------------------- action


def test_action(plugin: Plugin, client: MagicMock, folder: Path) -> None:
    frame = MagicMock()
    [action] = plugin.add_action(frame)

    action.run()

    assert action.id == "calendar"
    assert Cache(folder / CACHE_FILE).read()[1] == EVENTS
    frame.overlays.assert_called_once_with()


def test_action_error(plugin: Plugin, client: MagicMock) -> None:
    frame = MagicMock()
    client.events.side_effect = CalendarError("Calendar not found")
    [action] = plugin.add_action(frame)

    with pytest.raises(CalendarError):
        action.run()

    frame.overlays.assert_not_called()


def test_now() -> None:
    assert _plugin._now().tzinfo is not None
    assert NOW.date() == date(2026, 12, 15)
