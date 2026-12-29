"""Replay every flight through Kinesis and the Lambda function, on this computer.

    python stream.py [--url DATABASE_URL]

Amazon's side is played by moto, an open-source stand-in, so this needs no AWS account
and shows how the code behaves, not how fast or reliable AWS is. The delivery loop
below does what Lambda does with a Kinesis batch, and misbehaves on purpose:

    repeats     a batch is delivered again although it was saved
    outages     the database cannot be reached when a batch arrives
    bad records damaged and invalid records are mixed in
"""
import argparse
import base64
import gzip
import json
import logging
import os
import random
import time
from collections import Counter
from contextlib import nullcontext
from pathlib import Path

import boto3
import psycopg
from moto.server import ThreadedMotoServer
from psycopg.rows import dict_row

import ingest
from relay import db, flights
from throwaway_db import throwaway

HERE = Path(__file__).resolve().parent
STREAM, SHARDS, BATCH = "relay-flights", 4, 500
BAD = ['{"flight": "bad-json', '{"flight":"bad-kind","n":0,"kind":"explode","t":0}',
       '{"flight":"bad-battery","n":0,"kind":"sample","t":1,"battery":7,"volts":12,"height":1}',
       '{"flight":"bad-time","n":0,"kind":"end","t":-5}']


def produce(client, lines: list[str]) -> None:
    client.create_stream(StreamName=STREAM, ShardCount=SHARDS)
    client.get_waiter("stream_exists").wait(StreamName=STREAM)
    for i in range(0, len(lines), BATCH):
        waiting = [{"Data": line.encode(), "PartitionKey": line[11:27]} for line in lines[i:i + BATCH]]  # the flight's id
        while waiting:
            reply = client.put_records(StreamName=STREAM, Records=waiting)
            waiting = [r for r, result in zip(waiting, reply["Records"]) if "ErrorCode" in result]


def deliver(client, rng: random.Random, stats: Counter) -> None:
    good_url = os.environ["DATABASE_URL"]
    for shard in client.list_shards(StreamName=STREAM)["Shards"]:
        place = client.get_shard_iterator(StreamName=STREAM, ShardId=shard["ShardId"],
                                          ShardIteratorType="TRIM_HORIZON")["ShardIterator"]
        while True:
            reply = client.get_records(ShardIterator=place, Limit=BATCH)
            place = reply["NextShardIterator"]
            if not reply["Records"]:
                break
            event = {"Records": [{"kinesis": {"sequenceNumber": r["SequenceNumber"], "partitionKey": r["PartitionKey"],
                                              "data": base64.b64encode(r["Data"]).decode()}} for r in reply["Records"]]}
            if rng.random() < 0.15:  # the database is unreachable the first time
                os.environ["DATABASE_URL"] = "postgresql://nobody@127.0.0.1:1/none"
                assert ingest.handler(event)["batchItemFailures"], "a failed batch must be asked for again"
                os.environ["DATABASE_URL"] = good_url
                stats["database outages"] += 1
            times = 2 if rng.random() < 0.25 else 1
            stats["repeated batches"] += times - 1
            for _ in range(times):
                result = ingest.handler(event)
                assert not result["batchItemFailures"]
                stats.update(result["counts"])
            stats["batches"] += 1


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", help="use this database instead of a throwaway one")
    args = parser.parse_args()
    with gzip.open(HERE / "events.jsonl.gz", "rt") as file:
        lines = file.read().splitlines()
    rng = random.Random(7)
    mixed = list(lines)
    for i in range(40):
        mixed.insert(rng.randrange(len(mixed)), BAD[i % len(BAD)])
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    server = ThreadedMotoServer(port=0, verbose=False)
    server.start()
    host, port = server.get_host_and_port()
    client = boto3.client("kinesis", endpoint_url=f"http://127.0.0.1:{port}", region_name="us-east-1",
                          aws_access_key_id="test", aws_secret_access_key="test")
    with nullcontext(args.url) if args.url else throwaway() as url:
        os.environ["DATABASE_URL"] = url
        pool = db.open_pool(url)
        db.migrate(pool)
        pool.close()
        produce(client, mixed)
        stats, start = Counter(), time.perf_counter()
        deliver(client, rng, stats)
        took = time.perf_counter() - start
        with psycopg.connect(url, row_factory=dict_row) as conn:
            stored = conn.execute("SELECT count(*) AS n FROM flight_events").fetchone()["n"]
            overview = flights.overview(conn)
            rows = conn.execute("SELECT flight, length, events, max_height, lowest_battery, modes, losses_air, "
                                "losses_ground, losses_off, failsafes FROM flight_summaries ORDER BY flight").fetchall()
    server.stop()
    (HERE / "work").mkdir(exist_ok=True)
    (HERE / "work" / "stream_summaries.json").write_text(json.dumps(rows))
    report = {"sent": len(lines), "bad_records_added": 40, **{k.replace(" ", "_"): v for k, v in stats.items()},
              "stored": stored, "missing": len(lines) - stored, "incomplete_flights": overview["incomplete"],
              "seconds": round(took, 1), "overview": overview}
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "stream.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))
    assert stored == len(lines) and not overview["incomplete"]


if __name__ == "__main__":
    main()
