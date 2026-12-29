"""A Relay process with an empty PostgreSQL of its own, deleted afterwards."""
import os
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
import pgserver

SERVER = Path(__file__).resolve().parents[1]


@contextmanager
def running_relay(app_dir: Path = SERVER):
    """Yields (database url, port). app_dir holds the `relay` package to run."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="relay", dir="/tmp") as folder:  # short: socket paths are limited
        database = pgserver.get_server(folder, cleanup_mode="stop")
        url = database.get_uri()
        env = os.environ | {"DATABASE_URL": url, "RELAY_RATE_LIMIT": "off", "RELAY_INVITE_CODE": "",
                            "RELAY_PACKS_DIR": str(SERVER.parent / "packs"), "RELAY_WEB_DIST": folder}
        app = subprocess.Popen([sys.executable, "-m", "uvicorn", "relay.app:create_app", "--factory", "--app-dir",
                                str(app_dir.resolve()), "--port", str(port), "--log-level", "warning"],
                               env=env, cwd=app_dir)
        try:
            for _ in range(100):
                try:
                    if httpx.get(f"http://127.0.0.1:{port}/api/health").status_code == 200:
                        break
                except httpx.TransportError:
                    time.sleep(0.1)
            else:
                raise SystemExit("The server did not start.")
            yield url, port
        finally:
            app.terminate()
            app.wait()
            database.cleanup()
