"""Connection pool and forward-only SQL migrations."""
import os
from importlib import resources
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

# Any fixed number: it stops two starting servers from migrating at once.
MIGRATION_LOCK = 7_325_001
_dev_server = None


def database_url() -> str:
    """DATABASE_URL if set, otherwise a private PostgreSQL in RELAY_DATA_DIR (default: server/.pgdata)."""
    global _dev_server
    if url := os.environ.get("DATABASE_URL"):
        return url
    try:
        import pgserver
    except ImportError:
        raise SystemExit("Set DATABASE_URL, or install the dev extra for a bundled PostgreSQL.")
    data = Path(os.environ.get("RELAY_DATA_DIR", Path(__file__).resolve().parents[1] / ".pgdata"))
    _dev_server = pgserver.get_server(data)
    return _dev_server.get_uri()


def stop_dev_server() -> None:
    global _dev_server
    if _dev_server:
        _dev_server.cleanup()
        _dev_server = None


def open_pool(url: str) -> ConnectionPool:
    return ConnectionPool(url, min_size=1, max_size=10, kwargs={"row_factory": dict_row}, open=True)


def migrate(pool: ConnectionPool) -> list[str]:
    files = sorted((f for f in resources.files("relay").joinpath("migrations").iterdir()
                    if f.name.endswith(".sql")), key=lambda f: f.name)
    applied = []
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (MIGRATION_LOCK,))
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations "
                     "(name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
        done = {row["name"] for row in conn.execute("SELECT name FROM schema_migrations")}
        for file in files:
            if file.name not in done:
                conn.execute(file.read_text())
                conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (file.name,))
                applied.append(file.name)
    return applied
