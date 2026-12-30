"""Dynamic RS485 bus registration and serial sanitization."""

from __future__ import annotations

import logging
import re
import time

from .protocol import CTRL_FUNC_CODES
from .transport import Transport

LOGGER = logging.getLogger(__name__)


def clean_serial(serial_bytes: bytes | str) -> str:
    """Convert raw inverter serial bytes to a safe ASCII identifier for MQTT topics."""
    if isinstance(serial_bytes, (bytes, bytearray)):
        serial = serial_bytes.decode("ascii", errors="ignore")
    else:
        serial = str(serial_bytes)
    serial = "".join(ch for ch in serial if ch.isprintable())
    return re.sub(r"[^A-Za-z0-9_-]", "", serial)


def re_register_all(client: Transport, repeats: int = 8, delay_s: float = 0.5) -> None:
    """Broadcast RE_REGISTER so unaddressed inverters respond to discovery."""
    LOGGER.debug("Broadcasting RE_REGISTER (%d repeats)", repeats)
    ctrl, func = CTRL_FUNC_CODES["REGISTER"]["RE_REGISTER"]
    for _ in range(repeats):
        client.send_request(0x00, ctrl, func, expect_response=False)
        if not client.is_connected:
            break
        if delay_s > 0:
            time.sleep(delay_s)


def register_one(client: Transport, address: int) -> dict | None:
    """Query one offline inverter and assign it a bus address."""
    off_ctrl, off_func = CTRL_FUNC_CODES["REGISTER"]["OFFLINE_QUERY"]
    resp = client.send_request(0x00, off_ctrl, off_func)
    if not isinstance(resp, (bytes, bytearray)) or not resp:
        return None

    serial = clean_serial(resp)
    if not serial:
        LOGGER.warning("Ignoring inverter discovery response with empty sanitized serial")
        return None

    reg_ctrl, reg_func = CTRL_FUNC_CODES["REGISTER"]["SEND_REGISTER_ADDRESS"]
    payload = bytes(resp) + bytes([address & 0xFF])
    ack = client.send_request(0x00, reg_ctrl, reg_func, payload=payload)
    if not isinstance(ack, (bytes, bytearray)) or not ack or ack[0] != 0x06:
        LOGGER.debug("Inverter %s did not ACK address 0x%02X", serial, address)
        return None

    return {"address": address, "serial": serial}
