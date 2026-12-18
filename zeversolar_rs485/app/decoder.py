"""Eversolar / Zeversolar payload decoder and plausibility validator."""

from __future__ import annotations

import logging
import math
from typing import Any

from .config import InverterLimits
from .protocol import DATA_BYTES_1_STRING

LOGGER = logging.getLogger(__name__)

OP_MODE_MAP = {
    0: "standby",
    1: "checking",
    2: "normal",
    3: "fault",
    4: "permanent_fault",
    5: "upgrade",
}


def decode_normal_info(payload: bytes) -> dict[str, Any]:
    """Decode a QUERY_NORMAL_INFO payload into scaled values.

    Safely ignores a trailing odd byte and missing trailing words.
    """
    usable_len = len(payload) - (len(payload) % 2)
    if usable_len != len(payload):
        LOGGER.warning("Truncated QUERY_NORMAL_INFO payload (%d bytes); ignoring trailing byte", len(payload))

    words = [(payload[i] << 8) | payload[i + 1] for i in range(0, usable_len, 2)]
    LOGGER.debug("Decoded %d raw words: %s", len(words), words)

    raw: dict[str, int] = {}
    for name, idx in DATA_BYTES_1_STRING.items():
        if idx < len(words):
            raw[name.lower()] = words[idx]

    data: dict[str, Any] = {}

    if "temp" in raw:
        data["temp"] = round(raw["temp"] / 10.0, 1)
    if "e_today" in raw:
        data["e_today"] = round(raw["e_today"] / 100.0, 2)
    if "vpv" in raw:
        data["vpv"] = round(raw["vpv"] / 10.0, 1)
    if "ipv" in raw:
        data["ipv"] = round(raw["ipv"] / 10.0, 1)
    if "iac" in raw:
        data["iac"] = round(raw["iac"] / 10.0, 2)
    if "vac" in raw:
        data["vac"] = round(raw["vac"] / 10.0, 1)
    if "frequency" in raw:
        data["frequency"] = round(raw["frequency"] / 100.0, 2)
    if "pac" in raw:
        data["pac"] = raw["pac"]
    if "impedance" in raw:
        data["impedance"] = raw["impedance"]
    if "e_total_low" in raw:
        high = raw.get("e_total_high", 0)
        data["e_total"] = round(((high << 16) | raw["e_total_low"]) / 10.0, 1)
    if "hours_up" in raw:
        data["pv_total_uptime"] = raw["hours_up"]
    if "op_mode" in raw:
        data["op_mode_code"] = raw["op_mode"]
        data["op_mode"] = OP_MODE_MAP.get(raw["op_mode"], "unknown")

    return data


def validate_and_clamp(data: dict[str, Any], limits: InverterLimits, serial: str = "") -> dict[str, Any]:
    """Clamp or reject physically impossible readings against inverter limits."""
    result = dict(data)
    prefix = f"[{serial}] " if serial else ""
    max_p = limits.max_power_w

    if "pac" in result:
        pac = result["pac"]
        if pac < 0:
            LOGGER.warning("%sClamping negative pac=%sW to 0W", prefix, pac)
            result["pac"] = 0
        elif max_p > 0 and pac > max_p:
            LOGGER.warning("%sClamping pac=%sW to max_power_w=%dW", prefix, pac, max_p)
            result["pac"] = max_p

    if "vac" in result:
        vac = result["vac"]
        if vac < 0 or vac > limits.max_ac_voltage_v:
            LOGGER.warning(
                "%sDropping implausible vac=%sV (allowed 0..%sV)",
                prefix,
                vac,
                limits.max_ac_voltage_v,
            )
            result.pop("vac")

    if "iac" in result and result["iac"] < 0:
        LOGGER.warning("%sClamping negative iac=%sA to 0A", prefix, result["iac"])
        result["iac"] = 0.0

    # Enforce output voltage * output current <= max_power_w
    if max_p > 0 and "vac" in result and "iac" in result:
        vac = result["vac"]
        iac = result["iac"]
        apparent = vac * iac
        if vac > 0 and apparent > max_p:
            # Floor to 2 decimals so vac * iac is guaranteed <= max_power_w
            clamped_iac = math.floor((max_p / vac) * 100.0) / 100.0
            LOGGER.warning(
                "%sOutput V*I (%.1fV * %.2fA = %.1fW) exceeds max_power_w=%dW; adjusting iac to %.2fA",
                prefix,
                vac,
                iac,
                apparent,
                max_p,
                clamped_iac,
            )
            result["iac"] = clamped_iac

    if "vpv" in result:
        vpv = result["vpv"]
        if vpv < 0 or vpv > limits.max_dc_voltage_v:
            LOGGER.warning(
                "%sDropping implausible vpv=%sV (allowed 0..%sV)",
                prefix,
                vpv,
                limits.max_dc_voltage_v,
            )
            result.pop("vpv")

    if "ipv" in result and result["ipv"] < 0:
        LOGGER.warning("%sClamping negative ipv=%sA to 0A", prefix, result["ipv"])
        result["ipv"] = 0.0

    if "frequency" in result:
        freq = result["frequency"]
        if freq < limits.frequency_min_hz or freq > limits.frequency_max_hz:
            LOGGER.warning(
                "%sDropping implausible frequency=%sHz (allowed %s..%sHz)",
                prefix,
                freq,
                limits.frequency_min_hz,
                limits.frequency_max_hz,
            )
            result.pop("frequency")

    if "temp" in result:
        temp = result["temp"]
        if temp < limits.min_temperature_c or temp > limits.max_temperature_c:
            LOGGER.warning(
                "%sDropping implausible temp=%sC (allowed %s..%sC)",
                prefix,
                temp,
                limits.min_temperature_c,
                limits.max_temperature_c,
            )
            result.pop("temp")

    if "e_today" in result:
        e_today = result["e_today"]
        if e_today < 0:
            LOGGER.warning("%sClamping negative e_today=%skWh to 0.0kWh", prefix, e_today)
            result["e_today"] = 0.0
        elif max_p > 0:
            max_daily_kwh = round((max_p * 24.0) / 1000.0, 2)
            if e_today > max_daily_kwh:
                LOGGER.warning(
                    "%sDropping implausible e_today=%skWh (exceeds theoretical max %.2fkWh/day)",
                    prefix,
                    e_today,
                    max_daily_kwh,
                )
                result.pop("e_today")

    if "e_total" in result and result["e_total"] < 0:
        LOGGER.warning("%sDropping negative e_total=%skWh", prefix, result["e_total"])
        result.pop("e_total")

    return result
