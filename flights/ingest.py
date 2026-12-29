"""AWS Lambda function: Kinesis records in, Relay's PostgreSQL out.

Kinesis promises to deliver at least once, so the same batch can arrive again, for
example when a function wrote its data and died before saying so. The database refuses
an event it already has, and each flight's summary is recalculated in the same
transaction, so a repeat changes nothing.
"""
import base64
import os

import psycopg
from psycopg.rows import dict_row

from relay.flights import record


def handler(event: dict, context=None) -> dict:
    records = event["Records"]
    texts = [base64.b64decode(r["kinesis"]["data"]).decode("utf-8", "replace") for r in records]
    try:
        with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as conn:
            counts = record(conn, texts)
    except psycopg.OperationalError:
        # The database is away. Naming the first record asks Kinesis to send this batch again.
        return {"batchItemFailures": [{"itemIdentifier": records[0]["kinesis"]["sequenceNumber"]}]}
    return {"batchItemFailures": [], "counts": counts}
