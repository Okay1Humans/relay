# Flights

`events.jsonl.gz` holds 45,883 events from 371 real flights. That is enough for everything except the first two steps.

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

| Step | What it does |
|---|---|
| `fetch.py` | Downloads 2.9 GB of raw logs, drawn at random with a fixed seed |
| `extract.py` | Reads them and keeps mode changes, links, failsafes, height, battery and the drone's own messages |
| `stream.py` | Sends every event through Kinesis to the Lambda function in `ingest.py`, with outages, repeats and damaged records |
| `batch.py` | Recalculates every summary with Spark (needs Java 17 or 21) and compares it with the stream |
| `sensors.py`, `vibration.py` | Spark over every motion-sensor reading in the raw logs, checked with numpy on 25 flights |
| `vehicle.py` | A simulated drone, for states nobody wants to cause on purpose |
| `test_vehicle.py` | Puts Relay through those states, and compares the drone's rules with the real flights |
| `search_index.py` | Loads Elasticsearch and measures it against plain SQL |
| `make_pack.py` | Writes the Lost link challenge, with every number taken from the logs |

## What the data taught us

**Status is written about once a second, messages at once.** Counting radio losses from the status field finds 3. The drones' own messages report 11.

**The "landed" flag can be wrong.** Flight `750c526f` sat at 0 m with its kill switch on for 15 seconds while the flag said it was flying.

**Recordings have holes.** Among 10.3 million motion-sensor readings, 154 of the 371 flights have at least one pause longer than 0.1 s. The drones shook more than twice as hard in the air as on the ground (0.88 against 0.38 m/s²).

## Limits

- 371 flights from 7 drones, mostly low and flown by a computer. This says nothing about drones in general.
- Two radio losses in the air are two stories, not a statistic.
- The simulated drone knows a small part of PX4's rules. Its radio rule agrees with all 11 real losses. It does not explain why flight `31b97c26` began to land.
- Kinesis is played by [moto](https://github.com/getmoto/moto) on the same computer. Nothing here has run on AWS yet; [`aws/`](../aws/) is ready to.
