from datetime import date

from app.state import StateStore


def test_midnight_reset_and_stale_morning_guard(tmp_path):
    store = StateStore(tmp_path / "state.json")
    day1 = date(2026, 12, 18)
    day2 = date(2026, 12, 19)

    filtered = store.apply_filters(
        "XH3000ABC",
        {"e_today": 14.5, "e_total": 1000.0, "pv_total_uptime": 500},
        today=day1,
    )
    assert filtered["e_today"] == 14.5

    # Midnight rollover
    reset_serials = store.check_midnight_reset(today=day2)
    assert reset_serials == ["XH3000ABC"]
    assert store.inverters["XH3000ABC"].last_e_today == 0.0

    # Inverter wakes up briefly still reporting yesterday's total
    stale = store.apply_filters("XH3000ABC", {"e_today": 14.5}, today=day2)
    assert "e_today" not in stale

    # Inverter resets and starts fresh production
    fresh = store.apply_filters("XH3000ABC", {"e_today": 0.2}, today=day2)
    assert fresh["e_today"] == 0.2


def test_monotonic_totals_and_persistence(tmp_path):
    path = tmp_path / "state.json"
    store = StateStore(path)
    day1 = date(2026, 12, 18)

    store.apply_filters("XH3000ABC", {"e_total": 2500.5, "pv_total_uptime": 1200}, today=day1)

    reloaded = StateStore(path)
    reloaded.load()

    # Lower values from a corrupt frame must be dropped
    dropped = reloaded.apply_filters("XH3000ABC", {"e_total": 2400.0, "pv_total_uptime": 1199}, today=day1)
    assert "e_total" not in dropped
    assert "pv_total_uptime" not in dropped

    # Higher values accepted and persisted
    ok = reloaded.apply_filters("XH3000ABC", {"e_total": 2501.0, "pv_total_uptime": 1201}, today=day1)
    assert ok["e_total"] == 2501.0
    assert ok["pv_total_uptime"] == 1201
