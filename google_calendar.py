"""Google Calendar API v3 with a service account key (read only).

The calendar is shared with the e-mail of the service account ("See all event
details"); such a calendar isn't in the account's calendar list, so it is
read by its ID (*Settings and sharing -> Integrate calendar -> Calendar ID*).
Plain REST with ePiframe's plugin helpers: the key of Google Drive by default
(``epiframe.plugins.google``), time limits and retries
(``epiframe.plugins.network``); the recurring events come as single events, in
the order of their start.
"""

from datetime import date, datetime
from typing import Any
from urllib.parse import quote

import requests

from epiframe.plugins.google import GoogleKeyError, service_account
from epiframe.plugins.network import HttpError, NetworkError, Request, get_json

from .agenda import Event

API_URL = "https://www.googleapis.com/calendar/v3/calendars/{}/events"
SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]
FIELDS = "items(status,summary,start,end)"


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
            account = service_account(key_file, SCOPES)
        except GoogleKeyError as error:
            raise CalendarError(str(error)) from error
        return cls(account.session, account.email)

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
            data, _etag = get_json(self.session, Request(url, params))
        except HttpError as error:
            raise CalendarError(self._reason(error, calendar_id)) from error
        except NetworkError as error:
            raise CalendarError(f"Google Calendar: {error}") from error
        items = data.get("items", []) if isinstance(data, dict) else []
        return [event_of(item) for item in items if item.get("status") != "cancelled"]

    def _reason(self, error: HttpError, calendar_id: str) -> str:
        share = f"share it with {self.account} (See all event details)"
        if error.status == 404:
            return f"Calendar {calendar_id} not found: {share}"
        if error.status == 403:
            return (
                "No access: turn on the Google Calendar API in the Cloud project of"
                f" the key and {share}"
            )
        return f"Google Calendar: {error}"


def event_of(item: dict[str, Any]) -> Event:
    """The event of an item of ``events.list``."""
    return Event(
        str(item.get("summary", "")), _moment(item["start"]), _moment(item["end"])
    )


def _moment(value: dict[str, str]) -> date | datetime:
    if "dateTime" in value:
        return datetime.fromisoformat(value["dateTime"])
    return date.fromisoformat(value["date"])
