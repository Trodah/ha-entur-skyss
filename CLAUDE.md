# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A Home Assistant custom component that fetches real-time departures from the Entur Journey Planner v3 GraphQL API and exposes them as sensor entities. Targeted at Norwegian public transport (Skyss/Entur), published on GitHub and submitted to HACS default.

## Validation

There are no local build or test commands. Correctness is validated via GitHub Actions on push/PR:

- **hassfest** — checks HA integration manifest and structure
- **HACS validate** — checks HACS compatibility

To test locally, copy `custom_components/ha_entur_skyss/` into the `custom_components/` folder of a running Home Assistant instance and restart.

## Architecture

The integration is a single-platform (sensor) component with two entry types (`data["type"]`: `departures` — also assumed when missing, for entries made before 1.1.0 — or `trip`):

- `__init__.py` — sets up and tears down config entries, forwards to the `sensor` platform; registers an update listener that reloads the entry when options change
- `config_flow.py` — UI-driven setup; validates the stop/quay ID against the Entur API before creating the entry. Also provides `EnturSkyssOptionsFlow`, which lets the user edit display name and max departures after setup without deleting the entry (the stop/quay ID itself is fixed at creation and not editable via options, since it's tied to the entry's `unique_id`)
- `sensor.py` — `EnturSkysSensor` fetches data directly in `async_update` (no DataUpdateCoordinator); runs every 45 seconds per Entur's recommendation. Reads `stop_name`/`max_departures` from `entry.options` first, falling back to `entry.data`
- `trip.py` — trip (A → B) logic with no HA imports: the GraphQL query and `parse_trips()` (dedupe, critical leg, transfer margins, long wait, ticket, last trip today). Test it against the live API without HA by loading the file with importlib and posting `TRIP_QUERY`
- Trip entries: config flow is a menu (`user`) → `trip` (name search via the Entur geocoder) → `trip_pick` (select stops + thresholds). `TripCoordinator` in `sensor.py` polls every 2 min and makes one extra search after the last trip when the list ends today (to know if it is the day's last). The `trips` attribute is excluded from the recorder
- `const.py` — all constants including API URL, client name, and config keys

## Stop ID types

The integration distinguishes between two query shapes based on the ID:

| Prefix | GraphQL query | Returns |
|--------|--------------|---------|
| `NSR:StopPlace:` | `stopPlace(id: ...)` | All departures across all quays at a stop |
| `NSR:Quay:` / `SKY:Quay:` | `quay(id: ...)` | Departures from one specific platform/direction |

Detection is via `":Quay:" in stop_id`. This logic exists in both `config_flow.py` and `sensor.py` — keep them in sync if changed.

## API details

- Endpoint: `https://api.entur.io/journey-planner/v3/graphql` (no auth required)
- Required header: `ET-Client-Name: privateperson-ha-entur-skyss`
- Queries use inline GraphQL strings (not a library); see `sensor.py` for the full query shapes

## Translations

UI strings: HA reads `translations/<lang>.json` (`nb.json` Norwegian, `en.json` English); `strings.json` mirrors `nb.json`. Update all three when adding config fields, menu options or error codes.
