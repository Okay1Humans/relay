"""Make the public site: plain files, no server.

    server/.venv/bin/python site/publish.py        writes site/out

It starts a throwaway Relay, loads the flights, and saves the answers the site needs,
so the public site shows exactly what the real server would.
"""
import gzip
import json
import os
import shutil
import ssl
import subprocess
import sys
import urllib.request
from pathlib import Path

import certifi
import psycopg
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "server"), str(ROOT / "server" / "bench")]
from relay.flights import record  # noqa: E402
from relay.packs import Pack  # noqa: E402
from simulated_class import run as simulated_class  # noqa: E402
from throwaway import running_relay  # noqa: E402

BASE, ADDRESS = "/relay/", "https://okay1humans.github.io/relay/"
CHALLENGES = {"LOSTLINK": "lost-link", "LOSTLINKZH": "lost-link-zh", "TAPSWIPE": "tap-or-swipe", "TAPSWIPEZH": "tap-or-swipe-zh",
              "APCALC": "ap-calculus-7-days", "APCALCZH": "ap-calculus-7-days-zh"}


def write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def main() -> None:
    out = ROOT / "site" / "out"
    shutil.rmtree(out, ignore_errors=True)
    subprocess.run(["npx", "vite", "build", "--base", BASE, "--outDir", str(out), "--emptyOutDir", "--logLevel", "warn"],
                   cwd=ROOT / "web", env=os.environ | {"VITE_NO_SERVER": "1"}, check=True)
    practice = []
    for code, name in CHALLENGES.items():
        pack = Pack.model_validate_json((ROOT / "packs" / name / "pack.json").read_text(encoding="utf-8"))
        write(out / "data" / "challenges" / f"{code}.json",
              {"code": code, "title": pack.title, "organizer": pack.authors[0], "closed_at": None, "pack": pack.model_dump(exclude_none=True)})
        practice.append({"code": code, "title": pack.title, "language": pack.language, "days": len(pack.days)})
    # Publishing the site must not lose the history of its flags, so stop if it cannot be read.
    trust = ssl.create_default_context(cafile=certifi.where())
    with urllib.request.urlopen(f"{ADDRESS}data/config.json", timeout=20, context=trust) as reply:
        changes = json.load(reply).get("changes", [])
    write(out / "data" / "config.json", {"invite_required": False, "flags": json.loads((ROOT / "site" / "flags.json").read_text()),
                                         "changes": changes, "practice": practice})

    with running_relay() as (url, port):
        with gzip.open(ROOT / "flights" / "events.jsonl.gz", "rt") as lines, psycopg.connect(url, row_factory=dict_row) as conn:
            record(conn, lines.read().splitlines())
        with psycopg.connect(url, row_factory=dict_row) as conn:
            # The same order as an empty search on the server.
            flights = conn.execute("SELECT flight, firmware, length, max_height, lowest_battery, modes, losses_air, losses_ground, "
                                   "losses_off, failsafes, description FROM flight_summaries ORDER BY losses_air DESC, "
                                   "cardinality(failsafes) DESC, losses_ground DESC, losses_off DESC, length DESC, flight").fetchall()
        get = lambda path: json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/api{path}"))
        first = get("/flights")
        assert [f["flight"] for f in first["flights"]] == [f["flight"] for f in flights[:100]]
        write(out / "data" / "flights.json", {"overview": first["overview"], "flights": flights})
        for flight in flights:
            write(out / "data" / "flights" / f"{flight['flight']}.json", get(f"/flights/{flight['flight']}"))
        board, people = simulated_class(url, port, "ap-calculus-7-days")
        write(out / "data" / "demo.json", board)
        for person in people:
            write(out / "data" / "people" / f"{person['id']}.json", person)

    shutil.copy(ROOT / "docs" / "front-page.png", out / "share.png")
    page = (out / "index.html").read_text(encoding="utf-8").replace("</head>", (
        '  <meta property="og:title" content="One drone lost its radio twice in ten minutes" />\n'
        '    <meta property="og:description" content="Real flight logs, turned into short challenges. Guess what the drone did next." />\n'
        f'    <meta property="og:image" content="{ADDRESS}share.png" />\n    <meta property="og:url" content="{ADDRESS}" />\n'
        '    <meta name="twitter:card" content="summary_large_image" />\n  </head>'))
    (out / "index.html").write_text(page, encoding="utf-8")
    # Pages has no rewriting, so every address gets its own copy. 404.html catches the rest, such as single days.
    demo = ["people", "questions", "quiz", "days", "delivery", *[f"people/{p['id']}" for p in people],
            *[f"questions/{e['id']}" for d in board["days"] for e in d["exercises"]]]
    for place in ["flights", "challenges", "alarms", "classes", "rollout", "demo", *[f"demo/{d}" for d in demo], *[f"flights/{f['flight']}" for f in flights], *[f"c/{code}" for code in CHALLENGES]]:
        (out / place).mkdir(parents=True, exist_ok=True)
        (out / place / "index.html").write_text(page, encoding="utf-8")
    (out / "404.html").write_text(page, encoding="utf-8")
    (out / ".nojekyll").touch()
    print(f"{sum(f.is_file() for f in out.rglob('*'))} files, {sum(f.stat().st_size for f in out.rglob('*') if f.is_file()) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
