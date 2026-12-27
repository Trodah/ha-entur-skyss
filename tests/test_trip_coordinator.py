"""Tests for TripCoordinator error handling, with Home Assistant stubbed out."""
from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

NOW = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)


class FakeDataUpdateCoordinator:
    """Just enough of the Home Assistant base class to be subclassed."""

    def __class_getitem__(cls, _item):
        return cls

    def __init__(self, hass, *_args, **_kwargs) -> None:
        self.hass = hass
        self.data = None


class FakeUpdateFailed(Exception):
    """Stands in for update_coordinator.UpdateFailed."""


STUBS = {
    name: MagicMock()
    for name in (
        "aiohttp",
        "homeassistant",
        "homeassistant.config_entries",
        "homeassistant.const",
        "homeassistant.core",
        "homeassistant.helpers",
        "homeassistant.helpers.aiohttp_client",
        "homeassistant.util",
    )
}
STUBS["homeassistant.helpers.update_coordinator"] = SimpleNamespace(
    DataUpdateCoordinator=FakeDataUpdateCoordinator, UpdateFailed=FakeUpdateFailed
)

sys.path.insert(0, str(Path(__file__).parents[1] / "custom_components"))
with patch.dict(sys.modules, STUBS):
    from ha_entur_skyss import coordinator
    from ha_entur_skyss.api import EnturApiError
    from ha_entur_skyss.const import CONF_FROM_ID, CONF_TO_ID


def _response(start: datetime) -> dict:
    """A trip response with one direct bus trip."""
    begin, end = start.isoformat(), (start + timedelta(minutes=30)).isoformat()
    leg = {
        "mode": "bus",
        "expectedStartTime": begin,
        "expectedEndTime": end,
        "aimedStartTime": begin,
        "fromPlace": {"name": "A"},
        "toPlace": {"name": "B"},
        "serviceJourney": {"id": "journey"},
    }
    pattern = {"expectedStartTime": begin, "expectedEndTime": end, "legs": [leg]}
    return {"data": {"trip": {"tripPatterns": [pattern]}}}


TODAY = _response(NOW + timedelta(hours=1))
TOMORROW = _response(NOW + timedelta(days=1))


class TripCoordinatorTest(unittest.IsolatedAsyncioTestCase):
    """What happens when one of the two searches fails."""

    async def _update(self, *responses):
        entry = SimpleNamespace(
            data={CONF_FROM_ID: "NSR:StopPlace:1", CONF_TO_ID: "NSR:StopPlace:2"},
            options={},
        )
        fetch = AsyncMock(side_effect=responses)
        with (
            patch.object(coordinator, "async_fetch_trips", fetch),
            patch.object(coordinator.dt_util, "now", return_value=NOW),
        ):
            try:
                return await coordinator.TripCoordinator(None, entry)._async_update_data()
            finally:
                self.assertEqual(fetch.await_count, len(responses))

    async def test_later_search_finds_tomorrow(self) -> None:
        result = await self._update(TODAY, TOMORROW)
        self.assertTrue(result["trips"][0]["last_today"])

    async def test_failed_later_search_keeps_trips(self) -> None:
        result = await self._update(TODAY, EnturApiError("Request timed out"))
        self.assertEqual(len(result["trips"]), 1)
        self.assertFalse(result["trips"][0]["last_today"])
        self.assertIn("settings", result)

    async def test_failed_main_search_fails_update(self) -> None:
        with self.assertRaises(FakeUpdateFailed):
            await self._update(EnturApiError("Request timed out"))


if __name__ == "__main__":
    unittest.main()
