import pytest

from relay import admin
from relay.flags import place, set_flag

DEVICES = [f"device-{n}" for n in range(5000)]


def reached(name, percent):
    return {d for d in DEVICES if place(name, d) < percent}


def test_growing_a_rollout_never_takes_the_feature_from_anyone():
    steps = [reached("open-practice", p) for p in (0, 1, 10, 50, 100)]
    assert all(small < big for small, big in zip(steps, steps[1:]))
    assert (len(steps[0]), len(steps[-1])) == (0, len(DEVICES))


def test_a_percentage_reaches_about_that_many():
    assert len(reached("open-practice", 10)) == pytest.approx(500, abs=75)  # 3.5 standard deviations


def test_different_flags_start_with_different_people():
    both = reached("open-practice", 10) & reached("another", 10)
    assert len(both) == pytest.approx(50, abs=30)


@pytest.fixture
def config(client):
    yield lambda device="device-1": client.get("/api/config", headers={"X-Relay-Device": device}).json()
    with client.app.state.pool.connection() as conn:
        conn.execute("DELETE FROM feature_flags")


def test_rollout_and_switching_off(client, organizer, config, database, capsys):
    challenge = organizer.launch()
    assert config() == {"invite_required": False, "flags": {"open-practice": False, "surprise-flight": False, "typo-search": False},
                        "practice": []}
    admin.main(["practice", challenge["code"].lower(), "on"], database)
    assert config()["practice"] == []  # still behind the flag
    admin.main(["flag", "open-practice", "30", "--note", "first try"], database)
    seen = {d for d in DEVICES[:60] if config(d)["flags"]["open-practice"]}
    assert seen == reached("open-practice", 30) & set(DEVICES[:60]) and 0 < len(seen) < 60
    assert config("")["flags"]["open-practice"] is False
    admin.main(["flag", "open-practice", "100"], database)
    assert [(p["code"], p["title"], p["days"]) for p in config("")["practice"]] == [(challenge["code"], "Run", 2)]
    client.patch(f"/api/organizer/challenges/{challenge['id']}", json={"closed": True}, headers=organizer.headers)
    assert config()["practice"] == []
    admin.main(["flag", "open-practice", "0", "--note", "taken back"], database)
    assert config()["flags"]["open-practice"] is False
    capsys.readouterr()
    admin.main(["flags"], database)
    shown = capsys.readouterr().out
    assert shown.index("taken back") < shown.index("first try")


def test_mistyped_flags_are_refused(client, database):
    with client.app.state.pool.connection() as conn:
        for name, percent in (("open-practise", 10), ("open-practice", 101), ("open-practice", -1)):
            with pytest.raises(ValueError):
                set_flag(conn, name, percent)
    for command in (["flag", "nope", "5"], ["practice", "NOPE99", "on"]):
        with pytest.raises(SystemExit):
            admin.main(command, database)


def test_the_public_site_places_devices_the_same_way():
    """web/src/store.test.ts checks these same values against the browser's version."""
    assert [place("surprise-flight", d) for d in ("a", "device-1", "林")] == [70.63, 26.81, 60.24]
