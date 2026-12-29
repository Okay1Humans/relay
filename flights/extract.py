"""Turn PX4 flight logs into small, uniform events.

    python extract.py            raw/*.ulg -> events.jsonl.gz and quality.json

A log holds hundreds of sensor streams, and field names changed between firmware
versions. What Relay needs is short: when the flight mode, the radio links, the
failsafe flag or the landed flag changed, plus height and battery once a second.
"""
import gzip
import hashlib
import json
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from pyulog import ULog

HERE = Path(__file__).resolve().parent
MODES = {0: "Manual", 1: "Altitude", 2: "Position", 3: "Mission", 4: "Hold", 5: "Return", 10: "Acro", 12: "Descend",
         13: "Terminate", 14: "Offboard", 15: "Stabilized", 17: "Takeoff", 18: "Land", 19: "Follow", 20: "Precision land",
         21: "Orbit"}
ARMED = 2
# Newer firmware calls the ground station link by another name.
STATUS = {"mode": ["nav_state"], "armed": ["arming_state"], "failsafe": ["failsafe"], "radio_lost": ["rc_signal_lost"],
          "link_lost": ["data_link_lost", "gcs_connection_lost"]}
# The flight computer writes its reasons in plain words. Only these lines are kept.
NOTES = re.compile(r"failsafe|kill switch|control (lost|regained)|link (lost|regained)|takeoff detected|landing detected"
                   r"|low battery|critical battery", re.I)
TOPICS = ["vehicle_status", "battery_status", "vehicle_local_position", "vehicle_land_detected"]


class Unusable(Exception):
    pass


def _latest(times, values, at):
    """The value in force at each moment, or NaN before the first one."""
    index = np.searchsorted(times, at, side="right") - 1
    return np.where(index >= 0, np.asarray(values, float)[np.maximum(index, 0)], np.nan)


def _number(value, digits):
    return None if value is None or not np.isfinite(value) else round(float(value), digits)


def events(path: Path) -> list[dict]:
    try:
        log = ULog(str(path), TOPICS)
    except Exception as error:  # pyulog raises many types on damaged files
        raise Unusable("the file cannot be read") from error
    topics = {t.name: t.data for t in log.data_list if t.multi_id == 0 and len(t.data["timestamp"])}
    status = topics.get("vehicle_status")
    if status is None:
        raise Unusable("no vehicle status")
    names = {want: next((n for n in options if n in status), None) for want, options in STATUS.items()}
    if not all(names[k] for k in ("mode", "armed", "failsafe")):
        raise Unusable("status fields are missing")
    when = status["timestamp"]
    if np.any(np.diff(when.astype(np.int64)) < 0):
        raise Unusable("time runs backwards")
    armed = status[names["armed"]] == ARMED
    if not armed.any():
        raise Unusable("the motors never ran")
    start, stop = int(when[armed.argmax()]), int(log.last_timestamp)
    if (stop - start) / 1e6 < 5:
        raise Unusable("shorter than 5 seconds")

    flight = path.stem
    found = []

    def add(kind, at, **fields):
        found.append({"flight": flight, "kind": kind, "t": round((at - start) / 1e6, 2), **fields})

    parameters = log.initial_parameters
    add("begin", start, firmware=log.get_version_info_str() or "unknown", length=round((stop - start) / 1e6, 1),
        radio_action=parameters.get("NAV_RCL_ACT"), link_action=parameters.get("NAV_DLL_ACT"),
        battery_action=parameters.get("COM_LOW_BAT_ACT"),
        offboard_action=parameters.get("COM_OBL_ACT"), offboard_radio_action=parameters.get("COM_OBL_RC_ACT"),
        drone=hashlib.sha256(str(log.msg_info_dict.get("sys_uuid", "")).encode()).hexdigest()[:8],  # tells drones apart, no more
        battery_low=_number(parameters.get("BAT_LOW_THR"), 3), battery_critical=_number(parameters.get("BAT_CRIT_THR"), 3))

    landed = topics.get("vehicle_land_detected")
    on_ground = _latest(landed["timestamp"], landed["landed"], when) if landed else np.full(len(when), np.nan)
    before = None
    for i in np.flatnonzero(when >= start):
        mode = int(status[names["mode"]][i])
        now = {"mode": MODES.get(mode, f"Mode {mode}"), "armed": bool(armed[i]), "failsafe": bool(status[names["failsafe"]][i]),
               "radio_lost": bool(status[names["radio_lost"]][i]) if names["radio_lost"] else None,
               "link_lost": bool(status[names["link_lost"]][i]) if names["link_lost"] else None,
               "landed": None if np.isnan(on_ground[i]) else bool(on_ground[i])}
        if now != before:
            add("state", int(when[i]), **now)
            before = now

    seconds = np.arange(start, stop, 1_000_000)
    battery, place = topics.get("battery_status"), topics.get("vehicle_local_position")
    remaining = _latest(battery["timestamp"], battery["remaining"], seconds) if battery else None
    volts = _latest(battery["timestamp"], battery["voltage_v"], seconds) if battery else None
    height = None
    if place is not None:
        z = np.where(place["z_valid"].astype(bool), -place["z"].astype(float), np.nan)
        height = _latest(place["timestamp"], z, seconds)
        height = height - (height[np.isfinite(height)][0] if np.isfinite(height).any() else 0)
    for i, at in enumerate(seconds):
        add("sample", int(at), battery=_number(remaining[i] if battery else None, 3),
            volts=_number(volts[i] if battery else None, 2), height=_number(height[i] if height is not None else None, 2))
    for message in log.logged_messages:
        text = re.sub(r"^\[\w+\]\s*|\s*\(at t=\d+ms\)|[\t\0].*$", "", message.message).strip()
        if NOTES.search(text) and int(message.timestamp) >= start:
            add("note", int(message.timestamp), text=text)
    add("end", stop)
    found.sort(key=lambda e: e["t"])
    for n, event in enumerate(found):
        event["n"] = n  # (flight, n) names an event for good, so a repeat can be recognized
    return found


def attempt(path: Path):
    try:
        return path.stem, events(path), None
    except Unusable as reason:
        return path.stem, None, str(reason)


def main() -> None:
    paths = sorted((HERE / "raw").glob("*.ulg"))
    skipped, flights, total = Counter(), 0, 0
    with ProcessPoolExecutor(6) as pool, \
            gzip.GzipFile(HERE / "events.jsonl.gz", "wb", mtime=0) as out:
        for _, found, reason in pool.map(attempt, paths, chunksize=4):
            if reason:
                skipped[reason] += 1
                continue
            flights += 1
            total += len(found)
            out.writelines((json.dumps(e, separators=(",", ":")) + "\n").encode() for e in found)
    quality = {"files": len(paths), "flights": flights, "events": total, "skipped": dict(skipped)}
    (HERE / "quality.json").write_text(json.dumps(quality, indent=1))
    print(json.dumps(quality, indent=1))


if __name__ == "__main__":
    main()
