import json

import pytest
from fastapi.testclient import TestClient

from relay.app import create_app
from relay.flags import set_flag
from relay.flights import record


def flight(name, texts=("Manual control lost",), armed=True, height=2.0):
    base = {"flight": name}
    events = [{**base, "kind": "begin", "t": 0, "firmware": "v1.10.1", "length": 20, "radio_action": 3},
              {**base, "kind": "state", "t": 0, "mode": "Offboard", "armed": armed, "failsafe": False, "radio_lost": False,
               "link_lost": None, "landed": False},
              {**base, "kind": "sample", "t": 1, "battery": 0.8, "volts": 15.1, "height": height},
              *[{**base, "kind": "note", "t": 2, "text": text} for text in texts], {**base, "kind": "end", "t": 20}]
    return [json.dumps(e | {"n": n}) for n, e in enumerate(events)]


def store(client, texts):
    with client.app.state.pool.connection() as conn:
        return record(conn, texts)


def test_a_flight_in_pieces_is_marked_incomplete_until_it_is_whole(client):
    events = flight("pieces")
    store(client, events[:1] + events[3:])
    with client.app.state.pool.connection() as conn:
        assert conn.execute("SELECT complete FROM flight_summaries WHERE flight = 'pieces'").fetchone()["complete"] is False
    assert store(client, events) == {"new": 2, "repeated": 3, "rejected": 0}
    with client.app.state.pool.connection() as conn:
        assert conn.execute("SELECT complete FROM flight_summaries WHERE flight = 'pieces'").fetchone()["complete"] is True


def test_bad_records_are_kept_apart_and_do_not_block_good_ones(client):
    events = flight("mixed-in")
    bad = ["not json", '{"flight":"mixed-in","n":9,"kind":"sample","t":1,"battery":7,"volts":1,"height":1}', '{"a":"\\u0000"}']
    assert store(client, bad + events) == {"new": 5, "repeated": 0, "rejected": 3}
    with client.app.state.pool.connection() as conn:
        reasons = [r["reason"] for r in conn.execute("SELECT reason FROM flight_rejects WHERE record LIKE '%%mixed-in%%'")]
    assert len(reasons) == 1 and "battery" in reasons[0] and "less_than_equal" in reasons[0]


def test_searching(client):
    store(client, flight("in-the-air") + flight("on-ground", height=0.1) + flight("motors-off", armed=False)
          + flight("quiet-one", texts=()))
    find = lambda **q: {f["flight"] for f in client.get("/api/flights", params=q).json()["flights"]}
    assert "in-the-air" in find(where="air") and not {"on-ground", "motors-off", "quiet-one"} & find(where="air")
    assert "on-ground" in find(where="ground") and "motors-off" in find(where="off")
    assert "in-the-air" in find(q="OFFBOARD lost") and "quiet-one" not in find(q="OFFBOARD lost")
    assert find(q="%") == set()  # not a wildcard
    assert client.get("/api/flights", params={"where": "nowhere"}).status_code == 422
    assert client.get("/api/flights/none-such").status_code == 404
    assert client.get("/api/flights/in-the-air").json()["notes"] == [[2.0, "Manual control lost"]]


def test_search_still_answers_when_elasticsearch_is_down(database, monkeypatch):
    monkeypatch.setenv("RELAY_SEARCH_URL", "http://127.0.0.1:1")
    with TestClient(create_app(database, invite="", rate_limit="off")) as client:
        store(client, flight("still-here"))
        with client.app.state.pool.connection() as conn:
            set_flag(conn, "typo-search", 100)
        try:
            reply = client.get("/api/flights", params={"q": "offboard"}).json()
        finally:
            with client.app.state.pool.connection() as conn:
                conn.execute("DELETE FROM feature_flags")
    assert reply["engine"] == "postgresql" and "still-here" in {f["flight"] for f in reply["flights"]}
