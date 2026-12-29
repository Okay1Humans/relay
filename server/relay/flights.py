"""Real drone flights: recording their events, and answering questions about them.

A radio loss only matters if the drone was flying. The drones report many losses
that happen when a pilot switches the transmitter off after landing, and their own
"landed" flag is sometimes wrong. So each loss is placed by the motors and the height:

    off      the motors had already stopped
    ground   motors on, less than 0.3 m above the start
    air      anything else
"""
import json
import urllib.request
from typing import Annotated, Any, Literal

from psycopg import Connection
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

GROUND_HEIGHT = 0.3


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    flight: Annotated[str, Field(pattern=r"^[a-z0-9-]{4,40}$")]
    n: Annotated[int, Field(ge=0, le=1_000_000)]
    t: Annotated[float, Field(ge=0, le=1e6)]


class Begin(Event):
    kind: Literal["begin"]
    firmware: str
    length: Annotated[float, Field(gt=0)]
    drone: str | None = None
    radio_action: int | None = None
    link_action: int | None = None
    battery_action: int | None = None
    offboard_action: int | None = None
    offboard_radio_action: int | None = None
    battery_low: float | None = None
    battery_critical: float | None = None


class State(Event):
    kind: Literal["state"]
    mode: str
    armed: bool
    failsafe: bool
    radio_lost: bool | None
    link_lost: bool | None
    landed: bool | None


class Sample(Event):
    kind: Literal["sample"]
    battery: Annotated[float, Field(ge=0, le=1)] | None
    volts: Annotated[float, Field(ge=0, le=1000)] | None
    height: Annotated[float, Field(ge=-10_000, le=100_000)] | None


class Note(Event):
    kind: Literal["note"]
    text: Annotated[str, Field(min_length=1, max_length=300)]


class End(Event):
    kind: Literal["end"]


_event = TypeAdapter(Annotated[Begin | State | Sample | Note | End, Field(discriminator="kind")])

SUMMARIZE = """
INSERT INTO flight_summaries
WITH e AS (SELECT * FROM flight_events WHERE flight = ANY(%(flights)s)),
placed AS (
    -- The latest state and height known when each loss was reported. n orders events of the same moment.
    SELECT l.flight, CASE
        WHEN NOT coalesce((SELECT (s.data->>'armed')::boolean FROM e s WHERE s.flight = l.flight AND s.kind = 'state'
                           AND s.n < l.n ORDER BY s.n DESC LIMIT 1), true) THEN 'off'
        WHEN (SELECT (h.data->>'height')::float FROM e h WHERE h.flight = l.flight AND h.kind = 'sample'
              AND h.n < l.n AND h.data->>'height' IS NOT NULL ORDER BY h.n DESC LIMIT 1) < %(ground)s THEN 'ground'
        ELSE 'air' END AS place
    FROM e l WHERE l.kind = 'note' AND l.data->>'text' ILIKE '%%control lost%%'),
losses AS (
    SELECT flight, count(*) FILTER (WHERE place = 'air') AS air, count(*) FILTER (WHERE place = 'ground') AS ground,
           count(*) FILTER (WHERE place = 'off') AS off FROM placed GROUP BY flight),
facts AS (
    SELECT e.flight, bool_or(kind = 'begin') AND bool_or(kind = 'end') AND max(n) = count(*) - 1 AS complete,
           max(data->>'firmware') AS firmware, max((data->>'length')::float) AS length, count(*) AS events,
           max((data->>'height')::float) AS max_height, min((data->>'battery')::float) AS lowest_battery,
           coalesce(array_agg(DISTINCT data->>'mode' ORDER BY data->>'mode') FILTER (WHERE kind = 'state' AND (data->>'armed')::boolean), '{}') AS modes,
           coalesce(array_agg(data->>'text' ORDER BY n) FILTER (WHERE kind = 'note' AND data->>'text' ILIKE 'failsafe%%'), '{}') AS failsafes,
           coalesce(string_agg(DISTINCT data->>'text', '. ') FILTER (WHERE kind = 'note'), '') AS notes
    FROM e GROUP BY e.flight)
SELECT f.flight, f.complete, f.firmware, f.length, f.events, f.max_height, f.lowest_battery, f.modes,
       coalesce(l.air, 0), coalesce(l.ground, 0), coalesce(l.off, 0), f.failsafes,
       concat_ws('. ', array_to_string(f.modes, ', '), nullif(f.notes, ''),
                 CASE WHEN l.air > 0 THEN 'Radio lost in the air' END,
                 CASE WHEN l.ground > 0 THEN 'Radio lost on the ground' END,
                 CASE WHEN l.off > 0 THEN 'Radio off after the motors stopped' END)
FROM facts f LEFT JOIN losses l USING (flight) ORDER BY f.flight
ON CONFLICT (flight) DO UPDATE SET (complete, firmware, length, events, max_height, lowest_battery, modes, losses_air,
    losses_ground, losses_off, failsafes, description) = (excluded.complete, excluded.firmware, excluded.length,
    excluded.events, excluded.max_height, excluded.lowest_battery, excluded.modes, excluded.losses_air,
    excluded.losses_ground, excluded.losses_off, excluded.failsafes, excluded.description)
"""


def record(conn: Connection, raw: list[str]) -> dict[str, int]:
    """Store events given as JSON text. Safe to repeat, in any order; one transaction."""
    counts = {"new": 0, "repeated": 0, "rejected": 0}
    rows, rejects = {}, []
    for text in raw:
        try:
            event = _event.validate_json(text)
        except ValidationError as error:
            problem = error.errors()[0]
            rejects.append((f"{'.'.join(map(str, problem['loc'])) or 'record'}: {problem['type']}", text[:4000].replace("\0", "")))
            continue
        if (event.flight, event.n) in rows:
            counts["repeated"] += 1
        rows[event.flight, event.n] = event
    flights = sorted({flight for flight, _ in rows})
    for flight in flights:  # in a fixed order, so two writers can never wait for each other in a circle
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (flight,))
    if rows:
        # Sorted by key for the same reason.
        ordered = [rows[key] for key in sorted(rows)]
        stored = conn.execute(
            "INSERT INTO flight_events SELECT * FROM unnest(%s::text[], %s::int[], %s::text[], %s::float[], %s::jsonb[]) "
            "ON CONFLICT DO NOTHING",
            ([e.flight for e in ordered], [e.n for e in ordered], [e.kind for e in ordered], [e.t for e in ordered],
             [Jsonb(e.model_dump(exclude={"flight", "n", "t", "kind"})) for e in ordered])).rowcount
        counts["new"] = stored
        counts["repeated"] += len(rows) - stored
        if stored:
            conn.execute(SUMMARIZE, {"flights": flights, "ground": GROUND_HEIGHT})
    for reason, text in rejects:
        counts["rejected"] += 1
        conn.execute("INSERT INTO flight_rejects (reason, record) VALUES (%s, %s) ON CONFLICT DO NOTHING", (reason, text))
    return counts


COLUMNS = ("flight, firmware, length, max_height, lowest_battery, modes, losses_air, losses_ground, losses_off, failsafes")
WHERE = {"air": "losses_air > 0", "ground": "losses_ground > 0", "off": "losses_off > 0",
         "failsafe": "cardinality(failsafes) > 0", "": "true"}


def overview(conn: Connection) -> dict:
    return conn.execute(
        "SELECT count(*) AS flights, coalesce(sum(length), 0)::float / 3600 AS hours, coalesce(sum(events), 0)::int AS events, "
        "coalesce(sum(losses_air), 0)::int AS air, coalesce(sum(losses_ground), 0)::int AS ground, "
        "coalesce(sum(losses_off), 0)::int AS off, count(*) FILTER (WHERE cardinality(failsafes) > 0)::int AS failsafe, "
        "count(*) FILTER (WHERE NOT complete)::int AS incomplete, "
        "(SELECT count(*) FROM flight_rejects)::int AS rejected FROM flight_summaries").fetchone()


def _elastic(server: str, words: str) -> list[str]:
    query = {"size": 1000, "_source": False, "query": {"match": {
        "description": {"query": words, "fuzziness": "AUTO", "operator": "and"}}}}
    request = urllib.request.Request(f"{server}/relay-flights/_search", json.dumps(query).encode(),
                                     {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=2) as reply:
        return [hit["_id"] for hit in json.load(reply)["hits"]["hits"]]


def search(conn: Connection, words: str = "", where: str = "", elastic: str = "") -> dict:
    """Search flights. With Elasticsearch, small typing mistakes still match; without it, PostgreSQL answers."""
    engine, ids = "postgresql", None
    if words and elastic:
        try:
            engine, ids = "elasticsearch", _elastic(elastic, words)
        except (OSError, KeyError, ValueError):
            pass  # search being down must not take the page down
    condition, values = WHERE[where], []
    if ids is not None:
        condition += " AND flight = ANY(%s)"
        values.append(ids)
    else:
        for word in words.split()[:10]:
            condition += " AND strpos(lower(description), lower(%s)) > 0"
            values.append(word)
    order = "array_position(%s::text[], flight)" if ids is not None else (
        "losses_air DESC, cardinality(failsafes) DESC, losses_ground DESC, losses_off DESC, length DESC, flight")
    rows = conn.execute(f"SELECT {COLUMNS}, count(*) OVER ()::int AS found FROM flight_summaries WHERE {condition} "
                        f"ORDER BY {order} LIMIT 100", values + ([ids] if ids is not None else [])).fetchall()
    found = rows[0]["found"] if rows else 0
    for row in rows:
        del row["found"]
    return {"engine": engine, "found": found, "flights": rows}


def trace(conn: Connection, flight: str) -> dict[str, Any] | None:
    summary = conn.execute(f"SELECT {COLUMNS} FROM flight_summaries WHERE flight = %s", (flight,)).fetchone()
    if not summary:
        return None
    events = [{"n": r["n"], "kind": r["kind"], "t": r["t"], **r["data"]} for r in conn.execute(
        "SELECT n, kind, t, data FROM flight_events WHERE flight = %s ORDER BY n", (flight,))]
    begin = next((e for e in events if e["kind"] == "begin"), {})
    return {**summary, "radio_action": begin.get("radio_action"),
            "samples": [[e["t"], e["height"], e["battery"]] for e in events if e["kind"] == "sample"],
            "states": [{k: e[k] for k in ("t", "mode", "armed", "failsafe", "radio_lost", "landed")}
                       for e in events if e["kind"] == "state"],
            "notes": [[e["t"], e["text"]] for e in events if e["kind"] == "note"]}
