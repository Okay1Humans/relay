import secrets
import subprocess

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from relay import backup, db


@pytest.fixture
def own(database):
    """A separate database, so restoring cannot disturb the other tests."""
    name = "backup_" + secrets.token_hex(4)
    with psycopg.connect(database, autocommit=True) as conn:
        conn.execute(f"CREATE DATABASE {name}")
    url = make_conninfo(database, dbname=name)
    pool = db.open_pool(url)
    db.migrate(pool)
    pool.close()
    yield url
    with psycopg.connect(database, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE {name} WITH (FORCE)")


def names(url):
    with psycopg.connect(url) as conn:
        return [r[0] for r in conn.execute("SELECT name FROM organizers ORDER BY id")]


def add(url, name):
    with psycopg.connect(url) as conn:
        conn.execute("INSERT INTO organizers (name, key_hash) VALUES (%s, %s)", (name, secrets.token_hex(8)))


def test_restore_brings_back_exactly_what_was_saved(own, tmp_path):
    add(own, "Ana 林")
    saved = backup.create(own, tmp_path)
    assert saved.stat().st_mode & 0o077 == 0
    with psycopg.connect(own) as conn:
        conn.execute("CREATE TABLE from_the_future (x int)")
        conn.execute("DELETE FROM organizers")
    add(own, "Later")
    before = backup.restore(own, saved, tmp_path)
    assert names(own) == ["Ana 林"]
    with psycopg.connect(own) as conn:
        assert conn.execute("SELECT to_regclass('from_the_future')").fetchone() == (None,)
    add(own, "Works again")  # id sequences came back too
    backup.restore(own, before, tmp_path)  # and the restore itself can be undone
    assert names(own) == ["Later"]
    backup.restore(own, backup.create(own, tmp_path), tmp_path)  # a restored database can be saved and restored again
    assert names(own) == ["Later"]
    assert not list(tmp_path.rglob("*.partial")) and not list(tmp_path.glob(".*"))


def test_a_damaged_file_changes_nothing(own, tmp_path):
    add(own, "Ana")
    bad = tmp_path / "bad.dump"
    bad.write_bytes(backup.create(own, tmp_path).read_bytes()[:-400])
    with pytest.raises(subprocess.CalledProcessError):
        backup.restore(own, bad, tmp_path)
    assert names(own) == ["Ana"]


def test_old_backups_are_dropped_but_never_after_a_failure(own, tmp_path):
    made = [backup.create(own, tmp_path, keep=2) for _ in range(3)]
    assert sorted(tmp_path.iterdir()) == made[1:]
    with pytest.raises(psycopg.OperationalError):
        backup.create(make_conninfo(own, dbname="missing"), tmp_path, keep=1)
    assert sorted(tmp_path.iterdir()) == made[1:]


def test_tools_of_another_version_are_refused(own, tmp_path, monkeypatch):
    """Found on GitHub's computers: pg_dump 17 saved a version 16 database in a form that version 16 could not restore."""
    monkeypatch.setattr(backup, "server_version", lambda url: 9)
    with pytest.raises(SystemExit, match="PostgreSQL 9 client tools"):
        backup.create(own, tmp_path)
    assert not list(tmp_path.iterdir())
