"""Change a feature on the live site without rebuilding it.

    python site/rollout.py surprise-flight 10 "first devices"

Only data/config.json changes on the gh-pages branch. Every device works out its own
place from 0 to 99.99, as in server/relay/flags.py, so 0 switches the feature off for all.
"""
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO, LIVE = "https://github.com/Okay1Humans/relay.git", "https://okay1humans.github.io/relay/data/config.json"


def main() -> None:
    name, percent, note = sys.argv[1], int(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else ""
    flags = json.loads((HERE / "flags.json").read_text())
    if name not in flags or not 0 <= percent <= 100:
        raise SystemExit(f"Use one of {', '.join(flags)} and a percentage from 0 to 100.")
    flags[name]["percent"] = percent
    began = time.time()
    with tempfile.TemporaryDirectory() as folder:
        git = lambda *a: subprocess.run(["git", "-C", folder, *a], check=True, capture_output=True)
        subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", "gh-pages", REPO, folder], check=True)
        file = Path(folder) / "data" / "config.json"
        config = json.loads(file.read_text())
        change = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "flag": name, "percent": percent, "note": note}
        config["flags"], config["changes"] = flags, [change, *config.get("changes", [])][:20]
        file.write_text(json.dumps(config, ensure_ascii=False, separators=(",", ":")))
        git("commit", "-qam", f"Flag {name}: {percent}% {note}".strip())
        git("push", "-q", "origin", "gh-pages")
    (HERE / "flags.json").write_text(json.dumps(flags, indent=2) + "\n")
    while time.time() - began < 600:
        reply = json.load(urllib.request.urlopen(f"{LIVE}?{time.time()}"))
        if reply["flags"].get(name, {}).get("percent") == percent and reply["changes"][0]["at"] == change["at"]:
            print(f"{name} is at {percent}% on the live site after {time.time() - began:.0f} s")
            return
        time.sleep(3)
    raise SystemExit("Pushed, but the live site has not changed after 10 minutes.")


if __name__ == "__main__":
    main()
