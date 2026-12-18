import struct

from app.protocol import FrameParser, build_packet, parse_frame, validate_checksum


def _make_response(ctrl: int, func: int, payload: bytes, src: int = 0x0010, dst: int = 0x0100) -> bytes:
    body = bytes([0xAA, 0x55, (src >> 8) & 0xFF, src & 0xFF, (dst >> 8) & 0xFF, dst & 0xFF, ctrl, func, len(payload)]) + payload
    checksum = sum(body) & 0xFFFF
    return body + struct.pack("!H", checksum)


def test_build_and_validate_packet():
    pkt = build_packet(0x10, 0x11, 0x02)
    assert pkt[:2] == b"\xAA\x55"
    assert pkt[5] == 0x10
    assert pkt[6:9] == bytes([0x11, 0x02, 0x00])
    assert validate_checksum(pkt) is True
    assert validate_checksum(pkt[:-1] + bytes([pkt[-1] ^ 0xFF])) is False


def test_parse_frame_extracts_fields():
    raw = _make_response(0x11, 0x82, b"\x01\x02\x03")
    frame = parse_frame(raw)
    assert frame is not None
    assert frame.ctrl == 0x11
    assert frame.func == 0x82
    assert frame.payload == b"\x01\x02\x03"


def test_frame_parser_handles_noise_fragmentation_and_back_to_back():
    f1 = _make_response(0x11, 0x82, b"abcd")
    f2 = _make_response(0x10, 0x80, b"XH3000123456")
    # Prepend garbage including stray 0xAA 0x55 false header
    stream = b"\x00\xAA\x55\xFF\x01" + f1 + b"\x99" + f2

    parser = FrameParser()
    extracted = []
    # Feed 3 bytes at a time to verify boundary handling
    for i in range(0, len(stream), 3):
        extracted.extend(parser.feed(stream[i : i + 3]))

    assert len(extracted) == 2
    assert extracted[0].payload == b"abcd"
    assert extracted[1].payload == b"XH3000123456"


def test_frame_parser_header_split_across_chunks():
    raw = _make_response(0x11, 0x82, b"\xDE\xAD")
    parser = FrameParser()
    assert parser.feed(b"\x12\xAA") == []
    frames = parser.feed(raw[1:])
    assert len(frames) == 1
    assert frames[0].payload == b"\xDE\xAD"
