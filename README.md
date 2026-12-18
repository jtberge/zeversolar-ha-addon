# Zeversolar RS485 Home Assistant OS Add-on

A Home Assistant OS Add-on (App) for locally monitoring **Zeversolar** and **Eversolar** solar inverters over RS485 (starting with RS485-to-TCP converters such as `eth2ser`, USR-TCP232, Elfin, and EW11).

> Built for the **Zeversolar TL-3000** (`XH3000` serial prefix) and compatible Eversolar/Zeversolar single-string RS485 inverters. No cloud account required.

## Features

- **Native Home Assistant OS Add-on** — add this repo as a custom repository and configure everything in the HA UI
- **Automatic MQTT Discovery** — auto-configures with the Mosquitto broker add-on (or any external MQTT broker) using a persistent `paho-mqtt` connection
- **Drop-in Energy Dashboard support** — live power (`W`), daily energy (`kWh`), and lifetime energy (`kWh`) with proper `device_class` and `state_class`
- **Full AC/DC & operational telemetry** — `vac`, `iac`, `frequency`, `vpv`, `ipv`, `temp`, `impedance`, `pv_total_uptime`, and `op_mode`
- **Smart overnight behavior**
  - Live metrics switch cleanly to `unavailable` when the inverter sleeps at night
  - Daily energy (`e_today`) resets to `0.0 kWh` at `00:00` local time and ignores stale wakeup readings
  - Lifetime energy (`e_total`) and uptime stay **always available** and strictly monotonic across restarts
- **Plausibility clamping** — configurable `max_power_w` ceiling clamps impossible `pac` readings and adjusts `iac` when `vac * iac > max_power_w` (logging warnings whenever values are clamped or rejected)
- **Multi-inverter bus ready** — discovers up to `max_inverters` (default `4`) daisy-chained on the RS485 bus
- **Read-only by design** — safe monitoring with zero configuration writes to the inverter

## Installation (Home Assistant OS)

1. In Home Assistant, go to **Settings → Add-ons (Apps) → Add-on Store**.
2. Click the **⋮** menu (top right) → **Repositories**.
3. Add: `https://github.com/jtberge/zeversolar-ha-addon`
4. Find **Zeversolar RS485 Monitor**, click **Install**, configure your RS485-to-TCP `host` and `port`, and click **Start**.

See [zeversolar_rs485/DOCS.md](zeversolar_rs485/DOCS.md) for all configuration options, sensor details, and migration notes.

## Development & Tests

```bash
cd zeversolar_rs485
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt pytest
.venv/bin/pytest
```

## Roadmap

- Direct USB-to-RS485 serial adapter support
- Dynamic `QUERY_DESCRIPTION` (`0x11/0x00`) and `QUERY_INVERTER_ID` (`0x11/0x03`) support for dual-MPPT / 3-phase inverters
- Optional non-MQTT backends (HA REST API, Prometheus, PVOutput)

## Credits & Acknowledgments

The underlying Eversolar/Zeversolar RS485 binary protocol (`0xAA 0x55`) was originally reverse-engineered and implemented in Perl by **Steve Cliffe** (2010), and later expanded by **Kayne Richens**, **solmoller**, and the `eversolar-monitor` community. This add-on is a clean Python rewrite packaged for Home Assistant OS.

## License

[MIT](LICENSE)
