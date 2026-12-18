import struct

from app.config import InverterLimits
from app.decoder import decode_normal_info, validate_and_clamp


def _pack_words(words: list[int]) -> bytes:
    return struct.pack(f"!{len(words)}H", *words)


def test_decode_normal_info_full_payload():
    # Order: TEMP, E_TODAY, VPV, IPV, IAC, VAC, FREQ, PAC, IMPEDANCE, E_TOTAL_HI, E_TOTAL_LO, NA_2, HOURS_UP, OP_MODE
    words = [325, 1234, 3456, 45, 87, 2305, 5002, 2005, 123, 1, 0x2345, 0, 4567, 2]
    data = decode_normal_info(_pack_words(words))

    assert data["temp"] == 32.5
    assert data["e_today"] == 12.34
    assert data["vpv"] == 345.6
    assert data["ipv"] == 4.5
    assert data["iac"] == 8.7
    assert data["vac"] == 230.5
    assert data["frequency"] == 50.02
    assert data["pac"] == 2005
    assert data["impedance"] == 123
    assert data["e_total"] == round(((1 << 16) | 0x2345) / 10.0, 1)
    assert data["pv_total_uptime"] == 4567
    assert data["op_mode"] == "normal"


def test_decode_handles_truncated_and_odd_payload():
    # Only 2 words + 1 stray byte
    payload = _pack_words([250, 500]) + b"\xFF"
    data = decode_normal_info(payload)
    assert data["temp"] == 25.0
    assert data["e_today"] == 5.0
    assert "op_mode" not in data


def test_validate_clamps_power_and_vi_product():
    limits = InverterLimits(max_power_w=3500)
    data = {
        "pac": 3501,
        "vac": 230.0,
        "iac": 20.0,  # 230 * 20 = 4600W > 3500W
        "vpv": 380.0,
        "ipv": 9.0,
        "frequency": 50.0,
        "temp": 42.0,
        "e_today": 10.5,
        "e_total": 1234.5,
    }
    cleaned = validate_and_clamp(data, limits, serial="XH3000TEST")
    assert cleaned["pac"] == 3500
    assert cleaned["iac"] == 15.21
    assert cleaned["vac"] * cleaned["iac"] <= 3500.0


def test_validate_drops_implausible_values():
    limits = InverterLimits(max_power_w=3500)
    data = {
        "pac": -10,
        "vac": 999.0,
        "vpv": 1200.0,
        "frequency": 75.0,
        "temp": 250.0,
        "e_today": 500.0,
        "e_total": -1.0,
    }
    cleaned = validate_and_clamp(data, limits)
    assert cleaned["pac"] == 0
    assert "vac" not in cleaned
    assert "vpv" not in cleaned
    assert "frequency" not in cleaned
    assert "temp" not in cleaned
    assert "e_today" not in cleaned
    assert "e_total" not in cleaned


def test_validate_disabled_when_max_power_zero():
    limits = InverterLimits(max_power_w=0)
    cleaned = validate_and_clamp({"pac": 9999, "vac": 230.0, "iac": 50.0}, limits)
    assert cleaned["pac"] == 9999
    assert cleaned["iac"] == 50.0
