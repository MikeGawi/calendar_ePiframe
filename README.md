<img src="https://github.com/MikeGawi/calendar_ePiframe/blob/master/assets/calendar.png" width="800">

# Calendar_ePiframe

<img src="https://raw.githubusercontent.com/MikeGawi/calendar_ePiframe/badges/tests.svg" alt="tests"> <img src="https://raw.githubusercontent.com/MikeGawi/calendar_ePiframe/badges/coverage.svg" alt="coverage"> <img src="https://raw.githubusercontent.com/MikeGawi/calendar_ePiframe/badges/ruff.svg" alt="ruff"> <img src="https://raw.githubusercontent.com/MikeGawi/calendar_ePiframe/badges/mypy.svg" alt="mypy"> <img src="https://raw.githubusercontent.com/MikeGawi/calendar_ePiframe/badges/epiframe.svg" alt="ePiframe">

Shows the next events of Google Calendars in a tile on [ePiframe](https://github.com/MikeGawi/ePiframe).

This plugin has been created with the [ePiframe_plugin](https://github.com/MikeGawi/ePiframe_plugin) template.

## Requirements

* [ePiframe](https://github.com/MikeGawi/ePiframe) 2.6 or newer (tiles of any cells; 2.4 and 2.5: the plugin's
  earlier version). An older ePiframe doesn't
  load the plugin and says so in the log and on the *Plugins* page.
* A Google Cloud service account key with the Google Calendar API on: the key of the ePiframe
  [Google Drive Source](https://github.com/MikeGawi/ePiframe/blob/master/INSTALL.md#google-drive-source) can be used.
  Nothing else to install.

## How it works

* The events are drawn in a **tile** on the photo; its size and place are set on the *Tiles* page of the WebUI
  (*Plugins → Tiles*):
  * *small*: today;
  * *wide*: today and tomorrow side by side;
  * *large*: the agenda, day after day;
  * *strip*: a whole edge, the photo fits into the rest; at the left or right the agenda, at the top or bottom the
    days side by side;
  * *cells*: any rectangle of cells (e.g. 3x2): one column is the agenda, more columns show as many days side by
    side, each with as many events as the rows allow.
* Today comes first (inverted), then only the days with events. All-day events are at the top of their day, without
  a time; events that have ended are hidden. What doesn't fit ends with "+3 more".
* The look follows the tile theme of ePiframe (light, dark, clear on the photo) in the colors of the display; the
  names of days and months follow `[General] language` of ePiframe (en, pl, de, fr, es, it, nl, pt, cs).
* The calendars are read at every photo change (`refresh_minutes=0`, the default; not more often than once a minute)
  and at midnight. With `refresh_minutes` of 5 or more they are read so often instead, and a change (a new event, one
  that has ended, a new day) is put on the photo without a new photo, within the working hours, not more often than
  `overlay_interval` of ePiframe; a small change on a black and white Waveshare panel gets a partial refresh.
* Without the internet (or when any calendar can't be read) the last events are shown, with "as of 15 Dec 18:00"
  once they are older than two refreshes (at every photo change: when the last reading failed). The problem is shown at once on the *Diagnostics* page of the WebUI, in
  `epiframe doctor` and in the problem entity of Home Assistant, and comes to the Telegram chat of `notify_chat_id`
  when it has lasted an hour.
* *Tools → Refresh Calendar* in the WebUI (also `/calendar` in the Telegram bot and `/api/action=calendar`) reads
  the calendars at once and shows them: an error says what is wrong.

**_NOTE_** - the photo with the calendar is also seen in the WebUI thumbnail, Home Assistant and Telegram. Only the
events of the next `horizon_days` are read: the titles and the times.

## Google setup

1. In the [Google Cloud console](https://console.cloud.google.com/), in the project of the service account (the one
   of Google Drive, or a new one with a service account and a JSON key, as in
   [Google Drive Source](https://github.com/MikeGawi/ePiframe/blob/master/INSTALL.md#google-drive-source) steps 1-3),
   enable the **Google Calendar API**.
2. In [Google Calendar](https://calendar.google.com/) open *Settings and sharing* of the calendar:
   * *Share with specific people → Add people*: the e-mail of the service account (`...@<project>.iam.gserviceaccount.com`,
     `client_email` in the key file) with **See all event details**;
   * *Integrate calendar → Calendar ID*: copy it to `calendar_id` (your main calendar: your Gmail address).
3. Leave `key_file` empty to use the key of Google Drive (`drive_key_file` of ePiframe), or give the path of another
   key file (DEB package: e.g. in `/var/lib/epiframe`, readable by the `epiframe` user).
   The key of a service account has `"type": "service_account"` and `client_email`; an OAuth client file
   (`credentials.json` with `installed` or `web`, as for apps that sign in in a browser) doesn't work here.

More calendars, also of other Google accounts (yours, of the family, a shared one): share each of them with the
same service account and give their IDs in `calendar_id`, separated with commas. Their events are shown together, an
event that is in two calendars (an invitation) once. A calendar shared with a service account isn't in its calendar
list: that is why the IDs are needed.

## Installation

On ePiframe 2.4 or newer: *Plugins - Install* in the WebUI, then restart the service (*Tools - Restart Service*).

By hand, on working ePiframe:

* Clone to ePiframe plugins path:
	```
	cd <ePiframe path>/plugins
	git clone https://github.com/MikeGawi/calendar_ePiframe calendar_ePiframe
	```

OR

* Download and extract:
	```
	cd <ePiframe path>/plugins
	wget -q https://github.com/MikeGawi/calendar_ePiframe/archive/master.zip -O calendar_ePiframe.zip
	unzip calendar_ePiframe.zip
	mv calendar_ePiframe-master calendar_ePiframe
	rm calendar_ePiframe.zip
	```

With the ePiframe DEB package the plugins folder is */var/lib/epiframe/plugins* (owned by the `epiframe` user:
`cd /var/lib/epiframe/plugins` and `sudo -u epiframe git clone ...`).

The plugin folder name must stay a valid Python name (letters, digits, `_`), e.g. `calendar_ePiframe`: ePiframe
skips plugins in folders with dashes or dots.

## Configuration

* Configure with the file [*config.cfg*](https://github.com/MikeGawi/calendar_ePiframe/blob/master/config.cfg) inside
  *ePiframe_path/plugins/calendar_ePiframe*

OR

* In ePiframe WebUI (if enabled) under *Plugins - Calendar*

| Entry | Default | |
|-------|---------|---|
| `is_enabled` | `0` | Turn the plugin on |
| `calendar_id` | | The Calendar IDs, separated with commas (see Google setup) |
| `key_file` | empty | The service account key; empty: the key of Google Drive |
| `horizon_days` | `14` | How many days ahead, from today (1-60) |
| `max_events` | `20` | The most events read, of all the calendars; the tile shows as many as fit (1-250) |
| `refresh_minutes` | `0` | `0`: the calendars are read at every photo change; else every this many minutes, at least 5 (also at midnight) |

Check the configuration with `epiframe check-config`, restart the ePiframe service (*Tools - Restart Service* in the
WebUI or `sudo systemctl restart ePiframe`) and place the tile on the *Tiles* page.

## Development

The tests run in the ePiframe environment (a checkout of ePiframe 2.4 or newer, set up with `uv sync`; the test
fixtures are in `epiframe.plugins.testing`):

```
cd <ePiframe checkout>/plugins
git clone https://github.com/MikeGawi/calendar_ePiframe calendar_ePiframe
cd calendar_ePiframe
uv run --project ../.. ruff check . && uv run --project ../.. ruff format --check .
uv run --project ../.. pytest --cov
(cd .. && uv run --project .. mypy --config-file calendar_ePiframe/pyproject.toml -p calendar_ePiframe)
```

The [workflow](.github/workflows/plugin.yml) runs the same on every push and pull request (the shared workflow of
[ePiframe_plugin](https://github.com/MikeGawi/ePiframe_plugin/blob/master/docs/SETUP.md#ci-and-badges)) and keeps
the badges up to date.

## License

[LGPL-2.1](LICENSE). The fonts and the drawing come from ePiframe.
