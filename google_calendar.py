"""Google Calendar API v3 with a service account key (read only).

The calendar is shared with the e-mail of the service account ("See all event
details"); such a calendar isn't in the account's calendar list, so it is
read by its ID (*Settings and sharing -> Integrate calendar -> Calendar ID*).
Plain REST over google-auth (ePiframe's dependency for Google Drive): the
recurring events come as single events, in the order of their start.
"""

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests
from google.auth.transport.requests import AuthorizedSession
from google.oauth2 import service_account

from .agenda import Event

API_URL = "https://www.googleapis.com/calendar/v3/calendars/{}/events"
SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]
FIELDS = "items(status,summary,start,end)"
TIMEOUT = 30  # seconds
OAUTH_CLIENT = (
    "it is an OAuth client (credentials.json of a Desktop or Web app), not a"
    " service account key: create a key of a service account (IAM & Admin ->"
    " Service accounts -> Keys -> Add key -> JSON), e.g. the drive_key_file of"
    " ePiframe"
)


class CalendarError(Exception):
    """The events can't be read (says what to do)."""


class CalendarClient:
    """Reads the events of a calendar over an (authorized) ``requests`` session."""

    def __init__(self, session: requests.Session, account: str = "") -> None:
        self.session = session
        self.account = account  # the e-mail to share the calendar with

    @classmethod
    def from_key_file(cls, key_file: str) -> "CalendarClient":
        try:
            credentials = service_account.Credentials.from_service_account_file(  # type: ignore[no-untyped-call]
                key_file, scopes=SCOPES
            )
        except (OSError, ValueError, AttributeError) as error:  # [] or null too
            reason = OAUTH_CLIENT if oauth_client(key_file) else error
            raise CalendarError(
                f"Can't read the key file {key_file}: {reason}"
            ) from error
        return cls(
            AuthorizedSession(credentials),  # type: ignore[no-untyped-call]
            credentials.service_account_email,
        )

    def events(
        self, calendar_id: str, start: datetime, end: datetime, limit: int
    ) -> list[Event]:
        """At most ``limit`` events of ``calendar_id`` between ``start`` and
        ``end`` (aware), cancelled ones left out."""
        params = {
            "timeMin": start.isoformat(),
            "timeMax": end.isoformat(),
            "singleEvents": "true",
            "orderBy": "startTime",
            "maxResults": str(limit),
            "fields": FIELDS,
        }
        url = API_URL.format(quote(calendar_id, safe=""))
        try:
            response = self.session.get(url, params=params, timeout=TIMEOUT)
        except requests.RequestException as error:
            raise CalendarError(f"No connection to Google Calendar: {error}") from error
        self._check(response, calendar_id)
        items = response.json().get("items", [])
        return [event_of(item) for item in items if item.get("status") != "cancelled"]

    def _check(self, response: requests.Response, calendar_id: str) -> None:
        if response.ok:
            return
        share = f"share it with {self.account} (See all event details)"
        if response.status_code == 404:
            raise CalendarError(f"Calendar {calendar_id} not found: {share}")
        if response.status_code == 403:
            raise CalendarError(
                "No access: turn on the Google Calendar API in the Cloud project of"
                f" the key and {share}"
            )
        raise CalendarError(
            f"Google Calendar answered {response.status_code}: {response.text[:200]}"
        )


def oauth_client(key_file: str) -> bool:
    """Whether ``key_file`` is the JSON of an OAuth client (not usable here)."""
    try:
        content = json.loads(Path(key_file).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(content, dict) and bool({"installed", "web"} & content.keys())


def event_of(item: dict[str, Any]) -> Event:
    """The event of an item of ``events.list``."""
    return Event(
        str(item.get("summary", "")), _moment(item["start"]), _moment(item["end"])
    )


def _moment(value: dict[str, str]) -> date | datetime:
    if "dateTime" in value:
        return datetime.fromisoformat(value["dateTime"])
    return date.fromisoformat(value["date"])
