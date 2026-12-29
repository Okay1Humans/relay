import pytest
from fastapi.testclient import TestClient

from relay import limits
from relay.app import create_app
from relay.limits import Limiter, from_setting


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def test_bucket_empties_and_refills():
    clock = Clock()
    limiter = Limiter(clock=clock)
    ask = lambda address="1.1.1.1": limiter.wait("POST", "/api/organizers", address, "")
    assert [ask() for _ in range(11)] == [0] * 10 + [360]
    assert ask("2.2.2.2") == 0
    clock.now = 359
    assert ask() == 1
    clock.now = 360
    assert (ask(), ask()) == (0, 360)


def test_sync_is_limited_per_person_not_per_school():
    limiter = Limiter(clock=Clock())
    ask = lambda key: limiter.wait("POST", "/api/sync", "1.1.1.1", key)
    assert [ask("a") for _ in range(61)][-2:] == [0, 1]
    assert ask("b") == 0


def test_inventing_keys_does_not_escape_the_address_limit():
    limiter = Limiter(clock=Clock())
    assert sum(limiter.wait("POST", "/api/sync", "1.1.1.1", f"made-up-{i}") == 0 for i in range(1500)) == 1200


def test_ipv6_neighbors_share_a_bucket():
    limiter = Limiter(clock=Clock())
    waits = [limiter.wait("POST", "/api/organizers", f"2001:db8::{i:x}", "") for i in range(1, 12)]
    assert waits[-1] > 0
    assert limiter.wait("POST", "/api/organizers", "2001:db8:0:1::1", "") == 0


def test_memory_is_bounded(monkeypatch):
    monkeypatch.setattr(limits, "MAX_BUCKETS", 100)
    limiter = Limiter(clock=Clock())
    for i in range(1000):
        limiter.wait("GET", "/api/config", f"10.0.{i // 250}.{i % 250}", "")
        assert len(limiter.buckets) <= 100


def test_settings():
    assert from_setting("off") is None
    assert from_setting("").scale == 1 and from_setting("2.5").scale == 2.5
    for bad in ("0", "-1", "nan", "lots"):
        with pytest.raises(ValueError):
            from_setting(bad)


def test_server_says_when_to_come_back(database):
    with TestClient(create_app(database, invite="", rate_limit="0.1")) as client:
        assert client.post("/api/organizers", json={"name": "A"}).status_code == 201
        refused = client.post("/api/organizers", json={"name": "A"})
        assert refused.status_code == 429 and refused.json()["error"] == "slow_down"
        assert int(refused.headers["retry-after"]) > 3000
        assert client.get("/api/health").status_code == 200
