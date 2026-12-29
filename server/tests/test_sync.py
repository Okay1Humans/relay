"""What must stay true when the network repeats, reorders or overlaps requests."""
import random
from concurrent.futures import ThreadPoolExecutor

from conftest import Participant, answer


def test_retry_is_recorded_once(client, organizer):
    challenge = organizer.launch()
    sam = Participant(client, challenge["code"])
    item = answer("pick", "b")
    assert sam.sync(item).json()["results"][0]["status"] == "accepted"
    again = sam.sync(item, item).json()["results"]
    assert [(r["status"], r["correct"]) for r in again] == [("duplicate", True)] * 2
    board = organizer.dashboard(challenge)
    assert board["days"][0]["exercises"][0]["avg_attempts"] == 1
    assert board["sync"]["accepted"] == 1 and board["sync"]["duplicate"] == 2


def test_join_retry_is_one_person(client, organizer):
    challenge = organizer.launch()
    sam = Participant(client, challenge["code"])
    body = {"id": sam.id, "token": sam.token, "nickname": "Sam"}
    assert client.post(f"/api/challenges/{challenge['code']}/join", json=body).status_code == 200
    assert client.post(f"/api/challenges/{challenge['code']}/join", json=body | {"token": "z" * 32}).status_code == 409
    assert client.post(f"/api/challenges/{challenge['code']}/join",
                       json=body | {"id": "0" * 8 + "-0000-4000-8000-" + "1" * 12}).status_code == 409  # key in use
    assert organizer.dashboard(challenge)["totals"]["joined"] == 1


def test_reused_id_with_other_content_is_rejected(client, organizer):
    challenge = organizer.launch()
    sam, ana = Participant(client, challenge["code"]), Participant(client, challenge["code"])
    item = answer("pick", "b")
    sam.sync(item)
    assert sam.sync(item | {"answer": "a"}).json()["results"][0]["reason"] == "id_conflict"
    stolen = ana.sync(item).json()["results"][0]
    assert stolen["reason"] == "id_conflict" and "correct" not in stolen


def test_one_bad_item_does_not_block_the_rest(client, organizer):
    sam = Participant(client, organizer.launch()["code"])
    results = sam.sync(answer("ghost", 1), answer("count", "ten"), answer("pick", "b")).json()["results"]
    assert [r.get("reason", r["status"]) for r in results] == ["unknown_exercise", "bad_answer", "accepted"]


def test_same_batch_sent_at_once_is_recorded_once(client, organizer):
    challenge = organizer.launch()
    sam = Participant(client, challenge["code"])
    batch = [answer("pick", "a"), answer("pick", "b"), answer("count", 10), answer("tune", {"x": 5})]
    with ThreadPoolExecutor(8) as pool:
        replies = [r.json() for r in pool.map(lambda _: sam.sync(*batch), range(16))]
    assert all(r["completed_days"] == ["one", "two"] for r in replies)
    board = organizer.dashboard(challenge)
    assert board["sync"]["accepted"] == 4 and board["sync"]["duplicate"] == 60
    assert board["totals"]["completed"] == 1


def test_overlapping_devices_never_miss_a_completion(client, organizer):
    """Each device solves half of a day at the same moment; without the row lock both could see it unfinished."""
    challenge = organizer.launch()
    people = [Participant(client, challenge["code"]) for _ in range(15)]
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda job: job[0].sync(job[1]),
                      [(p, a) for p in people for a in (answer("pick", "b"), answer("count", 10))]))
    assert organizer.dashboard(challenge)["days"][0]["completed"] == 15


def test_random_delivery_reaches_the_same_state(client, organizer):
    """Shuffled, repeated and split deliveries of one history must agree. Seeds make failures replayable."""
    for seed in range(12):
        rng = random.Random(seed)
        challenge = organizer.launch()
        sam = Participant(client, challenge["code"])
        history = [answer("pick", "a"), answer("pick", "b"), answer("count", 3), answer("count", 10),
                   answer("tune", {"x": 2}), answer("tune", {"x": 5})]
        deliveries = history + rng.choices(history, k=8)
        rng.shuffle(deliveries)
        while deliveries:
            size = rng.randint(1, 4)
            sam.sync(*deliveries[:size])
            deliveries = deliveries[size:]
        board = organizer.dashboard(challenge)
        assert board["sync"]["accepted"] == 6, f"seed {seed}"
        assert board["totals"]["completed"] == 1, f"seed {seed}"
        assert [e["first_try"] for d in board["days"] for e in d["exercises"]] == [0, 0, 0], f"seed {seed}"


def test_more_people_at_once_than_threads(database):
    """This used to lock up: requests holding a connection waited for a thread, and the reverse."""
    import threading
    import time

    from fastapi.testclient import TestClient

    from conftest import Organizer
    from relay.app import create_app
    with TestClient(create_app(database, invite="", rate_limit="off")) as client:
        sam = Participant(client, Organizer(client).launch()["code"])
        start, gate = time.monotonic(), threading.Barrier(80)

        def send(_):
            gate.wait()
            return sam.sync(answer("pick", "a")).status_code
        with ThreadPoolExecutor(80) as pool:
            assert list(pool.map(send, range(80))) == [200] * 80
        assert time.monotonic() - start < 20  # a lock-up lasted until the 30-second timeout
