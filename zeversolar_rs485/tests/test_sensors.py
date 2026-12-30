from app.sensors import DEFAULT_ENABLED_SENSORS, SENSORS, build_sensor_config, discovery_topic


def _by_key(key: str):
    return next(s for s in SENSORS if s.key == key)


def test_default_enabled_sensors_excludes_impedance():
    assert "impedance" not in DEFAULT_ENABLED_SENSORS
    assert "pac" in DEFAULT_ENABLED_SENSORS
    assert len(DEFAULT_ENABLED_SENSORS) == len(SENSORS) - 1


def test_legacy_unique_id_and_topic_format():
    cfg = build_sensor_config(
        spec=_by_key("pac"),
        serial="XH3000123",
        base_topic="eversolar-monitor",
        manufacturer="Zeversolar",
        model="TL-3000",
    )
    assert cfg["unique_id"] == "XH3000123_pac"
    assert cfg["state_topic"] == "eversolar-monitor/XH3000123/pac"
    assert discovery_topic("XH3000123", "pac") == "homeassistant/sensor/XH3000123/pac/config"


def test_availability_policy_split():
    pac_cfg = build_sensor_config(
        spec=_by_key("pac"),
        serial="XH3000123",
        base_topic="eversolar-monitor",
        manufacturer="Zeversolar",
        model="TL-3000",
    )
    assert len(pac_cfg["availability"]) == 2
    assert any(a["topic"].endswith("/XH3000123/status") for a in pac_cfg["availability"])

    for always_on_key in ("e_today", "e_total", "pv_total_uptime"):
        cfg = build_sensor_config(
            spec=_by_key(always_on_key),
            serial="XH3000123",
            base_topic="eversolar-monitor",
            manufacturer="Zeversolar",
            model="TL-3000",
        )
        assert len(cfg["availability"]) == 1
        assert cfg["availability"][0]["topic"] == "eversolar-monitor/bridge/status"
