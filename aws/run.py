"""Run the flight stream on a real AWS account, check it, and remove everything again.

    python aws/run.py

Needs AWS credentials that you set up yourself. It creates a Kinesis stream, a Lambda
function and a DynamoDB table, sends all 45,883 real flight events with some of them
repeated, compares the table with the file, and deletes what it made, also after an error.
Expect a few minutes and a cost of a few cents.
"""
import gzip
import io
import json
import random
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import boto3

HERE = Path(__file__).resolve().parent


def package() -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(HERE / "handler.py", "handler.py")
    return data.getvalue()


def send(kinesis, stream: str, lines: list[str]) -> None:
    for i in range(0, len(lines), 500):
        waiting = [{"Data": x.encode(), "PartitionKey": json.loads(x)["flight"]} for x in lines[i:i + 500]]
        while waiting:
            reply = kinesis.put_records(StreamName=stream, Records=waiting)
            waiting = [r for r, result in zip(waiting, reply["Records"]) if "ErrorCode" in result]
            if waiting:  # over a shard's limit; AWS asks for a pause
                time.sleep(0.5)


def count(dynamodb, table: str) -> int:
    pages = dynamodb.get_paginator("scan").paginate(TableName=table, Select="COUNT", ConsistentRead=True)
    return sum(p["Count"] for p in pages)


def main(session=None, wait_minutes: float = 10) -> dict:
    session = session or boto3.Session()
    s3, cf = session.client("s3"), session.client("cloudformation")
    name = f"relay-{uuid.uuid4().hex[:10]}"
    region = session.region_name
    s3.create_bucket(Bucket=name, **({} if region == "us-east-1" else {"CreateBucketConfiguration": {"LocationConstraint": region}}))
    try:
        s3.put_object(Bucket=name, Key="code.zip", Body=package())
        cf.create_stack(StackName=name, TemplateBody=(HERE / "template.yaml").read_text(), Capabilities=["CAPABILITY_IAM"],
                        Parameters=[{"ParameterKey": "CodeBucket", "ParameterValue": name}, {"ParameterKey": "CodeKey", "ParameterValue": "code.zip"}])
        cf.get_waiter("stack_create_complete").wait(StackName=name)
        out = {o["OutputKey"]: o["OutputValue"] for o in cf.describe_stacks(StackName=name)["Stacks"][0]["Outputs"]}
        lines = gzip.decompress((HERE.parent / "flights" / "events.jsonl.gz").read_bytes()).decode().splitlines()
        repeats = random.Random(1).sample(lines, 2000)
        began = time.time()
        send(session.client("kinesis"), out["Stream"], lines + repeats)
        sent = time.time() - began
        stored = 0
        while stored < len(lines) and time.time() - began < wait_minutes * 60:
            time.sleep(5)
            stored = count(session.client("dynamodb"), out["Table"])
        report = {"when": datetime.now(timezone.utc).isoformat(timespec="seconds"), "region": region, "events": len(lines), "repeated": len(repeats),
                  "stored": stored, "missing": len(lines) - stored, "seconds_to_send": round(sent, 1), "seconds_until_stored": round(time.time() - began, 1)}
        print(json.dumps(report, indent=1))
        return report
    finally:
        cf.delete_stack(StackName=name)
        cf.get_waiter("stack_delete_complete").wait(StackName=name)
        s3.delete_object(Bucket=name, Key="code.zip")
        s3.delete_bucket(Bucket=name)
        print("Everything this script created on AWS has been deleted.")


if __name__ == "__main__":
    result = main()
    (HERE / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    raise SystemExit(bool(result["missing"]))
