"""Declarative Home Assistant MQTT sensor definitions and availability policies."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SensorSpec:
    key: str
    name: str
    availability: str  # "inverter" (unavailable at night) or "bridge" (always available while add-on runs)
    unit: str | None = None
    device_class: str | None = None
    state_class: str | None = None
    icon: str | None = None


# Keys match the legacy eversolar-monitor unique_ids for drop-in Energy Dashboard continuity
SENSORS: tuple[SensorSpec, ...] = (
    SensorSpec(
        key="pac",
        name="PV Power",
        availability="inverter",
        unit="W",
        device_class="power",
        state_class="measurement",
        icon="mdi:solar-power",
    ),
    SensorSpec(
        key="e_today",
        name="PV Energy Today",
        availability="bridge",
        unit="kWh",
        device_class="energy",
        state_class="total_increasing",
    ),
    SensorSpec(
        key="e_total",
        name="PV Total Energy",
        availability="bridge",
        unit="kWh",
        device_class="energy",
        state_class="total_increasing",
    ),
    SensorSpec(
        key="temp",
        name="Inverter Temperature",
        availability="inverter",
        unit="°C",
        device_class="temperature",
        state_class="measurement",
    ),
    SensorSpec(
        key="pv_total_uptime",
        name="PV Total Uptime",
        availability="bridge",
        unit="h",
        device_class="duration",
        state_class="total_increasing",
    ),
    SensorSpec(
        key="op_mode",
        name="Inverter Operating Mode",
        availability="inverter",
        icon="mdi:state-machine",
    ),
    SensorSpec(
        key="vac",
        name="AC Voltage",
        availability="inverter",
        unit="V",
        device_class="voltage",
        state_class="measurement",
    ),
    SensorSpec(
        key="iac",
        name="AC Current",
        availability="inverter",
        unit="A",
        device_class="current",
        state_class="measurement",
    ),
    SensorSpec(
        key="frequency",
        name="AC Frequency",
        availability="inverter",
        unit="Hz",
        device_class="frequency",
        state_class="measurement",
    ),
    SensorSpec(
        key="vpv",
        name="PV DC Voltage",
        availability="inverter",
        unit="V",
        device_class="voltage",
        state_class="measurement",
    ),
    SensorSpec(
        key="ipv",
        name="PV DC Current",
        availability="inverter",
        unit="A",
        device_class="current",
        state_class="measurement",
    ),
    SensorSpec(
        key="impedance",
        name="Grid Impedance",
        availability="inverter",
        icon="mdi:omega",
    ),
)


ALL_SENSOR_KEYS: tuple[str, ...] = tuple(spec.key for spec in SENSORS)
DEFAULT_ENABLED_SENSORS: tuple[str, ...] = tuple(
    spec.key for spec in SENSORS if spec.key != "impedance"
)


def discovery_topic(serial: str, key: str) -> str:
    return f"homeassistant/sensor/{serial}/{key}/config"


def state_topic(base_topic: str, serial: str, key: str) -> str:
    return f"{base_topic}/{serial}/{key}"


def inverter_status_topic(base_topic: str, serial: str) -> str:
    return f"{base_topic}/{serial}/status"


def bridge_status_topic(base_topic: str) -> str:
    return f"{base_topic}/bridge/status"


def build_sensor_config(
    *,
    spec: SensorSpec,
    serial: str,
    base_topic: str,
    manufacturer: str,
    model: str,
) -> dict[str, Any]:
    """Build an HA MQTT Auto-Discovery config payload for one sensor."""
    availability: list[dict[str, str]] = [
        {"topic": bridge_status_topic(base_topic), "payload_available": "online", "payload_not_available": "offline"}
    ]
    if spec.availability == "inverter":
        availability.append(
            {
                "topic": inverter_status_topic(base_topic, serial),
                "payload_available": "online",
                "payload_not_available": "offline",
            }
        )

    payload: dict[str, Any] = {
        "name": spec.name,
        "state_topic": state_topic(base_topic, serial, spec.key),
        "unique_id": f"{serial}_{spec.key}",
        "availability": availability,
        "availability_mode": "all",
        "device": {
            "identifiers": [serial],
            "name": f"Solar Inverter {serial}",
            "manufacturer": manufacturer,
            "model": model,
        },
    }

    if spec.unit:
        payload["unit_of_measurement"] = spec.unit
    if spec.device_class:
        payload["device_class"] = spec.device_class
    if spec.state_class:
        payload["state_class"] = spec.state_class
    if spec.icon:
        payload["icon"] = spec.icon

    return payload
