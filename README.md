# Relay

[![Tests](https://github.com/Okay1Humans/relay/actions/workflows/ci.yml/badge.svg)](https://github.com/Okay1Humans/relay/actions/workflows/ci.yml)

On 19 October 2020 a drone lost its radio twice, ten minutes apart. Its settings said: no radio, land. The first time, it switched to landing a second later. The second time, it kept climbing for 24 seconds without its pilot.

Relay turns recordings like these into short challenges. You see a real flight up to the moment it went wrong, decide what happens next, and then see what did. It works on a phone with a bad connection, because the places where people fly drones often have one.

**[Try it](https://okay1humans.github.io/relay/)**, or see [the organizer's page](https://okay1humans.github.io/relay/demo) with a simulated class of 40 made-up students

![Two flights up to the moment the radio was lost](docs/front-page.png)

**Status:** the public site has the challenges and all 371 flights, and runs entirely in the visitor's browser. It has [live feature flags](https://okay1humans.github.io/relay/rollout/). Codes for groups and the organizer dashboard need the server, which is not online. No real group has used it yet.

## What we found in 371 flights

The logs report losing the radio 11 times. That number is misleading:

- 8 came after the motors had stopped, most likely from pilots switching off
- 1 came from a drone on the ground whose own sensor said it was flying
- 2 happened in the air

An automatic count would have been more than five times too high. That is why Relay places every loss by motors and height, and does not trust the "landed" flag.

## A study with 20 people

**Tap or swipe** uses the averages of a touchscreen study with 20 high school students, planned as 180 trials each. The table is in [`studies/tap_or_swipe.csv`](studies/tap_or_swipe.csv).

## Run it

Needs Python 3.12 and Node 20 or newer. PostgreSQL is included.

```bash
cd web && npm ci && npm run build
```
```bash
cd server && python3.12 -m venv .venv && .venv/bin/pip install -e ".[dev]"
```
```bash
cd server && .venv/bin/python -m relay.admin flights ../flights/events.jsonl.gz
```
```bash
cd server && .venv/bin/uvicorn relay.app:create_app --factory --port 5300
```

Then open http://localhost:5300. For a computer without internet, see [the box](box/). For a server, see [self-hosting](docs/self-hosting.md).

## Where things are

| | |
|---|---|
| [`flights/`](flights/) | From raw drone logs to events, the stream, the Spark check, the simulated drone |
| [`server/`](server/) | The API and database |
| [`web/`](web/) | The site, including the part that saves answers without a connection |
| [`packs/`](packs/) | The challenges: Lost link, Tap or swipe and AP Calculus, each in English and Chinese |
| [`site/`](site/) | Makes the public site: plain files, saved from a real server |
| [`aws/`](aws/) | The same stream for a real AWS account. Ready, not run yet |
| [`box/`](box/) | Everything in one file, for places with no internet |
| [`docs/engineering.md`](docs/engineering.md) | What was slow, what locked up, what was measured |
| [`SKILLS.md`](SKILLS.md) | Which technique is used where, and how far it was tested |

## Privacy

The public site sends no answers anywhere. They stay in the visitor's browser. A Relay server stores a nickname and answers, and asks for no name, email or birthday. "Leave and delete my data" removes a person from the server and the device.

## Credits

Flight logs: UAV-SEAD, curated by Aykut Kabaoglu, [CC BY 4.0](https://huggingface.co/datasets/jzx5496/uav-flight-anomaly-dataset). `flights/fetch.py` draws a random 371 of its 3,882 different files.

The code, tests, lessons and documentation were written with AI assistance (Claude) and directed by the project owner. No PX4 pilot has checked the drone lessons, and no teacher has reviewed the calculus. Code: MIT. Each pack states its own license.
