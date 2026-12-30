"""Checks before spending money. moto stands in for AWS here, so passing is not proof of a run on AWS."""
import base64
import gzip
import os
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

HERE = Path(__file__).resolve().parent


@pytest.fixture
def aws(monkeypatch):
    for key, value in {"AWS_ACCESS_KEY_ID": "test", "AWS_SECRET_ACCESS_KEY": "test", "AWS_DEFAULT_REGION": "us-east-1"}.items():
        monkeypatch.setenv(key, value)
    with mock_aws():
        yield boto3.Session()


def test_the_template_builds_and_the_function_stores_each_event_once(aws):
    import handler
    import run
    aws.client("s3").create_bucket(Bucket="code")
    aws.client("s3").put_object(Bucket="code", Key="code.zip", Body=run.package())
    cf = aws.client("cloudformation")
    cf.create_stack(StackName="t", TemplateBody=(HERE / "template.yaml").read_text(), Capabilities=["CAPABILITY_IAM"],
                    Parameters=[{"ParameterKey": "CodeBucket", "ParameterValue": "code"}, {"ParameterKey": "CodeKey", "ParameterValue": "code.zip"}])
    out = {o["OutputKey"]: o["OutputValue"] for o in cf.describe_stacks(StackName="t")["Stacks"][0]["Outputs"]}
    assert aws.client("kinesis").describe_stream_summary(StreamName=out["Stream"])["StreamDescriptionSummary"]["OpenShardCount"] == 2
    os.environ["TABLE"], handler._table = out["Table"], None
    lines = gzip.decompress((HERE.parent / "flights" / "events.jsonl.gz").read_bytes()).splitlines()[:1200]
    bad = [b"not json", b'{"flight":"x","n":-1,"kind":"end","t":1}', b'{"flight":"x","n":1,"kind":"sample","t":1,"battery":7}', b"[]"]
    batch = lambda items: {"Records": [{"kinesis": {"data": base64.b64encode(x).decode()}} for x in items]}
    assert handler.handler(batch(lines[:700] + bad)) == {"stored": 700, "rejected": 4}
    handler.handler(batch(lines[400:]))
    assert run.count(aws.client("dynamodb"), out["Table"]) == 1200
