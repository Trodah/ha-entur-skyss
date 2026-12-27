# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A Home Assistant custom component that fetches real-time departures from the Entur Journey Planner v3 GraphQL API and exposes them as sensor entities. Targeted at Norwegian public transport (Skyss/Entur), published on GitHub and submitted to HACS default.

## Validation

Run the unit tests with `python3 -m unittest discover -s tests` (standard library only; Home Assistant and aiohttp are stubbed). There is no build step. GitHub Actions runs them on push/PR, along with:

- **hassfest** — checks HA integration manifest and structure
- **HACS validate** — checks HACS compatibility

To test locally, copy `custom_components/ha_entur_skyss/` into the `custom_components/` folder of a running Home Assistant instance and restart.

## Architecture

The integration is a single-platform (sensor) component built on `DataUpdateCoordinator`, with two entry types (`data["type"]`: `departures` — also assumed when missing, for entries made before 1.2.0 — or `trip`):

- `__init__.py` — creates the coordinator for the entry type (`EnturSkyssCoordinator` or `TripCoordinator`, stored in `entry.runtime_data`), sets up and tears down config entries, forwards to the `sensor` platform; registers an update listener that reloads the entry when options change
- `config_flow.py` — UI-driven setup; departure boards go `departures` (search by name, or paste a stop/quay ID) → `departures_pick` (only when several stops match) → `departures_settings` (direction/platform, name, number of departures). If only the platform lookup fails, a warning is logged and setup goes on without the direction choice. Also provides `EnturSkyssOptionsFlow`, which lets the user edit display name and max departures after setup without deleting the entry (the stop/quay ID itself is fixed at creation and not editable via options, since it's tied to the entry's `unique_id`)
- `api.py` — sends all API requests: `async_fetch_stop` (stop/quay fields), `async_fetch_platforms` (platforms of a stop with destinations, for the direction choice; platforms sharing a code get the first destination and, if needed, the quay number in the name), `async_fetch_trips` (trip query) and `async_search_stops` (geocoder name search). All raise `EnturApiError` on any failure; `async_fetch_stop` returns `None` only when the ID does not exist
- `coordinator.py` — `EnturSkyssCoordinator` fetches departures every 45 seconds per Entur's recommendation. Keeps earlier departures (with recalculated minutes) during short outages and fails on the `MAX_FAILED_UPDATES`-th failure in a row, which makes the sensor unavailable. `TripCoordinator` polls trips every 2 min and makes one extra search after the last trip when the list ends today (to know if it is the day's last; if only that search fails, the trips are kept without a `last_today` claim)
- `sensor.py` — `EnturSkyssSensor` and `TripSensor` expose the coordinator data. The format of the `departures` attribute is used by the companion card `entur-skyss-card`, so do not change it. The `trips` attribute is excluded from the recorder
- `trip.py` — trip (A → B) logic with no HA imports: the GraphQL query and `parse_trips()` (dedupe, critical leg, transfer margins, long wait, ticket, last trip today). Test it against the live API without HA by loading the file with importlib and posting `TRIP_QUERY`
- Trip entries: config flow is a menu (`user`) → `trip` (name search via the Entur geocoder) → `trip_pick` (select stops + thresholds)
- Settings are read from `entry.options` first, falling back to `entry.data`
- `const.py` — all constants including API URL, client name, and config keys

## Stop ID types

The integration distinguishes between two query shapes based on the ID:

| Prefix | GraphQL query | Returns |
|--------|--------------|---------|
| `NSR:StopPlace:` | `stopPlace(id: ...)` | All departures across all quays at a stop |
| `NSR:Quay:` / `SKY:Quay:` | `quay(id: ...)` | Departures from one specific platform/direction |

Detection is via `":Quay:" in stop_id`. This logic lives in `api.py`.

## API details

- Endpoint: `https://api.entur.io/journey-planner/v3/graphql` (no auth required)
- Required header: `ET-Client-Name: privatperson-ha-entur-skyss`
- Queries use inline GraphQL strings (not a library); see `api.py` and `coordinator.py`

## Translations

Home Assistant only loads custom integration strings from `translations/`: `nb.json` (Norwegian) and `en.json` (English). `strings.json` is a copy of `nb.json`. All three must be updated when adding config fields, menu options or error codes.
