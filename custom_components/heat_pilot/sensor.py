"""Sensor platform: per-room status and the heating-period state."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import HeatPilotConfigEntry
from .const import SIGNAL_ALERTS_UPDATED
from .coordinator import HeatPilotCoordinator
from .decision import Reason
from .entity import HeatPilotEntity

PERIOD_ACTIVE = "active"
PERIOD_INACTIVE = "inactive"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HeatPilotConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([HeatingPeriodSensor(coordinator), ActiveAlertsSensor(coordinator)])
    for room_id, room in coordinator.rooms.items():
        entities: list[SensorEntity] = [RoomStatusSensor(coordinator, room_id)]
        if room.night_setback_available:
            entities.append(NextNightSetbackSensor(coordinator, room_id))
        async_add_entities(entities, config_subentry_id=room_id)


class RoomStatusSensor(HeatPilotEntity, SensorEntity):
    """Why the room has its current target (comfort, setback, opening ...)."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [reason.value for reason in Reason]  # noqa: RUF012

    def __init__(self, coordinator: HeatPilotCoordinator, room_id: str) -> None:
        super().__init__(coordinator, "status", room_id)

    @property
    def native_value(self) -> str | None:
        status = self.room_status
        return status.decision.reason.value if status else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        status = self.room_status
        if status is None:
            return None
        room = self.coordinator.rooms.get(self._room_id)
        return {
            "hvac_mode": status.decision.hvac_mode,
            "target_temperature": status.decision.target,
            "next_change": status.next_change,
            "heated_today": status.heated_today,
            "opening_open": status.opening_open,
            "opening_pending": status.opening_pending,
            "room_absent": status.room_absent,
            "unavailable_sensors": list(status.unavailable_sensors),
            "schedule": room.schedule if room else None,
            "thermostats": list(room.thermostats) if room else [],
        }


class NextNightSetbackSensor(HeatPilotEntity, SensorEntity):
    """When the room's forced night setback starts next (shift included)."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:weather-night"

    def __init__(self, coordinator: HeatPilotCoordinator, room_id: str) -> None:
        super().__init__(coordinator, "next_night_setback", room_id)

    @property
    def native_value(self) -> datetime | None:
        return self.coordinator.next_night_start(self._room_id)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "enabled": not self.coordinator.room_state(self._room_id)["night_setback_disabled"],
            "active": self.coordinator.night_setback_active(self._room_id),
            "shift_hours": self.coordinator.night_shift_hours(self._room_id),
        }


class HeatingPeriodSensor(HeatPilotEntity, SensorEntity):
    """Whether the heating period is active today."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [PERIOD_ACTIVE, PERIOD_INACTIVE]  # noqa: RUF012
    _attr_icon = "mdi:calendar-range"

    def __init__(self, coordinator: HeatPilotCoordinator) -> None:
        super().__init__(coordinator, "heating_period")

    @property
    def native_value(self) -> str:
        return PERIOD_ACTIVE if self.coordinator.period_active_today() else PERIOD_INACTIVE

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        g = self.coordinator.global_state
        return {
            "start_month": g["period_start"][0],
            "start_day": g["period_start"][1],
            "end_month": g["period_end"][0],
            "end_day": g["period_end"][1],
            "override": g["period_override"],
            "paused": g["period_paused"],
        }


class ActiveAlertsSensor(HeatPilotEntity, SensorEntity):
    """Number of alerts that were sent and whose cause still exists.

    The ``alerts`` attribute lists them (kind, room, title, message, since);
    the Heat Pilot card shows that list.
    """

    _attr_icon = "mdi:bell-alert-outline"
    _attr_native_unit_of_measurement = None

    def __init__(self, coordinator: HeatPilotCoordinator) -> None:
        super().__init__(coordinator, "active_alerts")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                SIGNAL_ALERTS_UPDATED.format(self.coordinator.config_entry.entry_id),
                self.async_write_ha_state,
            )
        )

    @property
    def native_value(self) -> int:
        return len(self.coordinator.active_alerts)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"alerts": list(self.coordinator.active_alerts)}
