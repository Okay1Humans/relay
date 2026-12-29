"""Request limits, so one visitor or script cannot use up the server.

Each (rule, caller) pair has a bucket holding up to `limit` requests that refills
over `window` seconds. Buckets live in this process, so run a single server
process, or the limits multiply by the number of processes.
"""
import hashlib
import ipaddress
import math
import re
import time
from typing import Callable, NamedTuple

MAX_BUCKETS = 50_000


class Rule(NamedTuple):
    name: str
    method: str
    path: re.Pattern
    limit: int
    window: int
    by: str  # "address", or "key" for the Authorization header


# A whole class can share one address behind school Wi-Fi, so address limits are generous.
RULES = [
    Rule("all", "", re.compile(r"/api/"), 1200, 60, "address"),
    Rule("organizer", "POST", re.compile(r"/api/organizers$"), 10, 3600, "address"),
    Rule("join", "POST", re.compile(r"/api/challenges/[^/]+/join$"), 120, 60, "address"),
    Rule("sync", "POST", re.compile(r"/api/sync$"), 60, 60, "key"),
    Rule("pack", "POST", re.compile(r"/api/packs$"), 60, 3600, "key"),
    Rule("challenge", "POST", re.compile(r"/api/challenges$"), 60, 3600, "key"),
]


def _caller(address: str) -> str:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    # One IPv6 customer usually controls a whole /64.
    return str(ipaddress.ip_network((ip, 64), strict=False)) if ip.version == 6 else address


class Limiter:
    def __init__(self, scale: float = 1, clock: Callable[[], float] = time.monotonic):
        self.scale, self.clock = scale, clock
        self.buckets: dict[tuple[str, str], tuple[float, float, float]] = {}  # tokens, last seen, full again at

    def wait(self, method: str, path: str, address: str, key: str) -> int:
        """0 when the request may go ahead, otherwise how many seconds to wait."""
        now = self.clock()
        spent = []
        for rule in RULES:
            if (rule.method and rule.method != method) or not rule.path.match(path):
                continue
            who = hashlib.sha256(key.encode()).hexdigest() if rule.by == "key" and key else _caller(address)
            size = max(1.0, rule.limit * self.scale)
            rate = size / rule.window
            tokens, seen, _ = self.buckets.get((rule.name, who), (size, now, now))
            tokens = min(size, tokens + (now - seen) * rate)
            if tokens < 1:
                return math.ceil((1 - tokens) / rate)
            spent.append(((rule.name, who), (tokens - 1, now, now + (size - tokens + 1) / rate)))
        self.buckets.update(spent)
        if len(self.buckets) > MAX_BUCKETS:
            self._forget(now)
        return 0

    def _forget(self, now: float) -> None:
        self.buckets = {k: b for k, b in self.buckets.items() if b[2] > now}
        if len(self.buckets) > MAX_BUCKETS:  # a flood of new callers: keep the most recently seen
            newest = sorted(self.buckets.items(), key=lambda item: item[1][1], reverse=True)
            self.buckets = dict(newest[:MAX_BUCKETS // 2])


def from_setting(value: str) -> Limiter | None:
    """RELAY_RATE_LIMIT: "off", or a multiplier such as 2 for twice as generous."""
    if value.strip().lower() == "off":
        return None
    scale = float(value or 1)
    if not (math.isfinite(scale) and scale > 0):
        raise ValueError("RELAY_RATE_LIMIT must be 'off' or a number above 0")
    return Limiter(scale)
