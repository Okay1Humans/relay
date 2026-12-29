"""Start Relay from this folder. Needs Python 3.12 and no internet.

    python3.12 start.py [--port 5300]

Everything else is in the folder, PostgreSQL included. Data stays in `data`, so
unpacking a newer box over this one keeps it.
"""
import argparse
import hashlib
import os
import subprocess
import sys
import venv
from pathlib import Path

HERE = Path(__file__).resolve().parent


def check() -> str:
    """Compare every file with the list made when the box was packed."""
    listed = (HERE / "FILES.sha256").read_text().splitlines()
    for line in listed:
        want, name = line.split("  ", 1)
        file = HERE / name
        if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest() != want:
            raise SystemExit(f"{name} is damaged or missing. Copy the box again.")
    return hashlib.sha256("\n".join(listed).encode()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=5300)
    args = parser.parse_args()
    if sys.version_info[:2] != (3, 12):
        raise SystemExit("This box needs Python 3.12.")
    version = check()
    place, mark = HERE / "installed", HERE / "installed" / "version"
    python = place / "bin" / "python"
    fresh = not mark.exists() or mark.read_text() != version
    env = os.environ | {"RELAY_DATA_DIR": str(HERE / "data"), "RELAY_WEB_DIST": str(HERE / "web"),
                        "RELAY_PACKS_DIR": str(HERE / "packs"), "RELAY_BACKUP_DIR": str(HERE / "backups")}
    if fresh:
        print("Installing from this folder...", flush=True)
        venv.create(place, with_pip=True, clear=True)
        subprocess.run([python, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-index",
                        "--find-links", HERE / "wheels", "relay-server[box]"], check=True)
        subprocess.run([python, "-m", "relay.admin", "flights", HERE / "events.jsonl.gz"], check=True, env=env)
        mark.write_text(version)
    print(f"Relay is at http://localhost:{args.port}", flush=True)
    os.execve(python, [str(python), "-m", "uvicorn", "relay.app:create_app", "--factory", "--host", "0.0.0.0",
                       "--port", str(args.port), "--log-level", "warning"], env)


if __name__ == "__main__":
    main()
