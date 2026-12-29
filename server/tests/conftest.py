import os
import secrets
import tempfile
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from relay.app import create_app


@pytest.fixture(scope="session")
def database():
    """Real PostgreSQL. Set TEST_DATABASE_URL (an empty database) to use your own."""
    if url := os.environ.get("TEST_DATABASE_URL"):
        yield url
        return
    import pgserver
    with tempfile.TemporaryDirectory(prefix="relay", dir="/tmp") as folder:  # short: socket paths are limited
        server = pgserver.get_server(folder, cleanup_mode="stop")
        yield server.get_uri()
        server.cleanup()


@pytest.fixture(scope="session")
def client(database):
    with TestClient(create_app(database, invite="", rate_limit="off")) as c:
        yield c


def make_pack(**changes) -> dict:
    pack = {
        "format": 1, "id": "p-" + secrets.token_hex(5), "version": 1, "title": "Test pack", "summary": "For tests.",
        "language": "en", "level": "beginner", "topics": ["testing"], "authors": ["Tester"], "license": "CC-BY-4.0",
        "days": [
            {"id": "one", "title": "One", "minutes": 5, "blocks": [
                {"type": "text", "body": "Hello"},
                {"type": "choice", "id": "pick", "prompt": "Pick b", "explain": "b.", "answer": "b",
                 "options": [{"id": "a", "text": "A"}, {"id": "b", "text": "B"}]},
                {"type": "number", "id": "count", "prompt": "How many?", "explain": "10.", "answer": 10,
                 "tolerance": 0.5}]},
            {"id": "two", "title": "Two", "minutes": 5, "blocks": [
                {"type": "explore", "id": "tune", "prompt": "Reach 20", "explain": "ok",
                 "sliders": [{"name": "x", "label": "X", "min": 0, "max": 10, "step": 1, "start": 0}],
                 "outputs": [{"name": "y", "label": "Y", "formula": "x * 4"}],
                 "goals": [{"output": "y", "min": 19, "max": 21}]}]}],
    }
    return pack | changes


class Organizer:
    def __init__(self, client, name="Org"):
        self.client = client
        self.headers = {"Authorization": "Bearer " + client.post("/api/organizers", json={"name": name}).json()["key"]}

    def upload(self, pack):
        return self.client.post("/api/packs", json=pack, headers=self.headers)

    def launch(self, pack=None, **extra) -> dict:
        pack = pack or make_pack()
        assert self.upload(pack).status_code == 200
        response = self.client.post("/api/challenges", headers=self.headers, json={
            "pack_id": pack["id"], "pack_version": pack["version"], "title": "Run", **extra})
        assert response.status_code == 201, response.text
        return response.json()

    def dashboard(self, challenge):
        return self.client.get(f"/api/organizer/challenges/{challenge['id']}", headers=self.headers).json()


class Participant:
    def __init__(self, client, code, nickname="Sam"):
        self.client, self.id, self.token = client, str(uuid.uuid4()), secrets.token_hex(32)
        self.headers = {"Authorization": "Bearer " + self.token}
        response = client.post(f"/api/challenges/{code}/join",
                               json={"id": self.id, "token": self.token, "nickname": nickname})
        assert response.status_code == 200, response.text

    def sync(self, *items):
        return self.client.post("/api/sync", json={"submissions": list(items)}, headers=self.headers)


def answer(exercise, value, ago=timedelta(0), id=None) -> dict:
    return {"id": id or str(uuid.uuid4()), "exercise_id": exercise, "answer": value,
            "answered_at": (datetime.now(timezone.utc) - ago).isoformat()}


@pytest.fixture
def organizer(client):
    return Organizer(client)
