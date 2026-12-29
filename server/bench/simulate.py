"""Bad-network simulation: python bench/simulate.py [--scenarios 300] [--first 1] [--out FILE]

Starts a throwaway Relay and runs web/sim/network.sim.ts against it: the real
browser storage code, the real server and PostgreSQL, and a network that loses,
repeats, delays and corrupts requests. A failure prints its scenario number.
"""
import argparse
import os
import subprocess
from pathlib import Path

from throwaway import SERVER, running_relay

parser = argparse.ArgumentParser()
parser.add_argument("--scenarios", type=int, default=300)
parser.add_argument("--first", type=int, default=1)
parser.add_argument("--out", type=Path)
args = parser.parse_args()
with running_relay() as (_, port):
    env = os.environ | {"SIM_URL": f"http://127.0.0.1:{port}", "SIM_COUNT": str(args.scenarios),
                        "SIM_FIRST": str(args.first), "SIM_OUT": str(args.out.resolve()) if args.out else ""}
    raise SystemExit(subprocess.run(["npx", "vitest", "run", "--config", "sim/vitest.config.ts"],
                                    cwd=SERVER.parent / "web", env=env).returncode)
