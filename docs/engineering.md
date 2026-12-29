# Engineering notes

What was measured, what was wrong, and what changed. All load here is made up and runs on one laptop (Apple M2 Pro, 10 cores), with the test client on the same machine. The numbers compare two versions with each other. They do not predict a real deployment, and none of them is real usage.

## Results

10,000 made-up people in 20 challenges, 200,000 stored answers, 16 connections that each send the next request as soon as the last is answered (2 for the dashboard). Each number is from the middle of three rounds, ranked by p95. The dashboard round is short, so its p95 rests on few requests.

| Request | p95 before | p95 after | Requests per second |
|---|---|---|---|
| Open a challenge | 37 ms | 10 ms | 543 to 2,276 |
| Send 1 answer | 32 ms | 19 ms | 626 to 1,064 |
| Send 10 answers saved offline | 97 ms | 34 ms | 272 to 594 |
| Organizer dashboard | 151 ms | 47 ms | 15 to 49 |

A first pass gave similar results, except "10 answers" before, whose p95 was 68 ms and not 97. Treat that row as roughly halved.

Raw output is in [results](results/). To measure again, in `server`:

```bash
.venv/bin/python bench/load.py
```

## What was slow

| Found with | Problem | Fix |
|---|---|---|
| `EXPLAIN ANALYZE` | Every participant request read all participants to find one key | An index on the key |
| Query plans | A dashboard read every answer on the server, not just its own challenge's | `challenge_id` stored on each answer, with an index |
| `cProfile` | A 50 KB pack was fetched, decoded and encoded again for every answer | Packs are kept in memory by content hash, already encoded |
| Counting queries | One lookup before each insert, one insert per finished day | Insert first and look up only on a conflict; one insert for all days |

## The lock-up

With 64 requests at once, the earlier version stopped answering. Some requests failed after 30 seconds with `couldn't get a connection`.

The key check, the request itself and the commit each ran as a separate step on a pool of 40 threads, while the request kept one of 10 database connections. With enough requests, 40 threads were waiting for a connection, and the 10 requests holding one were waiting for a thread. Neither could move.

A larger pool would only have raised the number needed. Now the whole request runs in one thread (`transaction` in `server/relay/app.py`), so a request holding a connection never waits for a thread. `test_more_people_at_once_than_threads` fails on the old version and passes on this one.

| 64 at once, sending 1 answer | Before | After |
|---|---|---|
| p95 | 30 s | 69 ms |
| Failed | 80 | 0 |

**A false lead:** at first the slowest requests looked worse after these fixes. The cause was the measuring tool. Its HTTP client added more delay than the server did. The load test now uses a minimal client.

## Bad networks

`bench/simulate.py` runs the real browser storage code against the real server and PostgreSQL. A simulated student answers questions while requests are lost, repeated, delayed, answered by a Wi-Fi sign-in page or refused, pages are closed mid-send, and some students have two tabs open. Afterwards the server's records must match what the student did, exactly once each.

The latest run: 1,000 scenarios, 19,607 answers, 2,045 page reloads, 379 students with two tabs, 2,604 injected faults, **0 answers lost and 0 duplicated**.

To show that the check works, it first runs with a server that lies about saving and a network that changes answer ids. It has to notice both.

Building it exposed two flaws, now fixed and tested:

- If a reply confirmed none of the answers sent, the browser resent them endlessly without a pause.
- After the key index was added, joining with a key already in use gave a server error and not a clear refusal.

Limits: the student and the browser's storage are simulated, so this does not cover a phone deleting its storage or bugs in a particular browser. The faults repeat for a scenario number, but the timing of overlapping requests can vary.

## Feature flags

New features can go to a percentage of devices and be taken back without a new release:

```bash
.venv/bin/python -m relay.admin flag open-practice 10 --note "first try"
```

A device's place comes from a hash of the flag name and a random device id, so raising the percentage never takes a feature away from someone who had it. Every change is recorded. The first flag, `open-practice`, offers chosen challenges on the front page to people who have no organizer:

```bash
.venv/bin/python -m relay.admin practice K7MPQ2 on
```

## Flights

How the drone data is streamed, checked and simulated is in [flights](../flights/). For 46 thousand events, one PostgreSQL would be enough. Kinesis, Spark and Elasticsearch are here to be learned and tested on real data, and each has one job: ordered delivery with retries, an independent second calculation, and forgiving search. Relay runs without all three.
