"""An empty PostgreSQL that disappears afterwards."""
import tempfile
from contextlib import contextmanager

import pgserver


@contextmanager
def throwaway():
    with tempfile.TemporaryDirectory(prefix="relay", dir="/tmp") as folder:  # short: socket paths are limited
        server = pgserver.get_server(folder, cleanup_mode="stop")
        try:
            yield server.get_uri()
        finally:
            server.cleanup()
