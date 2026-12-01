"""Migration of the stored runtime state."""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from custom_components.heat_pilot.const import STORAGE_KEY
from custom_components.heat_pilot.storage import HeatPilotStore


async def test_pre_017_rooms_keep_their_night_setback_choice(
    hass: HomeAssistant, hass_storage: dict
) -> None:
    hass_storage[STORAGE_KEY] = {
        "version": 1,
        "key": STORAGE_KEY,
        "data": {
            "global": {},
            "rooms": {
                "on": {"night_setback": True},
                "off": {"night_setback": False},
                "new_format": {"night_setback_disabled": False},
            },
        },
    }
    store = HeatPilotStore(hass)
    await store.async_load()

    assert store.room("on")["night_setback_disabled"] is False
    assert store.room("off")["night_setback_disabled"] is True
    assert store.room("new_format")["night_setback_disabled"] is False
    for room in store.data["rooms"].values():
        assert "night_setback" not in room


async def test_new_rooms_have_the_night_setback_by_default(hass: HomeAssistant) -> None:
    store = HeatPilotStore(hass)
    assert store.room("fresh")["night_setback_disabled"] is False
