"""Download a random sample of UAV-SEAD, real PX4 flight logs (CC BY 4.0).

    python fetch.py [--gigabytes 3]

The sample is drawn before looking at any flight, with a fixed seed, so it is
neither hand-picked nor different on the next computer.
"""
import argparse
import hashlib
import json
import random
import ssl
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import certifi

REPO = "jzx5496/uav-flight-anomaly-dataset"
HERE = Path(__file__).resolve().parent
AGENT = {"User-Agent": "relay-flights/1.0"}
TRUST = ssl.create_default_context(cafile=certifi.where())


def listing() -> list[dict]:
    url = f"https://huggingface.co/api/datasets/{REPO}/tree/main/ulg_files?recursive=true&limit=1000"
    files = []
    while url:
        with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60, context=TRUST) as reply:
            files += [f for f in json.load(reply) if f["type"] == "file" and f["path"].endswith(".ulg")]
            link = reply.headers.get("Link", "")
        url = link.split("<")[1].split(">")[0] if 'rel="next"' in link else None
    return files


def fetch(file: dict) -> bool:
    sha = file["lfs"]["oid"]
    target = HERE / "raw" / f"{sha[:16]}.ulg"
    if target.exists():
        return True
    url = f"https://huggingface.co/datasets/{REPO}/resolve/main/{urllib.parse.quote(file['path'])}"
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=120, context=TRUST) as reply:
                data = reply.read()
            if hashlib.sha256(data).hexdigest() != sha:
                raise OSError("checksum does not match")
            part = target.with_suffix(".part")
            part.write_bytes(data)
            part.rename(target)
            return True
        except OSError as error:
            problem = error
            time.sleep(5 * 2 ** attempt)
    print(f"skipped {file['path']}: {problem}", flush=True)
    return False


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gigabytes", type=float, default=3)
    args = parser.parse_args()
    (HERE / "raw").mkdir(exist_ok=True)
    every = {f["lfs"]["oid"]: f for f in listing() if f.get("lfs")}  # the same flight is sometimes filed twice
    order = sorted(every.values(), key=lambda f: f["lfs"]["oid"])
    random.Random(2026).shuffle(order)
    sample, total = [], 0
    for file in order:
        if total + file["size"] > args.gigabytes * 1e9:
            break
        sample.append(file)
        total += file["size"]
    print(f"{len(every)} different flights, {len(sample)} in the sample, {total / 1e9:.2f} GB", flush=True)
    (HERE / "sample.json").write_text(json.dumps(
        {"source": f"https://huggingface.co/datasets/{REPO}", "license": "CC-BY-4.0", "available": len(every),
         "flights": [{"id": f["lfs"]["oid"][:16], "path": f["path"], "bytes": f["size"]} for f in sample]}, indent=1))
    with ThreadPoolExecutor(4) as pool:
        done = sum(pool.map(fetch, sample))
    print(f"{done} flights ready", flush=True)


if __name__ == "__main__":
    main()
