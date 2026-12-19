"""Minimal client for the Entur Journey Planner API."""
from __future__ import annotations

from typing import Any

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import API_URL, CLIENT_NAME

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=15)


class EnturApiError(Exception):
    """The Entur API could not be reached or gave an unusable response."""


async def async_fetch_stop(
    hass: HomeAssistant, stop_id: str, fields: str
) -> dict[str, Any] | None:
    """Fetch GraphQL fields for a stop or quay, or None if the ID does not exist."""
    data_key = "quay" if ":Quay:" in stop_id else "stopPlace"
    query = '{ %s(id: "%s") { %s } }' % (data_key, stop_id, fields)

    try:
        async with async_get_clientsession(hass).post(
            API_URL,
            json={"query": query},
            headers={"ET-Client-Name": CLIENT_NAME},
            timeout=REQUEST_TIMEOUT,
        ) as resp:
            if resp.status != 200:
                raise EnturApiError(f"HTTP status {resp.status}")
            payload = await resp.json()
    except TimeoutError as err:
        raise EnturApiError("Request timed out") from err
    except (aiohttp.ClientError, ValueError) as err:
        raise EnturApiError(f"Request failed: {err}") from err

    # GraphQL reports errors with HTTP 200. An unknown ID is not an error:
    # it gives {"data": {"stopPlace": null}}.
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict) or (payload.get("errors") and not data.get(data_key)):
        raise EnturApiError("Response contained no data")
    return data.get(data_key)
