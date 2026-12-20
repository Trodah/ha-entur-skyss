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

The integration is a minimal single-platform (sensor) component built on a `DataUpdateCoordinator`:

- `__init__.py` — creates the coordinator (stored in `entry.runtime_data`), sets up and tears down config entries, forwards to the `sensor` platform; registers an update listener that reloads the entry when options change
- `config_flow.py` — UI-driven setup; validates the stop/quay ID against the Entur API before creating the entry. Also provides `EnturSkyssOptionsFlow`, which lets the user edit display name and max departures after setup without deleting the entry (the stop/quay ID itself is fixed at creation and not editable via options, since it's tied to the entry's `unique_id`)
- `api.py` — `async_fetch_stop` sends all API requests (used by both config flow and coordinator). Raises `EnturApiError` on any failure; returns `None` only when the ID does not exist
- `coordinator.py` — fetches departures every 45 seconds per Entur's recommendation. Keeps earlier departures (with recalculated minutes) during short outages and fails on the `MAX_FAILED_UPDATES`-th failure in a row, which makes the sensor unavailable
- `sensor.py` — `EnturSkyssSensor` exposes the coordinator data. The format of the `departures` attribute is used by the companion card `entur-skyss-card`, so do not change it
- `stop_name`/`max_departures` are read from `entry.options` first, falling back to `entry.data`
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

Home Assistant only loads custom integration strings from `translations/`: `nb.json` (Norwegian) and `en.json` (English). `strings.json` is a copy of `nb.json`. All three must be updated when adding new config fields or error codes.
