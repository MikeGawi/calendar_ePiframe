import json
from datetime import date, datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
import requests
import requests_mock
from google.oauth2 import service_account

from calendar_ePiframe.agenda import Event
from calendar_ePiframe.google_calendar import (
    API_URL,
    SCOPES,
    CalendarClient,
    CalendarError,
    event_of,
)

CALENDAR = "family#holiday@group.calendar.google.com"
URL = API_URL.format("family%23holiday%40group.calendar.google.com")
START = datetime(2026, 12, 15).astimezone()
END = datetime(2026, 12, 29).astimezone()
ACCOUNT = "frame@project.iam.gserviceaccount.com"


@pytest.fixture
def client() -> CalendarClient:
    return CalendarClient(requests.Session(), ACCOUNT)


@pytest.fixture
def api() -> Any:
    with requests_mock.Mocker() as mock:
        yield mock


def test_events(client: CalendarClient, api: Any) -> None:
    api.get(
        URL,
        json={
            "items": [
                {
                    "summary": "Dentist",
                    "start": {"dateTime": "2026-12-15T09:00:00+01:00"},
                    "end": {"dateTime": "2026-12-15T10:00:00+01:00"},
                },
                {
                    "status": "cancelled",
                    "start": {"date": "2026-12-16"},
                    "end": {"date": "2026-12-17"},
                },
                {"start": {"date": "2026-12-16"}, "end": {"date": "2026-12-17"}},
            ]
        },
    )

    events = client.events(CALENDAR, START, END, 20)

    assert events == [
        Event(
            "Dentist",
            datetime.fromisoformat("2026-12-15T09:00:00+01:00"),
            datetime.fromisoformat("2026-12-15T10:00:00+01:00"),
        ),
        Event("", date(2026, 12, 16), date(2026, 12, 17)),
    ]
    assert api.last_request.timeout == 30
    query = api.last_request.qs
    assert query["timemin"] == [START.isoformat().lower()]
    assert query["timemax"] == [END.isoformat().lower()]
    assert query["singleevents"] == ["true"]
    assert query["orderby"] == ["starttime"]
    assert query["maxresults"] == ["20"]


def test_no_events(client: CalendarClient, api: Any) -> None:
    api.get(URL, json={})

    assert client.events(CALENDAR, START, END, 20) == []


@pytest.mark.parametrize(
    ("status", "message"),
    [
        (404, f"Calendar {CALENDAR} not found: share it with {ACCOUNT}"),
        (403, "No access: turn on the Google Calendar API"),
        (500, f"Google Calendar: {URL} answered 500: oops"),
    ],
)
def test_errors(client: CalendarClient, api: Any, status: int, message: str) -> None:
    api.get(URL, status_code=status, text="oops")

    with pytest.raises(CalendarError, match=message):
        client.events(CALENDAR, START, END, 20)


def test_no_connection(client: CalendarClient, api: Any) -> None:
    api.get(URL, exc=requests.ConnectionError("no network"))

    with pytest.raises(CalendarError, match="Google Calendar: No connection"):
        client.events(CALENDAR, START, END, 20)


def test_event_of_an_all_day_item() -> None:
    item = {
        "summary": "Trip",
        "start": {"date": "2026-12-16"},
        "end": {"date": "2026-12-18"},
    }

    assert event_of(item) == Event("Trip", date(2026, 12, 16), date(2026, 12, 18))


# ----------------------------------------------------------------------- key


def test_from_key_file(monkeypatch: pytest.MonkeyPatch) -> None:
    credentials = MagicMock(service_account_email=ACCOUNT)
    read = MagicMock(return_value=credentials)
    monkeypatch.setattr(service_account.Credentials, "from_service_account_file", read)

    client = CalendarClient.from_key_file("drive_key.json")

    read.assert_called_once_with("drive_key.json", scopes=SCOPES)
    assert client.account == ACCOUNT
    assert client.session.credentials is credentials  # type: ignore[attr-defined]
    assert str(client.session.headers["User-Agent"]).startswith("ePiframe/")


@pytest.mark.parametrize("content", [None, "{}", "[]", "not json"])
def test_broken_key_file(tmp_path: Path, content: str | None) -> None:
    key = tmp_path / "key.json"
    if content is not None:
        key.write_text(content)

    with pytest.raises(CalendarError, match=f"Can't read the key file {key}"):
        CalendarClient.from_key_file(str(key))


@pytest.mark.parametrize("kind", ["installed", "web"])
def test_oauth_client_file(tmp_path: Path, kind: str) -> None:
    key = tmp_path / "credentials.json"
    key.write_text(json.dumps({kind: {"client_id": "1", "client_secret": "2"}}))

    with pytest.raises(CalendarError, match="it is an OAuth client") as error:
        CalendarClient.from_key_file(str(key))

    assert "Service accounts -> Keys" in str(error.value)
