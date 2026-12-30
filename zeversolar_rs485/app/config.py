"""Typed configuration loader for the Home Assistant OS add-on."""

from __future__ import annotations

from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path

from .sensors import ALL_SENSOR_KEYS, DEFAULT_ENABLED_SENSORS

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class InverterLimits:
    max_power_w: int = 3500
    max_ac_voltage_v: float = 300.0
    max_dc_voltage_v: float = 650.0
    max_temperature_c: float = 100.0
    min_temperature_c: float = -30.0
    frequency_min_hz: float = 45.0
    frequency_max_hz: float = 65.0


@dataclass(frozen=True)
class MqttConfig:
    host: str
    port: int
    user: str
    password: str
    topic_prefix: str
    ha_discovery: bool
    tls: bool = False


@dataclass(frozen=True)
class AppConfig:
    eth2ser_host: str
    eth2ser_port: int
    socket_timeout: int
    poll_interval: int
    discovery_interval: int
    fail_limit: int
    max_inverters: int
    inverter_manufacturer: str
    inverter_model: str
    limits: InverterLimits
    mqtt: MqttConfig
    log_level: str
    state_path: Path
    enabled_sensors: tuple[str, ...] = DEFAULT_ENABLED_SENSORS


def load_config(options_path: str | Path, state_path: str | Path = "/data/state.json") -> AppConfig:
    """Load add-on options from JSON, falling back to Supervisor MQTT env vars."""
    raw = json.loads(Path(options_path).read_text(encoding="utf-8"))

    mqtt_host = (raw.get("mqtt_host") or "").strip()
    if mqtt_host:
        mqtt_port = int(raw.get("mqtt_port") or 1883)
        mqtt_user = str(raw.get("mqtt_user") or "")
        mqtt_password = str(raw.get("mqtt_password") or "")
    else:
        mqtt_host = os.environ.get("MQTT_SERVICE_HOST", "").strip()
        mqtt_port = int(os.environ.get("MQTT_SERVICE_PORT") or 1883)
        mqtt_user = os.environ.get("MQTT_SERVICE_USER", "")
        mqtt_password = os.environ.get("MQTT_SERVICE_PASSWORD", "")

    if not mqtt_host:
        raise ValueError("No MQTT broker host configured (set mqtt_host or enable HA MQTT service).")

    limits = InverterLimits(
        max_power_w=int(raw.get("max_power_w", 3500)),
        max_ac_voltage_v=float(raw.get("max_ac_voltage_v", 300.0)),
        max_dc_voltage_v=float(raw.get("max_dc_voltage_v", 650.0)),
        max_temperature_c=float(raw.get("max_temperature_c", 100.0)),
        frequency_min_hz=float(raw.get("frequency_min_hz", 45.0)),
        frequency_max_hz=float(raw.get("frequency_max_hz", 65.0)),
    )

    mqtt_cfg = MqttConfig(
        host=mqtt_host,
        port=mqtt_port,
        user=mqtt_user,
        password=mqtt_password,
        topic_prefix=str(raw.get("mqtt_topic_prefix") or "eversolar-monitor").strip("/"),
        ha_discovery=bool(raw.get("ha_discovery", True)),
        tls=bool(raw.get("mqtt_tls", False)),
    )

    eth2ser_host = str(raw.get("eth2ser_host") or "").strip()
    if not eth2ser_host:
        raise ValueError("eth2ser_host must be configured (IP or hostname of your RS485-to-TCP converter).")

    raw_sensors = raw.get("sensors")
    if raw_sensors is None:
        enabled_sensors = DEFAULT_ENABLED_SENSORS
    else:
        valid_keys = set(ALL_SENSOR_KEYS)
        chosen: list[str] = []
        for item in raw_sensors:
            key = str(item).strip()
            if key not in valid_keys:
                LOGGER.warning("Ignoring unknown sensor key in options: %r", key)
                continue
            if key not in chosen:
                chosen.append(key)
        enabled_sensors = tuple(chosen)

    return AppConfig(
        eth2ser_host=eth2ser_host,
        eth2ser_port=int(raw.get("eth2ser_port", 4000)),
        socket_timeout=int(raw.get("socket_timeout", 10)),
        poll_interval=int(raw.get("poll_interval", 10)),
        discovery_interval=int(raw.get("discovery_interval", 600)),
        fail_limit=int(raw.get("fail_limit", 3)),
        max_inverters=int(raw.get("max_inverters", 4)),
        inverter_manufacturer=str(raw.get("inverter_manufacturer") or "Zeversolar"),
        inverter_model=str(raw.get("inverter_model") or "TL-3000"),
        limits=limits,
        mqtt=mqtt_cfg,
        log_level=str(raw.get("log_level") or "info").lower(),
        state_path=Path(state_path),
        enabled_sensors=enabled_sensors,
    )
