# Zeversolar RS485 Monitor

Local RS485 monitoring for **Zeversolar** and **Eversolar** solar inverters (such as the Zeversolar TL-3000 / `XH3000` series) via an RS485-to-TCP converter (`eth2ser`, USR-TCP232, Elfin, EW11).

## Configuration

| Option | Default | Description |
| --- | --- | --- |
| `eth2ser_host` | *(required)* | IP/hostname of your RS485-to-TCP converter |
| `eth2ser_port` | `4000` | Raw TCP port of the converter |
| `socket_timeout` | `10` | Socket connect/read timeout in seconds |
| `poll_interval` | `10` | Seconds between normal inverter polls |
| `discovery_interval` | `600` | Seconds between RS485 bus discovery scans |
| `fail_limit` | `3` | Consecutive failed polls before marking the inverter offline |
| `max_inverters` | `4` | Maximum inverters to discover starting at address `0x10` |
| `max_power_w` | `3500` | Spec max AC output power in Watts (`0` disables power clamping) |
| `max_ac_voltage_v` | `300` | Maximum plausible AC grid voltage (V) |
| `max_dc_voltage_v` | `650` | Maximum plausible DC PV string voltage (V) |
| `max_temperature_c` | `100` | Maximum plausible inverter temperature (°C) |
| `frequency_min_hz` | `45.0` | Minimum plausible AC grid frequency (Hz) |
| `frequency_max_hz` | `65.0` | Maximum plausible AC grid frequency (Hz) |
| `inverter_manufacturer` | `Zeversolar` | Manufacturer shown in Home Assistant device info |
| `inverter_model` | `TL-3000` | Model shown in Home Assistant device info |
| `mqtt_topic_prefix` | `eversolar-monitor` | Base MQTT topic (matches legacy `eversolar-monitor` setup) |
| `ha_discovery` | `true` | Publish Home Assistant MQTT Auto-Discovery configs |
| `mqtt_host` | *(empty)* | Manual MQTT broker host (leave empty to auto-use Mosquitto add-on) |
| `mqtt_port` | `1883` | Manual MQTT broker port |
| `mqtt_user` | *(empty)* | Manual MQTT username |
| `mqtt_password` | *(empty)* | Manual MQTT password |
| `mqtt_tls` | `false` | Enable TLS for the MQTT connection |
| `log_level` | `info` | One of `debug`, `info`, `warning`, `error` |

## Sensors & Availability

| Key | Unit | Class / State Class | Nighttime Availability |
| --- | --- | --- | --- |
| `pac` | W | `power` / `measurement` | `unavailable` |
| `e_today` | kWh | `energy` / `total_increasing` | Available — resets to `0.0` at `00:00` local time |
| `e_total` | kWh | `energy` / `total_increasing` | Always available (persisted, monotonic) |
| `pv_total_uptime` | h | `duration` / `total_increasing` | Always available (persisted, monotonic) |
| `temp` | °C | `temperature` / `measurement` | `unavailable` |
| `op_mode` | — | Operating mode string | `unavailable` |
| `vac` | V | `voltage` / `measurement` | `unavailable` |
| `iac` | A | `current` / `measurement` | `unavailable` |
| `frequency` | Hz | `frequency` / `measurement` | `unavailable` |
| `vpv` | V | `voltage` / `measurement` | `unavailable` |
| `ipv` | A | `current` / `measurement` | `unavailable` |
| `impedance` | *(raw)* | Grid impedance (verify unit vs. LCD) | `unavailable` |

> **Note:** `vpv` and `ipv` use the standard Eversolar `/10.0` scaling, and `impedance` is published raw without a unit until verified against your inverter display during daylight hours.

## Plausibility Clamping

To prevent corrupt frames or transient spikes from polluting Home Assistant graphs:
- `pac` below `0` is clamped to `0`; `pac` above `max_power_w` is clamped to `max_power_w`.
- If `vac * iac > max_power_w` (with `vac > 0`), `iac` is floored to 2 decimals at `max_power_w / vac` so `V * I` never exceeds `max_power_w`.
- `vac`, `vpv`, `temp`, and `frequency` outside their configured ranges are dropped with a warning log.
- `e_today` exceeding `24 * max_power_w / 1000` kWh is rejected with a warning log.
- `e_total` and `pv_total_uptime` are strictly monotonic and never decrease.

## Migrating from the Raspberry Pi Daemon

1. Leave `mqtt_topic_prefix` set to `eversolar-monitor` — all existing `unique_id`s (`{serial}_{key}`) and device identifiers match automatically.
2. Stop and disable `eversolar.service` on the Raspberry Pi.
3. Start this add-on in Home Assistant.
4. Rotate your MQTT password if you used a default password in the old `eversolar.ini`.

## Troubleshooting

- Set `log_level: debug` to inspect raw hex payloads, decoded words, and frame parsing events.
- Check that your RS485-to-TCP converter is in **transparent raw TCP server** mode (not Modbus TCP).
- If `max_power_w` triggers warnings during normal peak sun, raise it slightly to match your inverter's AC peak rating.
