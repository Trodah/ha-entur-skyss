"""Tests for platform names and the platform lookup in the config flow."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch


class FakeDataUpdateCoordinator:
    """Only needed so that the package can be imported."""

    def __class_getitem__(cls, _item):
        return cls


class FakeConfigFlow:
    """Returns the shown form as a dict."""

    hass = None

    def __init_subclass__(cls, domain=None) -> None:
        """Accept the domain argument."""

    def async_show_form(self, **kwargs):
        return kwargs


CONFIG_ENTRIES = SimpleNamespace(
    ConfigEntry=object,
    ConfigFlow=FakeConfigFlow,
    ConfigFlowResult=dict,
    OptionsFlow=object,
)
STUBS = {
    name: MagicMock()
    for name in (
        "aiohttp",
        "homeassistant.const",
        "homeassistant.core",
        "homeassistant.helpers",
        "homeassistant.helpers.aiohttp_client",
        "homeassistant.helpers.selector",
        "homeassistant.util",
    )
}
STUBS["homeassistant"] = MagicMock(config_entries=CONFIG_ENTRIES)
STUBS["homeassistant.config_entries"] = CONFIG_ENTRIES
STUBS["homeassistant.helpers.update_coordinator"] = SimpleNamespace(
    DataUpdateCoordinator=FakeDataUpdateCoordinator, UpdateFailed=Exception
)
# Schemas become plain dicts with the field names as keys
STUBS["voluptuous"] = SimpleNamespace(
    Schema=lambda fields: fields,
    Required=lambda key, **_: key,
    Optional=lambda key, **_: key,
    All=MagicMock(),
    Range=MagicMock(),
)

sys.path.insert(0, str(Path(__file__).parents[1] / "custom_components"))
with patch.dict(sys.modules, STUBS):
    from ha_entur_skyss import api, config_flow

STOP = {"id": "NSR:StopPlace:1", "name": "Torget", "label": "Torget, Bergen"}
OTHER_STOP = {"id": "NSR:StopPlace:2", "name": "Torget", "label": "Torget, Voss"}
PLATFORMS = [
    {"id": "NSR:Quay:11", "name": "Torget A", "label": "A"},
    {"id": "NSR:Quay:12", "name": "Torget B", "label": "B"},
]


def _quay(number: int, code: str | None, *destinations: str) -> dict:
    return {
        "id": f"NSR:Quay:{number}",
        "publicCode": code,
        "lines": [],
        "estimatedCalls": [{"destinationDisplay": {"frontText": d}} for d in destinations],
    }


class PlatformNameTest(unittest.IsolatedAsyncioTestCase):
    """Names given to the platforms of a stop."""

    async def _names(self, *quays: dict) -> dict[str, str]:
        stop = {"name": "Torget", "quays": list(quays)}
        with patch.object(api, "async_fetch_stop", AsyncMock(return_value=stop)):
            platforms = await api.async_fetch_platforms(None, STOP["id"])
        return {p["id"].rsplit(":", 1)[-1]: p["name"] for p in platforms}

    async def test_unique_codes_are_unchanged(self) -> None:
        names = await self._names(_quay(1, "A", "Sentrum"), _quay(2, "B"), _quay(3, None, "Voss"))
        self.assertEqual(names, {"1": "Torget A", "2": "Torget B", "3": "Torget – Voss"})

    async def test_shared_code_adds_first_destination(self) -> None:
        names = await self._names(
            _quay(1, "A", "Sentrum", "Voss"), _quay(2, "A ", "Flyplassen"), _quay(3, "B", "Os")
        )
        self.assertEqual(
            names,
            {"1": "Torget A – Sentrum", "2": "Torget A – Flyplassen", "3": "Torget B"},
        )

    async def test_same_destination_adds_quay_number(self) -> None:
        names = await self._names(
            _quay(1, "A", "Sentrum"), _quay(2, "A", "Sentrum"), _quay(3, "A", "Os")
        )
        self.assertEqual(
            names,
            {"1": "Torget A – Sentrum (1)", "2": "Torget A – Sentrum (2)", "3": "Torget A – Os"},
        )

    async def test_missing_destination_adds_quay_number(self) -> None:
        names = await self._names(_quay(1, "A", "Sentrum"), _quay(2, "A"))
        self.assertEqual(names, {"1": "Torget A – Sentrum", "2": "Torget A (2)"})

    async def test_platforms_without_code(self) -> None:
        names = await self._names(
            _quay(1, None, "Os"), _quay(2, "", "Os"), _quay(3, None, "Voss"), _quay(4, None)
        )
        self.assertEqual(
            names,
            {"1": "Torget – Os (1)", "2": "Torget – Os (2)", "3": "Torget – Voss", "4": "Torget (4)"},
        )


class PlatformLookupTest(unittest.IsolatedAsyncioTestCase):
    """The departure board steps when Entur fails."""

    def setUp(self) -> None:
        self.flow = config_flow.EnturSkyssConfigFlow()
        self.search = self._patch("async_search_stops")
        self.platforms = self._patch("async_fetch_platforms")

    def _patch(self, name: str) -> AsyncMock:
        patcher = patch.object(config_flow, name, AsyncMock())
        self.addCleanup(patcher.stop)
        return patcher.start()

    async def _search(self) -> dict:
        return await self.flow.async_step_departures({"stop_query": "Torget"})

    async def test_platforms_are_offered(self) -> None:
        self.search.return_value = [STOP]
        self.platforms.return_value = PLATFORMS
        with self.assertNoLogs(config_flow.__name__, "WARNING"):
            form = await self._search()
        self.assertEqual(form["step_id"], "departures_settings")
        self.assertIn("platform", form["data_schema"])

    async def test_failed_platform_lookup_continues(self) -> None:
        self.search.return_value = [STOP]
        self.platforms.side_effect = api.EnturApiError("Request timed out")
        with self.assertLogs(config_flow.__name__, "WARNING") as logs:
            form = await self._search()
        self.assertEqual(form["step_id"], "departures_settings")
        self.assertNotIn("platform", form["data_schema"])
        self.assertIn("NSR:StopPlace:1: Request timed out", logs.output[0])

    async def test_failed_lookup_after_pick_drops_earlier_platforms(self) -> None:
        self.search.return_value = [STOP, OTHER_STOP]
        self.assertEqual((await self._search())["step_id"], "departures_pick")
        self.platforms.side_effect = [PLATFORMS, api.EnturApiError("HTTP status 500")]
        await self.flow.async_step_departures_pick({"stop_id": STOP["id"]})
        with self.assertLogs(config_flow.__name__, "WARNING"):
            form = await self.flow.async_step_departures_pick({"stop_id": OTHER_STOP["id"]})
        self.assertEqual(form["step_id"], "departures_settings")
        self.assertNotIn("platform", form["data_schema"])

    async def test_failed_stop_search_gives_cannot_connect(self) -> None:
        self.search.side_effect = api.EnturApiError("Request timed out")
        form = await self._search()
        self.assertEqual(form["step_id"], "departures")
        self.assertEqual(form["errors"], {"base": "cannot_connect"})
        self.platforms.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
