"""Main polling and discovery control loop."""

from __future__ import annotations

import logging
import signal
import threading
import time

from . import __version__
from .config import AppConfig
from .decoder import decode_normal_info, validate_and_clamp
from .mqtt_publisher import MqttPublisher
from .protocol import CTRL_FUNC_CODES, START_INVERTER_ADDRESS
from .registration import re_register_all, register_one
from .state import StateStore
from .transport import TcpTransport, Transport

LOGGER = logging.getLogger(__name__)


class Monitor:
    """Coordinates RS485 discovery/polling, validation, midnight resets, and MQTT publishing."""

    def __init__(self, cfg: AppConfig, transport: Transport | None = None) -> None:
        self.cfg = cfg
        self.transport: Transport = transport or TcpTransport(
            host=cfg.eth2ser_host,
            port=cfg.eth2ser_port,
            timeout=cfg.socket_timeout,
        )
        self.state = StateStore(cfg.state_path)
        self.state.load()
        self.mqtt = MqttPublisher(
            cfg.mqtt,
            manufacturer=cfg.inverter_manufacturer,
            model=cfg.inverter_model,
            enabled_sensors=cfg.enabled_sensors,
            on_reconnect=self._on_mqtt_reconnect,
        )
        self._stop_event = threading.Event()
        self._active_inverters: dict[int, dict] = {}
        self._last_discovery: float = 0.0
        self._reconnect_backoff_s: int = 10

    def _on_mqtt_reconnect(self) -> None:
        self.mqtt.republish_all_discovery()
        for serial, rec in self.state.inverters.items():
            is_online = any(inv["serial"] == serial for inv in self._active_inverters.values())
            self.mqtt.publish_inverter_status(serial, "online" if is_online else "offline")
            if rec.last_e_total is not None:
                self.mqtt.publish_metrics(serial, {"e_total": rec.last_e_total})
            if rec.last_uptime is not None:
                self.mqtt.publish_metrics(serial, {"pv_total_uptime": rec.last_uptime})
            if rec.last_e_today is not None:
                self.mqtt.publish_metrics(serial, {"e_today": rec.last_e_today})

    def _install_signal_handlers(self) -> None:
        def _stop(signum, frame):
            LOGGER.info("Received signal %s; shutting down gracefully", signum)
            self._stop_event.set()

        signal.signal(signal.SIGTERM, _stop)
        signal.signal(signal.SIGINT, _stop)

    def _bootstrap_known_inverters(self) -> None:
        """Publish discovery, offline status, and persisted totals for known inverters."""
        for serial, rec in self.state.inverters.items():
            self.mqtt.publish_discovery(serial)
            self.mqtt.publish_inverter_status(serial, "offline")
            retained: dict[str, float | int] = {}
            if rec.last_e_total is not None:
                retained["e_total"] = rec.last_e_total
            if rec.last_uptime is not None:
                retained["pv_total_uptime"] = rec.last_uptime
            if rec.last_e_today is not None:
                retained["e_today"] = rec.last_e_today
            if retained:
                self.mqtt.publish_metrics(serial, retained)

    def _handle_midnight_resets(self) -> None:
        reset_serials = self.state.check_midnight_reset()
        for serial in reset_serials:
            LOGGER.info("[%s] Midnight reset: publishing e_today=0.0 kWh", serial)
            self.mqtt.publish_metrics(serial, {"e_today": 0.0})

    def _discover_inverters(self) -> None:
        if len(self._active_inverters) < self.cfg.max_inverters:
            re_register_all(self.transport)

        for offset in range(self.cfg.max_inverters):
            if self._stop_event.is_set():
                return
            addr = START_INVERTER_ADDRESS + offset
            if addr in self._active_inverters:
                continue

            inv = register_one(self.transport, addr)
            if inv is None:
                continue

            inv["failures"] = 0
            serial = inv["serial"]
            self._active_inverters[addr] = inv
            self.state.ensure_inverter(serial)
            self.state.save()
            self.mqtt.publish_discovery(serial)
            self.mqtt.publish_inverter_status(serial, "online")
            LOGGER.info("Registered inverter serial=%s addr=0x%02X", serial, addr)

    def _poll_inverter(self, addr: int, inv: dict) -> bool:
        ctrl, func = CTRL_FUNC_CODES["READ"]["QUERY_NORMAL_INFO"]
        resp = self.transport.send_request(addr, ctrl, func)
        if not isinstance(resp, (bytes, bytearray)) or not resp:
            return False

        serial = inv["serial"]
        decoded = decode_normal_info(bytes(resp))
        validated = validate_and_clamp(decoded, self.cfg.limits, serial=serial)
        filtered = self.state.apply_filters(serial, validated)

        if filtered:
            self.mqtt.publish_metrics(serial, filtered)

        if "op_mode" in filtered and inv.get("_last_op_mode") != filtered["op_mode"]:
            LOGGER.info("[%s] Operating mode: %s", serial, filtered["op_mode"])
            inv["_last_op_mode"] = filtered["op_mode"]

        LOGGER.debug("[%s] PAC=%sW e_today=%skWh e_total=%skWh", serial, filtered.get("pac", "?"), filtered.get("e_today", "?"), filtered.get("e_total", "?"))
        return True

    def _mark_all_offline(self) -> None:
        for addr, inv in list(self._active_inverters.items()):
            LOGGER.info("[%s] Marking offline (addr=0x%02X)", inv["serial"], addr)
            self.mqtt.publish_inverter_status(inv["serial"], "offline")
        self._active_inverters.clear()

    def run(self) -> None:
        self._install_signal_handlers()
        LOGGER.info(
            "Starting Zeversolar RS485 Monitor v%s (converter=%s:%d, poll=%ds, discovery=%ds, max_power=%dW)",
            __version__,
            self.cfg.eth2ser_host,
            self.cfg.eth2ser_port,
            self.cfg.poll_interval,
            self.cfg.discovery_interval,
            self.cfg.limits.max_power_w,
        )

        self.mqtt.start()
        # Allow a brief moment for the initial async MQTT connect before retained publishes
        self._stop_event.wait(1.0)
        self._bootstrap_known_inverters()

        try:
            while not self._stop_event.is_set():
                self._handle_midnight_resets()

                if not self.transport.is_connected:
                    if self.transport.connect():
                        self._reconnect_backoff_s = 10
                        self._last_discovery = 0.0
                    else:
                        self._mark_all_offline()
                        self._stop_event.wait(self._reconnect_backoff_s)
                        self._reconnect_backoff_s = min(60, self._reconnect_backoff_s * 2)
                        continue

                now = time.monotonic()
                if self._last_discovery == 0.0 or (now - self._last_discovery) >= self.cfg.discovery_interval:
                    self._last_discovery = now
                    self._discover_inverters()

                for addr, inv in list(self._active_inverters.items()):
                    if self._stop_event.is_set():
                        break
                    ok = self._poll_inverter(addr, inv)
                    if ok:
                        inv["failures"] = 0
                    else:
                        inv["failures"] += 1
                        if inv["failures"] >= self.cfg.fail_limit:
                            LOGGER.info(
                                "Inverter offline serial=%s addr=0x%02X after %d failures",
                                inv["serial"],
                                addr,
                                inv["failures"],
                            )
                            self.mqtt.publish_inverter_status(inv["serial"], "offline")
                            del self._active_inverters[addr]

                self._stop_event.wait(self.cfg.poll_interval)
        finally:
            self.transport.close()
            self.state.save()
            self.mqtt.stop()
            LOGGER.info("Shutdown complete")
