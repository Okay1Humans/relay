"""The Lambda function: flight events from Kinesis, each stored once in DynamoDB."""
import base64
import json
import os
from decimal import Decimal

import boto3

KINDS = {"begin", "state", "sample", "note", "end"}
_table = None


def table():
    global _table
    _table = _table or boto3.resource("dynamodb").Table(os.environ["TABLE"])
    return _table


def check(event) -> str | None:
    """Why an event cannot be stored, or None. The full rules are in server/relay/flights.py."""
    if not isinstance(event, dict) or not isinstance(event.get("flight"), str) or not event["flight"]:
        return "no flight"
    if not isinstance(event.get("n"), int) or event["n"] < 0:
        return "bad number"
    if event.get("kind") not in KINDS:
        return "unknown kind"
    if not isinstance(event.get("t"), (int, float, Decimal)) or event["t"] < 0:
        return "bad time"
    battery = event.get("battery")
    return "bad battery" if battery is not None and not 0 <= battery <= 1 else None


def handler(event, context=None):
    rows, rejected = {}, 0
    for record in event["Records"]:
        try:
            item = json.loads(base64.b64decode(record["kinesis"]["data"]), parse_float=Decimal)
        except ValueError:
            item = None
        if check(item):
            rejected += 1
            print(json.dumps({"rejected": check(item)}))
            continue
        rows[item["flight"], item["n"]] = {k: v for k, v in item.items() if v is not None}
    # (flight, n) is the key, so writing an event again leaves one copy. If this raises, Kinesis sends the batch again.
    with table().batch_writer() as batch:
        for row in rows.values():
            batch.put_item(Item=row)
    print(json.dumps({"stored": len(rows), "rejected": rejected}))
    return {"stored": len(rows), "rejected": rejected}
