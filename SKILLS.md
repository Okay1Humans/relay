# Which technique is used where

"Tested" means there is a command here that would fail if it broke.

| Technique | Its job in Relay | Where | Proof | Limits |
|---|---|---|---|---|
| **Feature flags and rollouts** | Release to a percentage of devices, switch off at once, keep a history. Running on the [live site](https://okay1humans.github.io/relay/rollout/), and in the server for practice and search | `server/relay/flags.py`, `site/rollout.py` | [`site/rollout-check.json`](site/rollout-check.json), `test_flags.py` | One person operates it from the command line |
| **Profiling and optimizing a backend** | Found a missing index, a dashboard that read everybody's data, repeated decoding, and a lock-up at 64 requests | `docs/engineering.md`, `server/bench/load.py` | p95 for opening a challenge 37 to 10 ms, dashboard 151 to 47 ms | One laptop, made-up load |
| **Simulating vehicle states** | A drone that can lose radio, computer or position, or report a wrong landed flag; Relay must describe each case correctly | `flights/vehicle.py`, `test_vehicle.py` | 300 random flights; radio rule agrees with 11 of 11 real losses | A small part of PX4's rules, no physics |
| **Edge and airgapped packaging** | Relay with its own PostgreSQL in one 21 MB file. Checks every file, keeps data on reinstall | `box/` | `box/test_offline.sh` runs it with the internet blocked | The one-file box: Apple silicon Mac only so far. The Docker version runs on Linux at every push. Not a Skydio product |
| **Transaction processing** | Answers and flight events are recorded once, whatever is repeated or arrives out of order | `sync` in `app.py`, `record` in `flights.py` | 1,000 bad-network runs: 0 of 19,607 answers lost or doubled | |
| **REST** | The API behind the site | `server/relay/app.py`, `/docs` when running | `server/tests/` | |
| **Microservices** | Flight ingest is separate from the web server | `flights/ingest.py` | `flights/stream.py` | Two services that share a database |
| **Kinesis and Lambda** | A stream of flight events and the function that stores them | `flights/stream.py`, `ingest.py` | 45,883 events, 18 outages, 23 repeated batches, 0 missing | Local stand-in. A version for a real AWS account is in `aws/`, not run yet |
| **Spark** | Vibration and recording gaps from 62 million real sensor values; a second calculation of every flight summary | `flights/vibration.py`, `batch.py` | 10.3 million readings in 7 s, 25 flights confirmed with numpy; 3,339 summary values compared, 0 differences | One computer, not a cluster |
| **Elasticsearch** | Search that forgives typing mistakes, with PostgreSQL as fallback | `search` in `flights.py`, `flights/search_index.py` | 7 of 7 misspelled queries answered correctly, plain SQL 0 of 7 | 14 queries chosen by us, 371 flights |
| **Python, JavaScript, SQL, databases** | Server and flight tools; site in TypeScript and React; schema in `server/relay/migrations/` | everywhere | 133 tests | |
| **GitHub and automation** | Every push runs the tests, the bad-network runs, the stream with its Spark check, and Docker with a backup and restore | `.github/workflows/ci.yml` | [All runs](https://github.com/Okay1Humans/relay/actions/workflows/ci.yml) | |
| **Data quality and automation** | Schema for every event, bad records set aside with a reason, gaps detected, two calculations compared | `flights.py`, `extract.py`, `batch.py` | 40 damaged records added on purpose, all caught | |
| **Data visualization and internal tools** | Flight browser with curves and logs; organizer dashboard | `web/src/Flights.tsx`, `FlightChart.tsx`, `Class.tsx` | | |
