import gzip
import json
import random
from collections import defaultdict
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from relay.app import create_app
from relay.flights import record
from throwaway_db import throwaway
from vehicle import Vehicle, on_radio_loss


@pytest.fixture(scope="module")
def client():
    with throwaway() as url, TestClient(create_app(url, invite="", rate_limit="off")) as client:
        yield client


def send(client, events):
    with client.app.state.pool.connection() as conn:
        return record(conn, [json.dumps(e) for e in events])


def seen(client, drone):
    return client.get(f"/api/flights/{drone.name}").json()


# --- the rules, one state at a time ---------------------------------------------

def test_a_drone_flown_by_a_computer_ignores_the_radio(client):
    drone = Vehicle("sim-offboard").arm().fly("Offboard", 3).wait(10).lose_radio().wait(20)
    assert (drone.mode, drone.height, drone.failsafe) == ("Offboard", 3, False)
    send(client, drone.log())
    page = seen(client, drone)
    assert (page["losses_air"], page["failsafes"]) == (1, [])


def test_a_drone_flown_by_hand_lands_when_the_radio_goes(client):
    drone = Vehicle("sim-by-hand").arm().fly("Stabilized", 3).wait(10).lose_radio().wait(20)
    assert (drone.mode, drone.height, drone.armed) == ("Land", 0, False)
    send(client, drone.log())
    assert seen(client, drone)["failsafes"] == ["Failsafe enabled: no RC"]


def test_with_no_radio_and_no_computer_it_comes_down():
    drone = Vehicle().arm().fly("Offboard", 3).wait(10).lose_radio().wait(5).lose_computer().wait(10)
    assert (drone.mode, drone.armed) == ("Land", False)


def test_it_comes_down_blind_without_a_position():
    drone = Vehicle().arm().fly("Offboard", 2).wait(5).lose_position().wait(10)
    assert drone.mode == "Descend" and drone.height == 0


def test_switching_off_the_radio_after_landing_is_not_an_incident(client):
    drone = Vehicle("sim-landed").arm().fly("Offboard", 2).wait(5).fly("Land", 0).wait(10).lose_radio().wait(1)
    send(client, drone.log())
    page = seen(client, drone)
    assert (page["losses_off"], page["losses_air"], page["losses_ground"]) == (1, 0, 0)


def test_a_wrong_landed_flag_does_not_turn_a_parked_drone_into_a_flying_one(client):
    """Flight 750c526f did this: on the ground, motors on, flag saying "flying"."""
    drone = Vehicle("sim-stuck-flag", landed_flag_stuck=True).arm().wait(20).lose_radio().wait(1)
    send(client, drone.log())
    page = seen(client, drone)
    assert page["states"][-1]["landed"] is False
    assert (page["losses_ground"], page["losses_air"]) == (1, 0)


# --- many random flights --------------------------------------------------------

def random_flight(seed: int) -> Vehicle:
    r = random.Random(seed)
    drone = Vehicle(f"sim-random-{seed}", radio_action=r.choice([1, 2, 3]), landed_flag_stuck=r.random() < 0.2).arm()
    for _ in range(r.randint(3, 12)):
        r.choice([lambda: drone.fly(r.choice(["Offboard", "Stabilized", "Position", "Land"]), r.uniform(0, 5)) if drone.armed else None,
                  drone.lose_radio, drone.find_radio, drone.lose_computer, drone.lose_position, drone.stop_motors,
                  lambda: None, lambda: None])()
        drone.wait(r.choice([0.5, 2, 8]))
    return drone


def test_300_random_flights_arrive_shuffled_and_repeated(client):
    r = random.Random(1)
    drones = [random_flight(seed) for seed in range(300)]
    deliveries = [e for d in drones for e in d.log()]
    total = len(deliveries)
    deliveries += r.choices(deliveries, k=total // 4)
    r.shuffle(deliveries)
    new = sum(send(client, deliveries[i:i + 700])["new"] for i in range(0, len(deliveries), 700))
    assert new == total
    with client.app.state.pool.connection() as conn:
        rows = {row["flight"]: row for row in conn.execute("SELECT * FROM flight_summaries WHERE flight LIKE 'sim-random-%%'")}
    for drone in drones:
        row = rows[drone.name]
        assert {"air": row["losses_air"], "ground": row["losses_ground"], "off": row["losses_off"]} == drone.truth, drone.name
        assert row["complete"] and row["events"] == len(drone.log())
    assert all(sum(d.truth[place] for d in drones) > 20 for place in ("air", "ground", "off"))  # every case was really met


# --- against real flights -------------------------------------------------------

@pytest.fixture(scope="module")
def real():
    flights = defaultdict(list)
    with gzip.open(Path(__file__).parent / "events.jsonl.gz", "rt") as lines:
        for line in lines:
            event = json.loads(line)
            flights[event["flight"]].append(event)
    return flights


def test_the_radio_rule_agrees_with_every_real_radio_loss(real):
    checked = 0
    for name, events in real.items():
        action = events[0]["radio_action"]
        lost = {e["n"] for e in events if e["kind"] == "note" and "control lost" in e["text"].lower()}
        said = {e["t"] for e in events if e["kind"] == "note" and e["text"] == "Failsafe enabled: no RC"}
        # The state logged with the loss may already show the reaction, so use the one before it.
        for n in lost:
            before = [e for e in events if e["kind"] == "state" and e["t"] < events[n]["t"]][-1]
            expected = on_radio_loss(before["mode"], before["armed"], action)
            assert bool(expected) == (events[n]["t"] in said), name
            checked += 1
        if not lost:
            assert not said, f"{name}: a radio failsafe without a radio loss"
    assert checked == 11


def test_flights_that_lost_only_the_ground_station_carried_on(real):
    """In 78 flights the ground station link was down. None of them blamed a failsafe on it."""
    without = [events for events in real.values() if any(e["kind"] == "state" and e["armed"] and e["link_lost"] for e in events)]
    assert len(without) == 78
    assert not any(e["kind"] == "note" and "data link" in e["text"].lower() for events in without for e in events)
