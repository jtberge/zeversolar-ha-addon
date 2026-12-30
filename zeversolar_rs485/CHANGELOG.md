# Changelog

## 1.0.2

- Added configurable `sensors` list so users can choose which fields to publish to MQTT (default excludes `impedance`, which reports `65535` on the TL-3000).
- Cleared retained Home Assistant discovery configs for disabled sensors so removed fields disappear cleanly.
- Simplified the add-on Configuration tab to the commonly used options (advanced options remain supported with sensible defaults).

## 1.0.1

- Added 500 ms RS485 half-duplex turnaround delay between received bytes and the next outgoing request (`inter_frame_delay_s`).
- Added debug logging for raw received chunks (`RX raw`) to make checksum/framing issues visible.
- Stopped `re_register_all` early when the TCP transport disconnects mid-broadcast.

## 1.0.0

- Initial Home Assistant OS Add-on release replacing the standalone Raspberry Pi `eversolar` daemon.
- Persistent `paho-mqtt` client with Supervisor `mqtt:want` auto-configuration, LWT availability, and reconnect discovery re-publishing.
- Framed RS485 stream parser (`0xAA 0x55` sync header, payload length, checksum validation).
- Enabled all 12 sensors (`pac`, `e_today`, `e_total`, `pv_total_uptime`, `temp`, `op_mode`, `vac`, `iac`, `frequency`, `vpv`, `ipv`, `impedance`).
- Nighttime availability split: live sensors report `unavailable`; `e_today` resets to `0.0` at `00:00` local time with stale morning reading protection; `e_total` and `pv_total_uptime` stay available and monotonic (persisted in `/data/state.json`).
- Configurable spec-limit plausibility checks and clamping (`max_power_w`, `vac * iac` adjustment, voltage/frequency/temperature bounds).
- Unit test suite covering protocol, decoder/validator, state persistence, registration, and HA discovery payloads.
