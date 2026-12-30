"""Feature flags: release a new feature to a few devices first, and take it back at once.

Each device gets a fixed place from 0 to 99.99 per flag, by hashing the flag's name
with the device's random id. Raising the percentage only ever adds devices, so nobody
sees a feature appear and vanish while a rollout grows. The flag's name is part of
the hash, so the same people are not always first.
"""
import hashlib

from psycopg import Connection

FLAGS = {
    "open-practice": "The front page offers practice challenges that need no join code.",
    "surprise-flight": "A button on the Flights page that opens a flight worth looking at.",
    "typo-search": "Flight search runs on Elasticsearch and forgives typing mistakes. Needs RELAY_SEARCH_URL.",
}


def place(name: str, device: str) -> float:
    return int.from_bytes(hashlib.sha256(f"{name}:{device}".encode()).digest()[:8]) % 10_000 / 100


def flags_for(conn: Connection, device: str) -> dict[str, bool]:
    percents = {r["name"]: r["percent"] for r in conn.execute("SELECT name, percent FROM feature_flags")}
    # A visitor without an id cannot be placed, so they only get what everyone gets.
    return {name: place(name, device) < percents.get(name, 0) if device else percents.get(name, 0) == 100
            for name in FLAGS}


def set_flag(conn: Connection, name: str, percent: int, note: str = "") -> None:
    if name not in FLAGS:
        raise ValueError(f"There is no flag '{name}'. Known flags: {', '.join(FLAGS)}")
    if not 0 <= percent <= 100:
        raise ValueError("The percentage goes from 0 (off) to 100 (everyone).")
    conn.execute("INSERT INTO feature_flags (name, percent) VALUES (%s, %s) "
                 "ON CONFLICT (name) DO UPDATE SET percent = excluded.percent", (name, percent))
    conn.execute("INSERT INTO flag_changes (name, percent, note) VALUES (%s, %s, %s)", (name, percent, note))
