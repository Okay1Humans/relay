"""Database backups with PostgreSQL's own tools.

    python -m relay.backup create [--every HOURS]
    python -m relay.backup restore FILE --yes

Files go to RELAY_BACKUP_DIR (default: server/backups).
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg.conninfo import conninfo_to_dict

from . import db

_ENV = {"host": "PGHOST", "port": "PGPORT", "user": "PGUSER", "password": "PGPASSWORD", "dbname": "PGDATABASE",
        "sslmode": "PGSSLMODE", "sslrootcert": "PGSSLROOTCERT"}


def server_version(url: str) -> int:
    with psycopg.connect(url) as conn:
        return conn.info.server_version // 10_000


def _tool(name: str, major: int) -> str:
    """The tool of the database's own version. A newer pg_dump writes files that an older server cannot restore."""
    places = [shutil.which(name)]
    try:
        import pgserver
        places.append(str(Path(pgserver.__file__).parent / "pginstall" / "bin" / name))
    except ImportError:
        pass
    found = {}
    for place in filter(None, places):
        text = subprocess.run([place, "--version"], capture_output=True, text=True, check=True).stdout
        found.setdefault(int(re.search(r"\d+", text).group()), place)
    if major not in found:
        have = f"only version {', '.join(map(str, found))}" if found else "none"
        raise SystemExit(f"The database is PostgreSQL {major}, but {name} was found in {have}. Install the PostgreSQL {major} client tools.")
    return found[major]


def _run(name: str, *args: str, url: str, major: int) -> None:
    # Connection details go through the environment: arguments are visible to every user of the machine.
    settings = {_ENV[k]: str(v) for k, v in conninfo_to_dict(url).items() if k in _ENV and v}
    subprocess.run([_tool(name, major), *args], env=os.environ | settings, check=True)


def folder() -> Path:
    return Path(os.environ.get("RELAY_BACKUP_DIR", Path(__file__).resolve().parents[1] / "backups"))


def create(url: str, into: Path, keep: int = 14) -> Path:
    """Write one backup and drop the oldest beyond `keep`. A failed run leaves the older ones alone."""
    major = server_version(url)
    into.mkdir(parents=True, exist_ok=True, mode=0o700)
    name = datetime.now(timezone.utc).strftime("relay-%Y%m%d-%H%M%S-%f.dump")
    partial = into / (name + ".partial")
    try:
        partial.touch(mode=0o600)
        _run("pg_dump", "--format=custom", "--no-owner", "--no-privileges", f"--file={partial}", url=url, major=major)
        subprocess.run([_tool("pg_restore", major), "--list", str(partial)], check=True, stdout=subprocess.DEVNULL)
        final = partial.rename(into / name)
    finally:
        partial.unlink(missing_ok=True)
    for old in sorted(into.glob("relay-*.dump"))[:-keep]:
        old.unlink()
    return final


def restore(url: str, file: Path, into: Path) -> Path:
    """Replace the database with a backup, all or nothing. Returns a backup of what was there before."""
    if not file.is_file():
        raise SystemExit(f"There is no file {file}.")
    major = server_version(url)
    subprocess.run([_tool("pg_restore", major), "--list", str(file)], check=True, stdout=subprocess.DEVNULL)
    before = create(url, into / "before-restore")
    # Dropping the schema also removes tables that a newer version added after the backup was made.
    script = into / f".{file.name}.sql"
    try:
        script.touch(mode=0o600)
        subprocess.run([_tool("pg_restore", major), "--no-owner", "--no-privileges", f"--file={script}", str(file)], check=True)
        _run("psql", "--no-psqlrc", "--quiet", "--single-transaction", "--set=ON_ERROR_STOP=1", "--output=/dev/null",
             "--command=SET client_min_messages = warning", "--command=DROP SCHEMA public CASCADE", "--command=CREATE SCHEMA public AUTHORIZATION pg_database_owner", f"--file={script}", url=url, major=major)
    finally:
        script.unlink(missing_ok=True)
    return before


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m relay.backup")
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("create", help="write a backup")
    make.add_argument("--keep", type=int, default=14, help="how many to keep (default 14)")
    make.add_argument("--every", type=float, metavar="HOURS", help="keep running and repeat")
    back = commands.add_parser("restore", help="replace the database with a backup")
    back.add_argument("file", type=Path)
    back.add_argument("--yes", action="store_true", help="confirm that current data is replaced")
    args = parser.parse_args()
    if args.command == "create" and (args.keep < 1 or (args.every is not None and args.every <= 0)):
        parser.error("--keep and --every must be above 0")
    if args.command == "restore" and not args.yes:
        parser.error("restore replaces everything in the database. Add --yes if you mean it.")
    url = db.database_url()
    try:
        if args.command == "restore":
            print(f"Restored. What was there before is in {restore(url, args.file, folder())}")
            return
        while True:
            try:
                print(f"Saved {create(url, folder(), args.keep)}", flush=True)
            except (subprocess.CalledProcessError, OSError, psycopg.Error) as error:
                if not args.every:
                    raise SystemExit(f"Backup failed: {error}")
                print(f"Backup failed, trying again in 5 minutes: {error}", file=sys.stderr, flush=True)
                time.sleep(300)
                continue
            if not args.every:
                return
            time.sleep(args.every * 3600)
    finally:
        db.stop_dev_server()


if __name__ == "__main__":
    main()
