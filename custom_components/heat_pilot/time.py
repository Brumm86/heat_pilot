"""Time platform: the night setback times and the end of a room's forced comfort."""

from __future__ import annotations

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import HeatPilotConfigEntry
from .const import NIGHT_TIME_KEYS
from .coordinator import HeatPilotCoordinator
from .entity import HeatPilotEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HeatPilotConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(NightTime(coordinator, key) for key in NIGHT_TIME_KEYS)
    for room_id, room in coordinator.rooms.items():
        if room.thermostats:
            async_add_entities(
                [ComfortUntilTime(coordinator, room_id)], config_subentry_id=room_id
            )


class NightTime(HeatPilotEntity, TimeEntity):
    """Start or end of the night window (weekday or weekend nights)."""

    _attr_icon = "mdi:clock-outline"

    def __init__(self, coordinator: HeatPilotCoordinator, key: str) -> None:
        super().__init__(coordinator, f"night_{key}")
        self._key = key

    @property
    def native_value(self) -> time:
        return self.coordinator.night_time(self._key)

    async def async_set_value(self, value: time) -> None:
        await self.coordinator.async_set_night_time(self._key, value)


class ComfortUntilTime(HeatPilotEntity, TimeEntity):
    """When a room's forced comfort ends (today); empty while it is off.

    Setting a time while it is off starts the forced comfort until then.
    """

    _attr_icon = "mdi:timer-sand"

    def __init__(self, coordinator: HeatPilotCoordinator, room_id: str) -> None:
        super().__init__(coordinator, "comfort_until", room_id)

    @property
    def native_value(self) -> time | None:
        if not self.coordinator.comfort_forced(self._room_id):
            return None
        until = self.coordinator.comfort_until(self._room_id)
        return dt_util.as_local(until).time().replace(second=0, microsecond=0)

    async def async_set_value(self, value: time) -> None:
        await self.coordinator.async_set_comfort_until_time(self._room_id, value)
