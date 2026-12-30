# On AWS

`run.py` sends every real flight event through Kinesis and Lambda into DynamoDB on your own AWS account, compares the result with the file, and deletes everything it created.

**Status: ready, not run yet.** `result.json` appears here after the first real run. `test_aws.py` checks the function and the template against a stand-in, which is not the same thing.
