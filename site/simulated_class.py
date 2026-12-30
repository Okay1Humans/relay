"""A made-up class, sent through the real server, to show the organizer's dashboard in use.

Nobody here exists. The improvement between the two quizzes is an assumption written
below, so the result shows that the dashboard works and says nothing about whether
Relay teaches.
"""
import json
import random
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone

import psycopg

from relay.packs import Pack

STUDENTS = 40
STAYS = 0.93        # chance of coming back for the next day
KNOWS = (0.15, 0.6)  # a student's chance of knowing a quiz answer at the start
LEARNS = 0.2        # assumed: added to that chance by the final quiz
OFFLINE = 0.12      # share of days whose answers arrive hours later
START = datetime(2026, 12, 14, 21, 0, tzinfo=timezone.utc)
SOLUTIONS = {"limit-continuous": {"k": 3}, "derivative-secant": {"h": 0.05}, "use-box": {"x": 2},
             "integral-riemann": {"n": 54}, "volume-target": {"b": 8}, "de-half-life": {"k": 0.138}}


def run(url: str, port: int, name: str) -> tuple[dict, list[dict]]:
    rng = random.Random(40)

    def call(path, body=None, key=None):
        request = urllib.request.Request(f"http://127.0.0.1:{port}/api{path}", None if body is None else json.dumps(body).encode(),
                                         {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})})
        return json.load(urllib.request.urlopen(request))

    key = call("/organizers", {"name": "Simulated class"})["key"]
    version = next(p["version"] for p in call("/organizer", key=key)["packs"] if p["pack_id"] == name)
    challenge = call("/challenges", {"pack_id": name, "pack_version": version, "title": "Simulated class", "is_test": True}, key)
    pack = Pack.model_validate(call(f"/challenges/{challenge['code']}")["pack"])

    def right(e):
        return SOLUTIONS[e.id] if e.type == "explore" else e.answer

    def wrong(e):
        if e.type == "choice":
            return rng.choice([o.id for o in e.options if o.id != e.answer])
        return {s.name: s.start for s in e.sliders} if e.type == "explore" else e.answer + rng.choice([-1, 1, 2])

    late = []
    for n in range(STUDENTS):
        person, token, skill = uuid.UUID(int=rng.getrandbits(128), version=4), f"{rng.getrandbits(256):064x}", rng.uniform(*KNOWS)
        call(f"/challenges/{challenge['code']}/join", {"id": str(person), "token": token, "nickname": f"Made-up {n + 1}"})
        now, sent = START + timedelta(minutes=rng.uniform(0, 240)), []

        def answer(e, value):
            nonlocal now
            now += timedelta(seconds=rng.uniform(20, 90))
            item = {"id": str(uuid.UUID(int=rng.getrandbits(128), version=4)), "exercise_id": e.id, "answer": value,
                    "answered_at": now.isoformat()}
            sent.append(item)
            return item["id"]

        def quiz(phase, chance):
            for e, when in pack.quiz_phases(person).values():
                if when == phase:
                    answer(e, right(e) if rng.random() < chance else None if rng.random() < 0.4 else wrong(e))

        quiz("before", skill)
        for i, day in enumerate(pack.days):
            if i and rng.random() > STAYS:
                break
            now = START + timedelta(days=i, minutes=rng.uniform(5, 240)) if i else now
            ids, solved = [], True
            for e in day.blocks:
                if e.type in ("text", "trace"):
                    continue
                while rng.random() > 0.35 + skill:
                    ids.append(answer(e, wrong(e)))
                    if rng.random() < 0.04:  # gives up on this one
                        solved = False
                        break
                else:
                    ids.append(answer(e, right(e)))
            if rng.random() < OFFLINE:
                late += ids
            if not solved:
                break
        else:
            quiz("after", skill + LEARNS)
        for i in range(0, len(sent), 200):
            call("/sync", {"submissions": sent[i:i + 200]}, token)
    with psycopg.connect(url) as conn:  # the server stamps arrival itself, so a made-up past has to be written directly
        conn.execute("UPDATE submissions SET received_at = answered_at + CASE WHEN id = ANY(%s::uuid[]) THEN interval '5 hours' "
                     "ELSE interval '2 seconds' END WHERE challenge_id = %s", (late, challenge["id"]))
    base = f"/organizer/challenges/{challenge['id']}"
    board = call(base, key=key)
    return board, [call(f"{base}/people/{p['id']}", key=key) for p in board["participants"]]
