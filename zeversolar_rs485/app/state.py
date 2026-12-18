"""Persistent per-inverter state for midnight resets and monotonic totals."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
import json
import logging
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger(__name__)


@dataclass
class InverterRecord:
    serial: str
    last_e_total: float | None = None
    last_uptime: int | None = None
    last_e_today: float | None = None
    last_reset_date: str | None = None
    stale_e_today_guard: float | None = None


class StateStore:
    """Tracks known inverters and protects daily/lifetime Energy Dashboard counters."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.inverters: dict[str, InverterRecord] = {}

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            LOGGER.warning("Could not load state file %s: %s", self.path, exc)
            return

        for serial, item in raw.get("inverters", {}).items():
            self.inverters[serial] = InverterRecord(
                serial=serial,
                last_e_total=item.get("last_e_total"),
                last_uptime=item.get("last_uptime"),
                last_e_today=item.get("last_e_today"),
                last_reset_date=item.get("last_reset_date"),
                stale_e_today_guard=item.get("stale_e_today_guard"),
            )
        LOGGER.info("Loaded persistent state for %d inverter(s)", len(self.inverters))

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            payload = {"inverters": {s: asdict(r) for s, r in self.inverters.items()}}
            tmp.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
            tmp.replace(self.path)
        except OSError as exc:
            LOGGER.warning("Could not save state file %s: %s", self.path, exc)

    def ensure_inverter(self, serial: str) -> InverterRecord:
        rec = self.inverters.get(serial)
        if rec is None:
            rec = InverterRecord(serial=serial)
            self.inverters[serial] = rec
        return rec

    def check_midnight_reset(self, today: date | None = None) -> list[str]:
        """Reset e_today tracking for any inverter whose last_reset_date is not today.

        Returns the list of serials that need e_today=0.0 published.
        """
        today_str = (today or date.today()).isoformat()
        reset_serials: list[str] = []
        for serial, rec in self.inverters.items():
            if rec.last_reset_date != today_str:
                if rec.last_e_today and rec.last_e_today > 0:
                    rec.stale_e_today_guard = rec.last_e_today
                else:
                    rec.stale_e_today_guard = None
                rec.last_e_today = 0.0
                rec.last_reset_date = today_str
                reset_serials.append(serial)
        if reset_serials:
            self.save()
        return reset_serials

    def apply_filters(self, serial: str, data: dict[str, Any], today: date | None = None) -> dict[str, Any]:
        """Enforce monotonic e_total/uptime and filter stale post-midnight e_today values."""
        rec = self.ensure_inverter(serial)
        today_str = (today or date.today()).isoformat()
        out = dict(data)
        changed = False

        if rec.last_reset_date is None:
            rec.last_reset_date = today_str
            changed = True

        # Guard against stale yesterday e_today reported briefly on early morning wakeup
        if "e_today" in out:
            val = float(out["e_today"])
            if rec.stale_e_today_guard is not None:
                if val >= rec.stale_e_today_guard - 0.01 and val > 0:
                    LOGGER.info(
                        "[%s] Ignoring stale pre-reset e_today=%.2fkWh (matches yesterday's %.2fkWh)",
                        serial,
                        val,
                        rec.stale_e_today_guard,
                    )
                    out.pop("e_today")
                else:
                    # Inverter has reset its daily counter (or started producing fresh energy)
                    rec.stale_e_today_guard = None
                    rec.last_e_today = val
                    changed = True
            else:
                if rec.last_e_today is not None and val < rec.last_e_today:
                    LOGGER.warning(
                        "[%s] Ignoring non-monotonic e_today=%.2fkWh (last %.2fkWh)",
                        serial,
                        val,
                        rec.last_e_today,
                    )
                    out.pop("e_today")
                else:
                    if rec.last_e_today != val:
                        rec.last_e_today = val
                        changed = True

        if "e_total" in out:
            val = float(out["e_total"])
            if rec.last_e_total is not None and val < rec.last_e_total:
                LOGGER.warning(
                    "[%s] Ignoring non-monotonic e_total=%.1fkWh (last %.1fkWh)",
                    serial,
                    val,
                    rec.last_e_total,
                )
                out.pop("e_total")
            elif rec.last_e_total != val:
                rec.last_e_total = val
                changed = True

        if "pv_total_uptime" in out:
            val_int = int(out["pv_total_uptime"])
            if rec.last_uptime is not None and val_int < rec.last_uptime:
                LOGGER.warning(
                    "[%s] Ignoring non-monotonic pv_total_uptime=%dh (last %dh)",
                    serial,
                    val_int,
                    rec.last_uptime,
                )
                out.pop("pv_total_uptime")
            elif rec.last_uptime != val_int:
                rec.last_uptime = val_int
                changed = True

        if changed:
            self.save()

        return out
