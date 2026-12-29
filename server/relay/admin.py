"""For the person who runs the server.

    python -m relay.admin flags
    python -m relay.admin flag open-practice 10 --note "first try"
    python -m relay.admin practice K7MPQ2 on
    python -m relay.admin flights ../flights/events.jsonl.gz
"""
import argparse
import gzip
from itertools import batched
from pathlib import Path

from . import db
from .flags import FLAGS, set_flag
from .flights import record


def main(argv: list[str] | None = None, url: str | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m relay.admin")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("flags", help="show every flag and its latest changes")
    flag = commands.add_parser("flag", help="set who gets a feature; 0 switches it off")
    flag.add_argument("name")
    flag.add_argument("percent", type=int)
    flag.add_argument("--note", default="")
    practice = commands.add_parser("practice", help="offer a challenge on the front page")
    practice.add_argument("code")
    practice.add_argument("state", choices=["on", "off"])
    load = commands.add_parser("flights", help="add drone flights from a file of events")
    load.add_argument("file", type=Path)
    args = parser.parse_args(argv)
    pool = db.open_pool(url or db.database_url())
    try:
        db.migrate(pool)
        if args.command == "flights":
            total = {}
            with gzip.open(args.file, "rt", encoding="utf-8") as lines:
                for part in batched(lines, 2000):
                    with pool.connection() as conn:
                        for key, value in record(conn, list(part)).items():
                            total[key] = total.get(key, 0) + value
            print(", ".join(f"{value} {key}" for key, value in total.items()))
            return
        with pool.connection() as conn:
            if args.command == "flag":
                try:
                    set_flag(conn, args.name, args.percent, args.note)
                except ValueError as error:
                    parser.error(str(error))
                print(f"{args.name}: {args.percent}%")
            elif args.command == "practice":
                row = conn.execute("UPDATE challenges SET practice = %s WHERE code = %s RETURNING title",
                                   (args.state == "on", args.code.upper())).fetchone()
                if not row:
                    parser.error(f"No challenge has the code {args.code}.")
                print(f"{row['title']}: practice {args.state}")
            else:
                percents = {r["name"]: r["percent"] for r in conn.execute("SELECT * FROM feature_flags")}
                for name, about in FLAGS.items():
                    print(f"{name}: {percents.get(name, 0)}%  {about}")
                for r in conn.execute("SELECT * FROM flag_changes ORDER BY id DESC LIMIT 10"):
                    print(f"  {r['changed_at']:%Y-%m-%d %H:%M}  {r['name']} {r['percent']}%  {r['note']}")
    finally:
        pool.close()
        db.stop_dev_server()


if __name__ == "__main__":
    main()
