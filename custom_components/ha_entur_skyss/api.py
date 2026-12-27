"""Minimal client for the Entur Journey Planner and Geocoder APIs."""
from __future__ import annotations

from collections import Counter
from typing import Any

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import API_URL, CLIENT_NAME, GEOCODER_URL

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=15)
TRIP_REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)

# Each line and destination once, a week ahead, to tell platforms apart
PLATFORM_FIELDS = """
name
quays(filterByInUse: true) {
  id
  publicCode
  lines { publicCode }
  estimatedCalls(
    numberOfDepartures: 30
    timeRange: 604800
    numberOfDeparturesPerLineAndDestinationDisplay: 1
  ) { destinationDisplay { frontText } }
}
"""


class EnturApiError(Exception):
    """The Entur API could not be reached or gave an unusable response."""


async def async_query(
    hass: HomeAssistant,
    query: str,
    variables: dict[str, Any] | None = None,
    timeout: aiohttp.ClientTimeout = REQUEST_TIMEOUT,
) -> dict[str, Any]:
    """Post a GraphQL query and return the decoded response."""
    body: dict[str, Any] = {"query": query}
    if variables is not None:
        body["variables"] = variables

    try:
        async with async_get_clientsession(hass).post(
            API_URL,
            json=body,
            headers={"ET-Client-Name": CLIENT_NAME},
            timeout=timeout,
        ) as resp:
            if resp.status != 200:
                raise EnturApiError(f"HTTP status {resp.status}")
            payload = await resp.json()
    except TimeoutError as err:
        raise EnturApiError("Request timed out") from err
    except (aiohttp.ClientError, ValueError) as err:
        raise EnturApiError(f"Request failed: {err}") from err

    if not isinstance(payload, dict):
        raise EnturApiError("Response contained no data")
    return payload


async def async_fetch_stop(
    hass: HomeAssistant, stop_id: str, fields: str
) -> dict[str, Any] | None:
    """Fetch GraphQL fields for a stop or quay, or None if the ID does not exist."""
    data_key = "quay" if ":Quay:" in stop_id else "stopPlace"
    query = '{ %s(id: "%s") { %s } }' % (data_key, stop_id, fields)
    payload = await async_query(hass, query)

    # GraphQL reports errors with HTTP 200. An unknown ID is not an error:
    # it gives {"data": {"stopPlace": null}}.
    data = payload.get("data")
    if not isinstance(data, dict) or (payload.get("errors") and not data.get(data_key)):
        raise EnturApiError("Response contained no data")
    return data.get(data_key)


async def async_fetch_trips(
    hass: HomeAssistant, query: str, variables: dict[str, Any]
) -> dict[str, Any]:
    """Run a trip query; GraphQL errors count as failures."""
    payload = await async_query(hass, query, variables, TRIP_REQUEST_TIMEOUT)
    if payload.get("errors"):
        raise EnturApiError(payload["errors"][0].get("message", "GraphQL error"))
    return payload


async def async_search_stops(hass: HomeAssistant, text: str) -> list[dict[str, str]]:
    """Search stop places by name. Returns [{id, name, label}].

    A pasted NSR:StopPlace ID is accepted as is, after checking that it exists.
    """
    text = text.strip()
    if text.startswith("NSR:StopPlace:"):
        stop = await async_fetch_stop(hass, text, "name")
        if stop is None:
            return []
        name = stop.get("name") or text
        return [{"id": text, "name": name, "label": name}]

    try:
        async with async_get_clientsession(hass).get(
            GEOCODER_URL,
            params={"text": text, "layers": "venue", "size": "8", "lang": "no"},
            headers={"ET-Client-Name": CLIENT_NAME},
            timeout=REQUEST_TIMEOUT,
        ) as resp:
            if resp.status != 200:
                raise EnturApiError(f"HTTP status {resp.status}")
            data = await resp.json()
    except TimeoutError as err:
        raise EnturApiError("Request timed out") from err
    except (aiohttp.ClientError, ValueError) as err:
        raise EnturApiError(f"Request failed: {err}") from err

    results = []
    for feature in data.get("features", []) if isinstance(data, dict) else []:
        props = feature.get("properties", {})
        stop_id = props.get("id", "")
        # Only stop places can be used as trip endpoints
        if stop_id.startswith("NSR:StopPlace:"):
            results.append(
                {
                    "id": stop_id,
                    "name": props.get("name") or stop_id,
                    "label": props.get("label") or stop_id,
                }
            )
    return results


def _shorten(values: list[str], limit: int) -> str:
    """Join the first unique values, with an ellipsis when some are left out."""
    unique = list(dict.fromkeys(v for v in values if v))
    return ", ".join(unique[:limit]) + (" …" if len(unique) > limit else "")


async def async_fetch_platforms(
    hass: HomeAssistant, stop_id: str
) -> list[dict[str, str]]:
    """List the platforms of a stop place. Returns [{id, name, label}].

    The label says where the platform leads, e.g. "B → Bergen sentrum (1)".
    Platforms that share a code get names that tell them apart.
    """
    stop = await async_fetch_stop(hass, stop_id, PLATFORM_FIELDS)
    if stop is None:
        return []

    quays = stop.get("quays") or []
    codes = Counter((quay.get("publicCode") or "").strip() for quay in quays)

    platforms = []
    ambiguous = []  # platforms sharing a code: (platform, has a destination)
    for quay in quays:
        code = (quay.get("publicCode") or "").strip()
        destinations = [
            (call.get("destinationDisplay") or {}).get("frontText")
            for call in quay.get("estimatedCalls") or []
        ]
        destinations = [d for d in destinations if d]
        lines = _shorten([line.get("publicCode") for line in quay.get("lines") or []], 5)

        label = " → ".join(part for part in (code, _shorten(destinations, 3)) if part)
        label = label or quay["id"]
        if destinations and not code:
            label = f"→ {label}"
        if lines:
            label = f"{label} ({lines})"

        name = stop.get("name") or stop_id
        if code:
            name = f"{name} {code}"
        if destinations and (not code or codes[code] > 1):
            name = f"{name} – {destinations[0]}"
        platform = {"id": quay["id"], "name": name, "label": label}
        if codes[code] > 1:
            ambiguous.append((platform, bool(destinations)))
        # Platforms without departures the next week go last
        order = (not destinations, not code.isdigit(), int(code) if code.isdigit() else 0, code)
        platforms.append((order, platform))

    names = Counter(platform["name"] for _, platform in platforms)
    for platform, has_destination in ambiguous:
        if not has_destination or names[platform["name"]] > 1:
            platform["name"] += f" ({platform['id'].rsplit(':', 1)[-1]})"

    return [platform for _, platform in sorted(platforms, key=lambda item: item[0])]
