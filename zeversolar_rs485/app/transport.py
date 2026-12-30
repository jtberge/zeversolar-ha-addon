"""Transport abstraction for RS485-to-TCP (and future USB-to-RS485 serial)."""

from __future__ import annotations

from abc import ABC, abstractmethod
import logging
import socket
import time

from .protocol import Frame, FrameParser, build_packet

LOGGER = logging.getLogger(__name__)


class Transport(ABC):
    """Abstract RS485 request/response transport."""

    @property
    @abstractmethod
    def is_connected(self) -> bool:
        """Return True when the underlying link is open."""

    @abstractmethod
    def connect(self) -> bool:
        """Attempt to open the connection once. Returns True on success."""

    @abstractmethod
    def close(self) -> None:
        """Close the underlying connection cleanly."""

    @abstractmethod
    def send_request(
        self,
        destination: int,
        ctrl: int,
        func: int,
        payload: bytes | list[int] | None = None,
        expect_response: bool = True,
    ) -> bytes | bool | None:
        """Send one framed command and optionally wait for one valid response frame."""


class TcpTransport(Transport):
    """Raw TCP socket transport for RS485-to-TCP converters (eth2ser, Elfin, EW11, USR-TCP232)."""

    def __init__(
        self,
        host: str,
        port: int,
        timeout: float = 10.0,
        response_wait_s: float = 3.0,
        settle_after_connect_s: float = 1.0,
        inter_frame_delay_s: float = 0.5,
    ) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self.response_wait_s = response_wait_s
        self.settle_after_connect_s = settle_after_connect_s
        self.inter_frame_delay_s = inter_frame_delay_s
        self._sock: socket.socket | None = None
        self._parser = FrameParser()
        self._last_rx_time: float = 0.0

    @property
    def is_connected(self) -> bool:
        return self._sock is not None

    def connect(self) -> bool:
        if self._sock is not None:
            return True
        try:
            sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
            sock.settimeout(self.timeout)
            self._sock = sock
            self._parser.reset()
            LOGGER.info("Connected to RS485-to-TCP converter %s:%d", self.host, self.port)
            if self.settle_after_connect_s > 0:
                time.sleep(self.settle_after_connect_s)
            return True
        except OSError as exc:
            LOGGER.warning("Connect to %s:%d failed: %s", self.host, self.port, exc)
            return False

    def close(self) -> None:
        sock, self._sock = self._sock, None
        self._parser.reset()
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    def _drain_stale(self) -> None:
        """Discard any stale buffered bytes left on the line before a new request."""
        if self._sock is None:
            return
        self._sock.settimeout(0.0)
        try:
            while True:
                chunk = self._sock.recv(256)
                if not chunk:
                    break
        except (BlockingIOError, InterruptedError):
            pass
        except OSError:
            self.close()
        finally:
            if self._sock is not None:
                self._sock.settimeout(self.timeout)
        self._parser.reset()

    def _read_frame(self, expected_ctrl: int, expected_funcs: tuple[int, ...]) -> Frame | None:
        if self._sock is None:
            return None
        deadline = time.monotonic() + self.response_wait_s
        while time.monotonic() < deadline:
            remaining = max(0.05, deadline - time.monotonic())
            self._sock.settimeout(remaining)
            try:
                chunk = self._sock.recv(256)
            except socket.timeout:
                break
            except OSError as exc:
                LOGGER.warning("Socket read error: %s", exc)
                self.close()
                return None

            if not chunk:
                LOGGER.warning("RS485-to-TCP converter closed the connection")
                self.close()
                return None

            self._last_rx_time = time.monotonic()
            LOGGER.debug("RX raw (%d bytes): %s", len(chunk), chunk.hex(" "))

            for frame in self._parser.feed(chunk):
                if frame.ctrl == expected_ctrl and frame.func in expected_funcs:
                    return frame
                LOGGER.debug(
                    "Ignoring unexpected frame ctrl=0x%02X func=0x%02X len=%d",
                    frame.ctrl,
                    frame.func,
                    len(frame.payload),
                )
        return None

    def send_request(
        self,
        destination: int,
        ctrl: int,
        func: int,
        payload: bytes | list[int] | None = None,
        expect_response: bool = True,
    ) -> bytes | bool | None:
        if self._sock is None:
            return None

        # Give half-duplex RS485 transceivers/converters time to turn around
        # after the last received byte before transmitting the next request.
        if self.inter_frame_delay_s > 0 and self._last_rx_time > 0:
            elapsed = time.monotonic() - self._last_rx_time
            if elapsed < self.inter_frame_delay_s:
                time.sleep(self.inter_frame_delay_s - elapsed)

        self._drain_stale()
        if self._sock is None:
            return None

        pkt = build_packet(destination, ctrl, func, payload)
        LOGGER.debug("TX %s", pkt.hex(" "))

        try:
            self._sock.settimeout(self.timeout)
            self._sock.sendall(pkt)
        except OSError as exc:
            LOGGER.warning("Socket write error: %s", exc)
            self.close()
            return None

        if not expect_response:
            return True

        # Eversolar/Zeversolar firmware replies with func | 0x80 (or echoes func on some models)
        frame = self._read_frame(expected_ctrl=ctrl, expected_funcs=(func | 0x80, func))
        if frame is None:
            LOGGER.debug("No response to ctrl=0x%02X func=0x%02X (inverter likely asleep)", ctrl, func)
            return None

        LOGGER.debug("RX payload (%d bytes): %s", len(frame.payload), frame.payload.hex(" "))
        return frame.payload
