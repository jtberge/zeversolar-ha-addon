"""Eversolar / Zeversolar RS485 binary protocol framing and checksums."""

from __future__ import annotations

from dataclasses import dataclass
import struct

HEADER = b"\xAA\x55"
HEADER_LEN = 9  # 2 header + 2 src + 2 dst + 1 ctrl + 1 func + 1 payload_len
CHECKSUM_LEN = 2

OUR_ADDRESS = 0x01
START_INVERTER_ADDRESS = 0x10

CTRL_FUNC_CODES = {
    "REGISTER": {
        "OFFLINE_QUERY": (0x10, 0x00),
        "SEND_REGISTER_ADDRESS": (0x10, 0x01),
        "RE_REGISTER": (0x10, 0x04),
    },
    "READ": {
        "QUERY_DESCRIPTION": (0x11, 0x00),
        "QUERY_NORMAL_INFO": (0x11, 0x02),
        "QUERY_INVERTER_ID": (0x11, 0x03),
    },
}

# 16-bit big-endian word offsets inside QUERY_NORMAL_INFO (single-string layout)
DATA_BYTES_1_STRING = {
    "TEMP": 0,
    "E_TODAY": 1,
    "VPV": 2,
    "IPV": 3,
    "IAC": 4,
    "VAC": 5,
    "FREQUENCY": 6,
    "PAC": 7,
    "IMPEDANCE": 8,
    "E_TOTAL_HIGH": 9,
    "E_TOTAL_LOW": 10,
    "NA_2": 11,
    "HOURS_UP": 12,
    "OP_MODE": 13,
}


@dataclass(frozen=True)
class Frame:
    src: int
    dst: int
    ctrl: int
    func: int
    payload: bytes
    raw: bytes


def build_packet(destination: int, ctrl: int, func: int, payload: bytes | list[int] | None = None) -> bytes:
    """Build an Eversolar/Zeversolar RS485 frame with header and 16-bit sum checksum."""
    data = bytes(payload) if payload is not None else b""
    if len(data) > 255:
        raise ValueError(f"Payload too large: {len(data)} bytes (max 255)")

    body = bytes([
        0xAA, 0x55,              # header
        OUR_ADDRESS, 0x00,       # source address
        0x00, destination & 0xFF,  # destination address
        ctrl & 0xFF,
        func & 0xFF,
        len(data),
    ]) + data

    checksum = sum(body) & 0xFFFF
    return body + struct.pack("!H", checksum)


def validate_checksum(packet: bytes) -> bool:
    """Validate frame header, length, and 16-bit additive checksum."""
    if len(packet) < HEADER_LEN + CHECKSUM_LEN:
        return False
    if not packet.startswith(HEADER):
        return False
    expected_len = HEADER_LEN + packet[8] + CHECKSUM_LEN
    if len(packet) != expected_len:
        return False

    calc = sum(packet[:-2]) & 0xFFFF
    recv = (packet[-2] << 8) | packet[-1]
    return calc > 0 and calc == recv


def parse_frame(packet: bytes) -> Frame | None:
    """Parse a complete raw frame if valid, else return None."""
    if not validate_checksum(packet):
        return None
    src = (packet[2] << 8) | packet[3]
    dst = (packet[4] << 8) | packet[5]
    ctrl = packet[6]
    func = packet[7]
    payload_len = packet[8]
    payload = packet[HEADER_LEN : HEADER_LEN + payload_len]
    return Frame(src=src, dst=dst, ctrl=ctrl, func=func, payload=payload, raw=packet)


class FrameParser:
    """Incremental stream parser that extracts valid 0xAA 0x55 frames from arbitrary chunks."""

    def __init__(self, max_buffer: int = 2048) -> None:
        self._buf = bytearray()
        self._max_buffer = max_buffer

    def reset(self) -> None:
        self._buf.clear()

    def feed(self, data: bytes) -> list[Frame]:
        if data:
            self._buf.extend(data)
        if len(self._buf) > self._max_buffer:
            del self._buf[: len(self._buf) - self._max_buffer]

        frames: list[Frame] = []
        while True:
            start = self._buf.find(HEADER)
            if start == -1:
                # Keep trailing 0xAA in case the header spans chunk boundaries
                if self._buf.endswith(b"\xAA"):
                    self._buf = bytearray(b"\xAA")
                else:
                    self._buf.clear()
                break

            if start > 0:
                del self._buf[:start]

            if len(self._buf) < HEADER_LEN:
                break

            payload_len = self._buf[8]
            frame_len = HEADER_LEN + payload_len + CHECKSUM_LEN
            if len(self._buf) < frame_len:
                break

            candidate = bytes(self._buf[:frame_len])
            frame = parse_frame(candidate)
            if frame is not None:
                frames.append(frame)
                del self._buf[:frame_len]
            else:
                # False header or corrupt frame; advance past first byte and resync
                del self._buf[0:1]

        return frames
