"""Load test: python bench/load.py [--app-dir DIR] [--out FILE]

Fills a throwaway PostgreSQL with made-up people, starts one Relay process and
measures it over HTTP. Nothing here is real usage. --app-dir points at a folder
holding another version of the `relay` package, to compare two versions.
"""
import argparse
import asyncio
import hashlib
import json
import os
import platform
import random
import statistics
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg

from throwaway import SERVER, running_relay

PACK = "ap-calculus-7-days"


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def seed(url: str, challenges: int, people: int, answers: int) -> dict:
    """Bulk-load made-up challenges, all alike, and return keys for the requests below."""
    pack = json.loads((SERVER.parent / "packs" / PACK / "pack.json").read_text(encoding="utf-8"))
    exercises = [b for d in pack["days"] for b in d["blocks"] if b["type"] in ("choice", "number")][:answers]
    now = datetime.now(timezone.utc)
    tokens = []
    with psycopg.connect(url) as conn:
        organizer = conn.execute("INSERT INTO organizers (name, key_hash) VALUES ('Load test', %s) RETURNING id",
                                 (sha("organizer"),)).fetchone()[0]
        ids = [conn.execute("INSERT INTO challenges (code, organizer_id, pack_id, pack_version, title, is_test) "
                            "VALUES (%s, %s, %s, %s, 'Load test', true) RETURNING id",
                            (f"LOAD{n:02}", organizer, PACK, pack["version"])).fetchone()[0] for n in range(challenges)]
        rows = []
        with conn.cursor().copy("COPY participants (id, challenge_id, nickname, token_hash) FROM STDIN") as copy:
            for challenge in ids:
                for n in range(people):
                    person = uuid.uuid4()
                    token = f"{person}-token"
                    copy.write_row((person, challenge, f"Made-up {n}", sha(token)))
                    rows.append(person)
                    tokens.append(token)
        # Versions before migration 003 have no challenge_id here.
        newer = conn.execute("SELECT 1 FROM information_schema.columns WHERE table_name = 'submissions' "
                             "AND column_name = 'challenge_id'").fetchone()
        with conn.cursor().copy(f"COPY submissions (id, participant_id, exercise_id, answer, correct, answered_at"
                                f"{', challenge_id' if newer else ''}) FROM STDIN") as copy:
            # Real answers from many groups arrive mixed together, so store them that way.
            mixed = [(i, n) for i in range(len(rows)) for n in range(len(exercises))]
            random.Random(1).shuffle(mixed)
            for i, n in mixed:
                person, e = rows[i], exercises[n]
                copy.write_row((uuid.uuid4(), person, e["id"], json.dumps(e["answer"]), True,
                                now - timedelta(hours=n), *([ids[i // people]] if newer else [])))
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("VACUUM ANALYZE")
    return {"tokens": tokens, "challenge": ids[0], "exercises": exercises}


class Connection:
    """One kept-open HTTP/1.1 connection. A general HTTP client under load adds
    delays of its own, larger than the server's, and would measure mostly itself."""

    def __init__(self, port: int):
        self.port, self.reader, self.writer = port, None, None

    async def request(self, method: str, url: str, headers: dict, json_body=None) -> int:
        if not self.writer:
            self.reader, self.writer = await asyncio.open_connection("127.0.0.1", self.port)
        body = json.dumps(json_body).encode() if json_body is not None else b""
        lines = [f"{method} {url} HTTP/1.1", "Host: localhost", f"Content-Length: {len(body)}",
                 "Content-Type: application/json", *[f"{k}: {v}" for k, v in headers.items()], "", ""]
        self.writer.write("\r\n".join(lines).encode() + body)
        head = (await self.reader.readuntil(b"\r\n\r\n")).decode().lower()
        await self.reader.readexactly(int(head.split("content-length: ")[1].split("\r\n")[0]))
        return int(head.split(" ")[1])

    def close(self):
        if self.writer:
            self.writer.close()


async def measure(port: int, make, seconds: float, workers: int) -> dict:
    """Each worker sends its next request as soon as the last one is answered."""
    times, failed = [], 0
    stop = time.perf_counter() + seconds

    async def work():
        nonlocal failed
        connection = Connection(port)
        while time.perf_counter() < stop:
            request = make()
            start = time.perf_counter()
            status = await connection.request(**request)
            times.append((time.perf_counter() - start) * 1000)
            failed += status >= 400
        connection.close()
    begin = time.perf_counter()
    await asyncio.gather(*[work() for _ in range(workers)])
    took = time.perf_counter() - begin
    cuts = statistics.quantiles(times, n=100)
    return {"requests": len(times), "failed": failed, "per_second": len(times) / took,
            "p50": cuts[49], "p95": cuts[94], "p99": cuts[98]}


async def run(port: int, data: dict, seconds: float, workers: int, rounds: int) -> dict:
    turn = 0

    def answer(count):
        def make():
            nonlocal turn
            turn += 1
            now = datetime.now(timezone.utc).isoformat()
            items = [{"id": str(uuid.uuid4()), "exercise_id": e["id"], "answer": e["answer"], "answered_at": now}
                     for e in data["exercises"][:count]]
            return {"method": "POST", "url": "/api/sync", "json_body": {"submissions": items},
                    "headers": {"Authorization": "Bearer " + data["tokens"][turn * 7919 % len(data["tokens"])]}}
        return make

    def get(path, key=None):
        return lambda: {"method": "GET", "url": path, "headers": {"Authorization": "Bearer " + key} if key else {}}

    cases = {
        "open a challenge": (get("/api/challenges/LOAD00"), workers),
        "send 1 answer": (answer(1), workers),
        "send 10 answers saved offline": (answer(10), workers),
        "organizer dashboard": (get(f"/api/organizer/challenges/{data['challenge']}", "organizer"), 2),
    }
    results = {}
    for name, (make, count) in cases.items():
        warm = await measure(port, make, min(1, seconds), count)
        tries = [await measure(port, make, seconds, count) for _ in range(rounds)]
        tries.sort(key=lambda t: t["p95"])
        results[name] = tries[len(tries) // 2] | {"workers": count, "p95_rounds": [round(t["p95"], 1) for t in tries],
                                                  "failed": warm["failed"] + sum(t["failed"] for t in tries)}
    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", type=Path, default=SERVER)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--challenges", type=int, default=20)
    parser.add_argument("--people", type=int, default=500, help="per challenge")
    parser.add_argument("--answers", type=int, default=20, help="already stored per person")
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--seconds", type=float, default=3)
    parser.add_argument("--rounds", type=int, default=3)
    args = parser.parse_args()
    with running_relay(args.app_dir) as (url, port):
        data = seed(url, args.challenges, args.people, args.answers)
        results = asyncio.run(run(port, data, args.seconds, args.workers, args.rounds))
    stored = args.challenges * args.people * len(data["exercises"])
    report = {"when": datetime.now(timezone.utc).isoformat(timespec="seconds"), "machine": platform.platform(), "workers": args.workers,
              "cpus": os.cpu_count(), "people": args.challenges * args.people, "stored_answers": stored,
              "seconds": args.seconds, "rounds": args.rounds, "results": results}
    print(f"{args.challenges * args.people:,} made-up people, {stored:,} stored answers")
    print(f"{'':32}{'p50 ms':>9}{'p95 ms':>9}{'p99 ms':>9}{'req/s':>9}{'failed':>8}")
    for name, r in results.items():
        print(f"{name:32}{r['p50']:>9.1f}{r['p95']:>9.1f}{r['p99']:>9.1f}{r['per_second']:>9.0f}{r['failed']:>8}")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
