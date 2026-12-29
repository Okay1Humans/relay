import csv
import io
from datetime import timedelta

from conftest import Organizer, Participant, answer, make_pack


def test_published_version_never_changes(client, organizer):
    pack = make_pack()
    assert organizer.upload(pack).json()["created"] is True
    assert organizer.upload(pack).json()["created"] is False
    changed = organizer.upload(pack | {"title": "Different"})
    assert (changed.status_code, changed.json()["error"]) == (409, "version_exists")
    assert organizer.upload(pack | {"title": "Different", "version": 2}).status_code == 200


def test_pack_ids_belong_to_their_uploader(client, organizer):
    pack = make_pack()
    organizer.upload(pack)
    other = Organizer(client)
    assert other.upload(pack | {"version": 2}).json()["error"] == "pack_owned"
    assert client.get(f"/api/packs/{pack['id']}/1", headers=other.headers).status_code == 404
    assert client.post("/api/challenges", headers=other.headers, json={
        "pack_id": pack["id"], "pack_version": 1, "title": "x"}).status_code == 404


def test_running_challenge_keeps_its_version(client, organizer):
    pack = make_pack()
    challenge = organizer.launch(pack)
    organizer.upload(pack | {"version": 2, "title": "New"})
    assert client.get(f"/api/challenges/{challenge['code'].lower()}").json()["pack"]["title"] == "Test pack"


def test_bad_pack_gets_readable_details(organizer):
    response = organizer.upload(make_pack(level="wizard"))
    assert response.status_code == 422
    assert response.json()["details"][0].startswith("level:")
    assert organizer.upload(make_pack(title="nul\x00")).status_code == 422


def test_full_run_and_dashboard(client, organizer):
    challenge = organizer.launch()
    sam, ana = (Participant(client, challenge["code"], n) for n in ("Sam", "Ana"))
    Participant(client, challenge["code"], "Idle")
    first = sam.sync(answer("pick", "a", timedelta(days=1)), answer("pick", "b", timedelta(days=1) - timedelta(minutes=1)))
    assert [r["correct"] for r in first.json()["results"]] == [False, True]
    assert first.json()["completed_days"] == []
    done = sam.sync(answer("count", 10.2), answer("tune", {"x": 5})).json()
    assert done["completed_days"] == ["one", "two"]
    ana.sync(answer("pick", "a"))

    board = organizer.dashboard(challenge)
    assert board["totals"] == {"joined": 3, "answered": 2, "activated": 1, "returned": 1, "completed": 1}
    pick = board["days"][0]["exercises"][0]
    assert (pick["tried"], pick["solved"], pick["first_try"], pick["stuck"], pick["avg_attempts"]) == (2, 1, 0, 1, 1.5)
    assert pick["wrong"] == [{"label": "A", "people": 2}]
    assert [d["completed"] for d in board["days"]] == [1, 1]
    assert board["sync"] == {"batches": 3, "accepted": 5, "duplicate": 0, "rejected": 0, "late": 2}
    assert board["participants"][0]["nickname"] == "Sam"


def test_future_clock_is_capped(client, organizer):
    challenge = organizer.launch()
    sam = Participant(client, challenge["code"])
    sam.sync(answer("pick", "b", -timedelta(days=400)))
    rows = client.get(f"/api/organizer/challenges/{challenge['id']}/answers.csv", headers=organizer.headers)
    row = next(csv.DictReader(io.StringIO(rows.text.lstrip("\ufeff"))))
    assert row["answered_at"] == row["received_at"]


def test_csv_neutralizes_spreadsheet_formulas(client, organizer):
    challenge = organizer.launch()
    Participant(client, challenge["code"], "=1+1").sync(answer("pick", "b"))
    text = client.get(f"/api/organizer/challenges/{challenge['id']}/answers.csv", headers=organizer.headers).text
    assert "'=1+1" in text


def test_closed_challenge_still_takes_earlier_offline_answers(client, organizer):
    challenge = organizer.launch()
    sam = Participant(client, challenge["code"])
    client.patch(f"/api/organizer/challenges/{challenge['id']}", json={"closed": True}, headers=organizer.headers)
    results = sam.sync(answer("pick", "b", timedelta(hours=1)), answer("count", 10, -timedelta(minutes=1))).json()["results"]
    assert results[0]["status"] == "accepted"
    assert results[1]["reason"] == "challenge_closed"
    late = client.post(f"/api/challenges/{challenge['code']}/join",
                       json={"id": "0" * 8 + "-0000-4000-8000-" + "0" * 12, "token": "x" * 32, "nickname": "Late"})
    assert late.json()["error"] == "challenge_closed"


def test_organizers_cannot_see_each_other(client, organizer):
    challenge = organizer.launch()
    other = Organizer(client)
    base = f"/api/organizer/challenges/{challenge['id']}"
    assert client.get(base, headers=other.headers).status_code == 404
    assert client.get(base + "/answers.csv", headers=other.headers).status_code == 404
    assert client.patch(base, json={"closed": True}, headers=other.headers).status_code == 404
    assert client.get(base).status_code == 401
    sam = Participant(client, challenge["code"])
    assert client.get(base, headers=sam.headers).status_code == 401


def test_leaving_deletes_everything(client, organizer):
    challenge = organizer.launch()
    sam = Participant(client, challenge["code"])
    sam.sync(answer("pick", "b"), answer("count", 10))
    assert client.delete("/api/me", headers=sam.headers).status_code == 204
    board = organizer.dashboard(challenge)
    assert board["totals"]["joined"] == 0 and board["sync"]["batches"] == 0
    assert sam.sync(answer("pick", "b")).status_code == 401


def test_bad_requests_are_refused(client, organizer):
    challenge = organizer.launch()
    sam = Participant(client, challenge["code"])
    assert sam.sync(answer("pick", "b") | {"id": "nope"}).status_code == 422
    assert client.post("/api/sync", content=b'{"submissions": [{"answer": NaN}]}',
                       headers=sam.headers | {"Content-Type": "application/json"}).status_code == 422
    assert organizer.upload(make_pack(summary="x" * 1_100_000)).status_code == 413
    assert client.get("/api/nothing").status_code == 404
    assert client.post("/api/organizers", json={"name": "  "}).status_code == 422


def test_invite_code(database):
    from fastapi.testclient import TestClient
    from relay.app import create_app
    with TestClient(create_app(database, invite="sésame", rate_limit="off")) as gated:
        assert gated.post("/api/organizers", json={"name": "A"}).status_code == 403
        assert gated.post("/api/organizers", json={"name": "A", "invite": "sésame"}).status_code == 201
