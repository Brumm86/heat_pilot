"""Switch platform: absence mode, period override and per-room toggles."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import HeatPilotConfigEntry
from .const import ROOM_FEATURES, ROOM_FEATURES_EXTERNAL
from .coordinator import HeatPilotCoordinator
from .entity import HeatPilotEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HeatPilotConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [
            AbsenceModeSwitch(coordinator),
            PeriodOverrideSwitch(coordinator),
            PeriodPauseSwitch(coordinator),
        ]
    )
    for room_id, room in coordinator.rooms.items():
        # A room heated only outside Home Assistant has just the door warning.
        features = ROOM_FEATURES if room.thermostats else ROOM_FEATURES_EXTERNAL
        entities: list[SwitchEntity] = [
            RoomFeatureSwitch(coordinator, room_id, feature) for feature in features
        ]
        if room.thermostats:
            entities.append(SkipSetbackSwitch(coordinator, room_id))
            entities.append(BoostSwitch(coordinator, room_id))
            entities.append(ForcedComfortSwitch(coordinator, room_id))
        if coordinator.rooms[room_id].schedule:
            entities.append(PlanPauseSwitch(coordinator, room_id))
        if coordinator.rooms[room_id].night_setback_available:
            entities.append(NightSetbackSwitch(coordinator, room_id))
        async_add_entities(entities, config_subentry_id=room_id)


class AbsenceModeSwitch(HeatPilotEntity, SwitchEntity):
    """Whole-house absence: every thermostat goes to frost protection."""

    _attr_icon = "mdi:home-export-outline"

    def __init__(self, coordinator: HeatPilotCoordinator) -> None:
        super().__init__(coordinator, "absence_mode")

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.global_state["absence_mode"])

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_absence_mode(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_absence_mode(False)


class PeriodOverrideSwitch(HeatPilotEntity, SwitchEntity):
    """Force the heating period to be active regardless of the dates."""

    _attr_icon = "mdi:radiator"

    def __init__(self, coordinator: HeatPilotCoordinator) -> None:
        super().__init__(coordinator, "period_override")

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.global_state["period_override"])

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_global("period_override", True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_global("period_override", False)


class PeriodPauseSwitch(HeatPilotEntity, SwitchEntity):
    """Pause the heating period: everything stays off until switched back."""

    _attr_icon = "mdi:pause-circle-outline"

    def __init__(self, coordinator: HeatPilotCoordinator) -> None:
        super().__init__(coordinator, "period_paused")

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.global_state["period_paused"])

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_global("period_paused", True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_global("period_paused", False)


class PlanPauseSwitch(HeatPilotEntity, SwitchEntity):
    """Pause the room's schedule for today: setback until midnight."""

    _attr_icon = "mdi:calendar-remove-outline"

    def __init__(self, coordinator: HeatPilotCoordinator, room_id: str) -> None:
        super().__init__(coordinator, "plan_paused", room_id)

    @property
    def is_on(self) -> bool:
        return self.coordinator.plan_paused(self._room_id)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_plan_paused(self._room_id, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_plan_paused(self._room_id, False)


class RoomFeatureSwitch(HeatPilotEntity, SwitchEntity):
    """A per-room on/off option (door warning, shutdowns, max limit)."""

    def __init__(
        self, coordinator: HeatPilotCoordinator, room_id: str, feature: str
    ) -> None:
        super().__init__(coordinator, feature, room_id)
        self._feature = feature

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.room_state(self._room_id)["features"][self._feature])

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_room_feature(self._room_id, self._feature, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_room_feature(self._room_id, self._feature, False)


class BoostSwitch(HeatPilotEntity, SwitchEntity):
    """Heat the room at full power for the configured time, then return to normal."""

    _attr_icon = "mdi:fire"

    def __init__(self, coordinator: HeatPilotCoordinator, room_id: str) -> None:
        super().__init__(coordinator, "boost", room_id)

    @property
    def is_on(self) -> bool:
        return self.coordinator.boost_active(self._room_id)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        until = self.coordinator.boost_until(self._room_id)
        if until is None or not self.is_on:
            return None
        return {"ends_at": until.isoformat()}

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_start_boost(self._room_id)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_stop_boost(self._room_id)


class ForcedComfortSwitch(HeatPilotEntity, SwitchEntity):
    """Force the comfort temperature until a time of day, whatever the schedule says."""

    _attr_icon = "mdi:sun-thermometer-outline"

    def __init__(self, coordinator: HeatPilotCoordinator, room_id: str) -> None:
        super().__init__(coordinator, "comfort_force", room_id)

    @property
    def is_on(self) -> bool:
        return self.coordinator.comfort_forced(self._room_id)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        until = self.coordinator.comfort_until(self._room_id)
        if until is None or not self.is_on:
            return None
        return {"ends_at": until.isoformat()}

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_start_forced_comfort(self._room_id)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_stop_forced_comfort(self._room_id)


class SkipSetbackSwitch(HeatPilotEntity, SwitchEntity):
    """Skip the next setback phase; ends itself at the next comfort start."""

    _attr_icon = "mdi:weather-night-off"

    def __init__(self, coordinator: HeatPilotCoordinator, room_id: str) -> None:
        super().__init__(coordinator, "skip_setback", room_id)

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.room_state(self._room_id)["skip_setback"])

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_room_value(self._room_id, "skip_setback", True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_room_value(self._room_id, "skip_setback", False)


class NightSetbackSwitch(HeatPilotEntity, SwitchEntity):
    """Keep the room at its setback temperature during the global night window."""

    _attr_icon = "mdi:weather-night"

    def __init__(self, coordinator: HeatPilotCoordinator, room_id: str) -> None:
        super().__init__(coordinator, "night_setback", room_id)

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.room_state(self._room_id)["night_setback"])

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_night_setback(self._room_id, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_night_setback(self._room_id, False)
