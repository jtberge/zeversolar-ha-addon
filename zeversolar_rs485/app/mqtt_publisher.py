"""Persistent MQTT client with HA Auto-Discovery, LWT, and reconnect hooks."""

from __future__ import annotations

import json
import logging
from typing import Any, Callable

import paho.mqtt.client as mqtt

from .config import MqttConfig
from .sensors import (
    DEFAULT_ENABLED_SENSORS,
    SENSORS,
    bridge_status_topic,
    build_sensor_config,
    discovery_topic,
    inverter_status_topic,
    state_topic,
)

LOGGER = logging.getLogger(__name__)


class MqttPublisher:
    """Manages one persistent paho-mqtt connection for the add-on."""

    def __init__(
        self,
        cfg: MqttConfig,
        *,
        manufacturer: str,
        model: str,
        enabled_sensors: tuple[str, ...] = DEFAULT_ENABLED_SENSORS,
        on_reconnect: Callable[[], None] | None = None,
    ) -> None:
        self.cfg = cfg
        self.manufacturer = manufacturer
        self.model = model
        self._enabled_sensors: set[str] = set(enabled_sensors)
        self._on_reconnect = on_reconnect
        self._connected = False
        self._has_connected_once = False
        self._discovered_serials: set[str] = set()

        self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="zeversolar-rs485-addon")
        if cfg.user:
            self._client.username_pw_set(cfg.user, cfg.password)
        if cfg.tls:
            self._client.tls_set()

        self._bridge_topic = bridge_status_topic(cfg.topic_prefix)
        self._client.will_set(self._bridge_topic, payload="offline", qos=1, retain=True)
        self._client.on_connect = self._handle_connect
        self._client.on_disconnect = self._handle_disconnect

    def _handle_connect(self, client, userdata, flags, reason_code, properties) -> None:
        if reason_code == 0:
            self._connected = True
            LOGGER.info("Connected to MQTT broker %s:%d", self.cfg.host, self.cfg.port)
            client.publish(self._bridge_topic, payload="online", qos=1, retain=True)
            if self._has_connected_once and self._on_reconnect is not None:
                self._on_reconnect()
            self._has_connected_once = True
        else:
            LOGGER.warning("MQTT connection refused (reason=%s)", reason_code)

    def _handle_disconnect(self, client, userdata, flags, reason_code, properties) -> None:
        self._connected = False
        LOGGER.warning("Disconnected from MQTT broker (reason=%s)", reason_code)

    def start(self) -> None:
        self._client.reconnect_delay_set(min_delay=1, max_delay=60)
        self._client.connect_async(self.cfg.host, self.cfg.port, keepalive=60)
        self._client.loop_start()

    def stop(self) -> None:
        if self._connected:
            try:
                self._client.publish(self._bridge_topic, payload="offline", qos=1, retain=True)
            except Exception:
                pass
        self._client.loop_stop()
        self._client.disconnect()

    def publish_raw(self, topic: str, payload: Any, *, retain: bool = False, qos: int = 0) -> None:
        encoded = json.dumps(payload) if isinstance(payload, dict) else str(payload)
        self._client.publish(topic, payload=encoded, qos=qos, retain=retain)

    def publish_inverter_status(self, serial: str, status: str) -> None:
        topic = inverter_status_topic(self.cfg.topic_prefix, serial)
        self.publish_raw(topic, status, retain=True, qos=1)

    def publish_discovery(self, serial: str, *, force: bool = False) -> None:
        if not self.cfg.ha_discovery:
            return
        if not force and serial in self._discovered_serials:
            return
        published_count = 0
        for spec in SENSORS:
            topic = discovery_topic(serial, spec.key)
            if spec.key not in self._enabled_sensors:
                # Clear any previously retained discovery config for disabled sensors
                self.publish_raw(topic, "", retain=True, qos=1)
                continue
            payload = build_sensor_config(
                spec=spec,
                serial=serial,
                base_topic=self.cfg.topic_prefix,
                manufacturer=self.manufacturer,
                model=self.model,
            )
            self.publish_raw(topic, payload, retain=True, qos=1)
            published_count += 1
        self._discovered_serials.add(serial)
        LOGGER.info("Published HA MQTT discovery for inverter %s (%d sensors)", serial, published_count)

    def republish_all_discovery(self) -> None:
        for serial in list(self._discovered_serials):
            self.publish_discovery(serial, force=True)

    def publish_metrics(self, serial: str, data: dict[str, Any]) -> None:
        for spec in SENSORS:
            if spec.key in self._enabled_sensors and spec.key in data:
                topic = state_topic(self.cfg.topic_prefix, serial, spec.key)
                self.publish_raw(topic, data[spec.key], retain=(spec.availability == "bridge"))
