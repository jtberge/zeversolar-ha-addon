from app.registration import clean_serial, register_one
from app.transport import Transport


class FakeTransport(Transport):
    def __init__(self, responses):
        self._responses = list(responses)

    @property
    def is_connected(self) -> bool:
        return True

    def connect(self) -> bool:
        return True

    def close(self) -> None:
        pass

    def send_request(self, destination, ctrl, func, payload=None, expect_response=True):
        if not self._responses:
            return None
        return self._responses.pop(0)


def test_clean_serial_strips_invalid_chars():
    assert clean_serial(b"XH3000\x00/123 \n!@#") == "XH3000123"


def test_register_one_success():
    fake = FakeTransport([b"XH30009999\x00\x00", b"\x06"])
    inv = register_one(fake, 0x10)
    assert inv == {"address": 0x10, "serial": "XH30009999"}


def test_register_one_rejects_bad_ack_and_empty_serial():
    assert register_one(FakeTransport([b"XH30009999", b"\x15"]), 0x10) is None
    assert register_one(FakeTransport([b"\x00\x00", b"\x06"]), 0x10) is None
