# Requirements — Zeversolar RS485 Home Assistant OS Add-on

> **Status:** v1.0 baseline — requirements finalized from user feedback and inspection of the existing Raspberry Pi daemon.

## 1. Purpose & Background

Currently, a dedicated Raspberry Pi runs a custom Python daemon (`eversolar-1.0.0`, derived from Steve Cliffe's original 2010 Perl Eversolar monitor) that polls a **Zeversolar TL-3000** solar inverter (serial prefix `XH3000`, Eversolar-compatible RS485 protocol) over an RS485-to-TCP (`eth2ser`) converter and publishes metrics to Home Assistant via MQTT Auto-Discovery.

**Goals:**
1. Move the daemon off the Raspberry Pi onto the Home Assistant OS host as a **Home Assistant OS Add-on** (App), freeing the Pi for other applications.
2. Publish the add-on as a clean, open-source (MIT) GitHub repository (`jtberge/zeversolar-ha-addon`) so other Zeversolar/Eversolar owners can install it as a custom HA add-on repository.
3. Preserve backward compatibility with the existing MQTT entity model (`topic_prefix: eversolar-monitor`, `unique_id: {serial}_{key}`) so migrating off the Pi preserves Energy Dashboard history.
4. Credit the original Eversolar protocol research (Steve Cliffe and the `eversolar-monitor` community) while naming the project after Zeversolar (`zeversolar-ha-addon`).

## 2. Deployment Model

- **Target platform:** Home Assistant OS Add-on (custom repository installable via Settings → Add-ons / Apps → Add-on Store → Repositories).
- **Multi-architecture support:** `amd64`, `aarch64`, `armv7` via `build.yaml`.
- **Configuration:** All user-facing settings exposed through `config.yaml` options UI.
- **Supervisor integration:** Uses `mqtt:want` to auto-configure broker host/port/credentials from the Mosquitto add-on, with manual override options.
- **Persistent state:** Stores known inverter serials, last valid `e_total`, `pv_total_uptime`, and yesterday's final `e_today` in `/data/state.json` so restarts preserve overnight availability and midnight reset behavior.
- **Runtime lifecycle:** Clean `SIGTERM`/`SIGINT` handling with MQTT LWT bridge availability (`online`/`offline`).

## 3. Scope

### 3.1 In Scope (v1.0)
- **RS485-to-TCP** raw socket transport (e.g., `eth2ser`, USR-TCP232, Elfin, EW11) with proper framed reading (`0xAA 0x55` sync header, payload length, checksum validation) and automatic reconnect/backoff.
- Dynamic bus registration & discovery (`RE_REGISTER` `0x10/0x04`, `OFFLINE_QUERY` `0x10/0x00`, `SEND_REGISTER_ADDRESS` `0x10/0x01`) starting at `0x10` (configurable `max_inverters`, default `4`).
- **MQTT with Home Assistant Auto-Discovery** via a persistent `paho-mqtt` client (replacing `mosquitto_pub` subprocess calls):
  - Broker auto-config from Supervisor `mqtt` service or manual override.
  - Configurable `topic_prefix` (default `eversolar-monitor`) and honored `ha_discovery` toggle.
  - Backward-compatible `unique_id` (`{serial}_{key}`) and device metadata (`identifiers: [serial]`).
  - Re-publishes discovery configs automatically on MQTT reconnect.
- **All 12 sensors enabled by default:**
  - Energy Dashboard basics: `pac` (`W`), `e_today` (`kWh`), `e_total` (`kWh`, 32-bit word pair)
  - Operational: `temp` (`°C`), `pv_total_uptime` (`h`), `op_mode` (`standby`, `checking`, `normal`, `fault`, `permanent_fault`, `upgrade`)
  - AC/DC electrical metrics: `vac` (`V`), `iac` (`A`), `frequency` (`Hz`), `vpv` (`V`), `ipv` (`A`), `impedance` (raw value; unit unverified until daytime check)
- **Availability & overnight behavior:**
  - Live sensors (`pac`, `vac`, `iac`, `frequency`, `vpv`, `ipv`, `temp`, `impedance`, `op_mode`) use both bridge LWT and inverter availability (`{prefix}/{serial}/status`) → show **`unavailable`** when the inverter powers off at night.
  - `e_today` stays available (bound only to bridge LWT) and **resets to `0.0` at `00:00` local time** to prevent stale values from skewing daily statistics. If the inverter briefly reports yesterday's final non-zero `e_today` on early wakeup, that stale reading is ignored until it resets.
  - `e_total` and `pv_total_uptime` stay **always available** overnight (bound only to bridge LWT), persisted in `/data/state.json`, and strictly monotonic (never drop below the last valid reading).
- **Plausibility / spec-limit validation & clamping:**
  - Configurable `max_power_w` (default `3500`, `0` disables).
  - If `pac > max_power_w`, clamp `pac` to `max_power_w` (and clamp negative values to `0`), logging a warning.
  - If `vac * iac > max_power_w` (with `vac > 0`), adjust `iac = floor((max_power_w / vac) * 100) / 100` so output voltage × current never exceeds `max_power_w`, logging a warning.
  - Guard against physically impossible `vac` (`0..max_ac_voltage_v`), `vpv` (`0..max_dc_voltage_v`), `frequency` (`45..65 Hz`), `temp` (`-30..100 °C`), and absurd `e_today` spikes (`> 24 * max_power_w / 1000 kWh`), logging warnings whenever a value is clamped or rejected.
- **Read-only operation** in v1 (architecture structured so control commands could be added later behind an explicit opt-in flag).
- Properly honors all config options (`poll_interval`, `discovery_interval`, `fail_limit`, `max_power_w`, `ha_discovery`, `log_level`).
- Automated unit tests (`pytest`) covering protocol framing, decoding, clamping, midnight reset, monotonicity, registration, and HA discovery payloads.

### 3.2 Roadmap (Future)
- Direct **USB-to-RS485 serial adapter** transport (`uart` / device passthrough).
- Dynamic `QUERY_DESCRIPTION` (`0x11/0x00`) and `QUERY_INVERTER_ID` (`0x11/0x03`) support for dual-MPPT / 3-phase / auto-model detection.
- Optional additional publishers (HA REST API, Prometheus `/metrics`, PVOutput).
- Optional Ingress Web UI and opt-in inverter control commands.

### 3.3 Out of Scope
- Zeversolar cloud / ZeverCloud scraping (local-first only).
- HACS custom integration (superseded by HA OS Add-on decision).

## 4. Architecture

Clean separation of concerns inside `zeversolar_rs485/app/`:
- `config.py` — Typed config loading from `/data/options.json` + Supervisor MQTT env vars.
- `protocol.py` — Pure packet builder (`0xAA 0x55`), checksum validator, and stateful stream `FrameParser`.
- `transport.py` — Abstract `Transport` interface + `TcpTransport` (future `SerialTransport` drops in cleanly).
- `registration.py` — Bus re-registration, `OFFLINE_QUERY`, `SEND_REGISTER_ADDRESS`, serial sanitization.
- `decoder.py` — Payload decoder + plausibility/spec-limit validator & clamping.
- `state.py` — Persistent runtime state (known serials, monotonic `e_total`/`pv_total_uptime`, midnight `e_today` reset, stale morning reading guard).
- `sensors.py` — Declarative HA MQTT sensor definitions and availability policy mapping.
- `mqtt_publisher.py` — Persistent `paho-mqtt` client with LWT, reconnect discovery re-publish, and retained availability.
- `monitor.py` — Synchronous polling/discovery loop with midnight reset trigger and graceful shutdown.

## 5. Non-Functional Requirements

- **Energy Dashboard safety:** Never publish `0` to `e_total` when offline; always preserve monotonicity; reset `e_today` cleanly to `0` at `00:00` local time.
- **Security:** Never pass MQTT credentials on process command lines; never commit or log secrets; mask passwords in HA UI schema (`password`).
- **Observability:** Stdout/stderr logging with configurable level; log warnings whenever a reading is clamped or rejected.
- **Quality:** MIT License, CI workflow running `pytest` on push/PR, clear `README.md` and `DOCS.md`.

## 6. Post-Deployment Verification Items

- [ ] Confirm `vpv`, `ipv`, and `impedance` readings against the Zeversolar TL-3000 LCD during daytime (verify `/10.0` scaling for `vpv`/`ipv` and raw unit for `impedance`).
- [ ] Confirm `max_power_w` matches the TL-3000 datasheet limit (default `3500` W; set to `3000` or `3300` if preferred).
- [ ] Rotate the old MQTT password from the Pi setup and disable `eversolar.service` on the Pi after confirming Energy Dashboard continuity.
