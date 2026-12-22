"""Minimal client for the Entur Journey Planner and Geocoder APIs."""
from __future__ import annotations

from typing import Any

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import API_URL, CLIENT_NAME, GEOCODER_URL

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=15)
TRIP_REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)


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
