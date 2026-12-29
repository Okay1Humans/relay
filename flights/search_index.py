"""Put the flights into Elasticsearch and measure whether it finds more than plain SQL.

    python search_index.py --elastic http://127.0.0.1:9200 [--url DATABASE_URL]

Right answers come from the structured data, not from either search engine.
"""
import argparse
import gzip
import json
import urllib.error
import urllib.request
from contextlib import nullcontext
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from relay import db
from relay.flights import record, search
from throwaway_db import throwaway

HERE = Path(__file__).resolve().parent
INDEX = "relay-flights"
# What someone might type, and the SQL condition that defines a right answer.
QUERIES = [
    ("offboard", "'Offboard' = ANY(modes)"), ("ofboard", "'Offboard' = ANY(modes)"),
    ("stabilized", "'Stabilized' = ANY(modes)"), ("stabilised", "'Stabilized' = ANY(modes)"),
    ("kill switch", "description LIKE '%%KILL SWITCH%%'"), ("kil swich", "description LIKE '%%KILL SWITCH%%'"),
    ("failsafe", "cardinality(failsafes) > 0"), ("failsave", "cardinality(failsafes) > 0"),
    ("low battery", "description LIKE '%%Low battery%%'"), ("low batery", "description LIKE '%%Low battery%%'"),
    ("radio lost air", "losses_air > 0"), ("radoi lost air", "losses_air > 0"),
    ("descend", "'Descend' = ANY(modes)"), ("decend", "'Descend' = ANY(modes)"),
]


def call(base: str, method: str, path: str, body: bytes | None = None, kind: str = "application/json"):
    request = urllib.request.Request(base + path, body, {"Content-Type": kind}, method=method)
    with urllib.request.urlopen(request, timeout=30) as reply:
        return json.load(reply)


def index(conn, base: str) -> int:
    try:
        call(base, "DELETE", f"/{INDEX}")
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise
    call(base, "PUT", f"/{INDEX}", json.dumps({"mappings": {"properties": {"description": {"type": "text"}}}}).encode())
    rows = conn.execute("SELECT flight, description FROM flight_summaries").fetchall()
    lines = "".join(json.dumps({"index": {"_id": r["flight"]}}) + "\n" + json.dumps({"description": r["description"]}) + "\n"
                    for r in rows)
    reply = call(base, "POST", f"/{INDEX}/_bulk?refresh=true", lines.encode(), "application/x-ndjson")
    assert not reply["errors"]
    return len(rows)


def score(conn, words: str, truth: set[str], elastic: str) -> tuple[float, float]:
    result = search(conn, words, "", elastic)
    assert result["engine"] == ("elasticsearch" if elastic else "postgresql")
    found = result["found"]
    # search() returns the first 100, so ask the database how many of all hits are right.
    hits = {r["flight"] for r in result["flights"]}
    right = len(hits & truth)
    if found > 100:
        right = round(right / len(hits) * found)
    return (right / found if found else 0.0), (min(1.0, right / len(truth)))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--elastic", required=True)
    parser.add_argument("--url")
    args = parser.parse_args()
    with nullcontext(args.url) if args.url else throwaway() as url:
        pool = db.open_pool(url)
        db.migrate(pool)
        with pool.connection() as conn:
            if not args.url:
                with gzip.open(HERE / "events.jsonl.gz", "rt") as lines:
                    record(conn, lines.read().splitlines())
            count = index(conn, args.elastic)
            rows = []
            for words, condition in QUERIES:
                truth = {r["flight"] for r in conn.execute(f"SELECT flight FROM flight_summaries WHERE {condition}".replace("%%", "%"))}
                rows.append({"words": words, "right_answers": len(truth),
                             **{name: dict(zip(("precision", "recall"), [round(v, 2) for v in score(conn, words, truth, server)]))
                                for name, server in (("postgresql", ""), ("elasticsearch", args.elastic))}})
        pool.close()
    mean = lambda name, key: round(sum(r[name][key] for r in rows) / len(rows), 2)
    report = {"flights": count, "queries": len(rows), **{f"{n}_{k}": mean(n, k) for n in ("postgresql", "elasticsearch")
                                                         for k in ("precision", "recall")}, "each": rows}
    (HERE / "results" / "search.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "each"}, indent=1))
    for r in rows:
        print(f"{r['words']:18}{r['right_answers']:>5}  sql {r['postgresql']}  elastic {r['elasticsearch']}")


if __name__ == "__main__":
    main()
