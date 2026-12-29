"""Pack Relay into one file that runs without internet: python box/pack.py

The box fits the kind of computer it is packed on, because it carries compiled parts.
"""
import hashlib
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    if not (ROOT / "web" / "dist" / "index.html").is_file():
        raise SystemExit("Build the web app first: cd web && npm run build")
    target = ROOT / "box" / "out" / f"relay-box-{platform.system().lower()}-{platform.machine()}.tar.gz"
    target.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        box = Path(folder) / "relay-box"
        (box / "wheels").mkdir(parents=True)
        source = Path(folder) / "source"
        shutil.copytree(ROOT / "server", source, ignore=lambda _, names: [
            n for n in names if n not in ("pyproject.toml", "relay", "migrations") and not n.endswith((".py", ".sql"))])
        subprocess.run([sys.executable, "-m", "pip", "wheel", "--quiet", "--disable-pip-version-check",
                        "--wheel-dir", box / "wheels", f"{source}[box]"], check=True)
        shutil.copytree(ROOT / "web" / "dist", box / "web")
        shutil.copytree(ROOT / "packs", box / "packs")
        shutil.copy(ROOT / "flights" / "events.jsonl.gz", box)
        shutil.copy(ROOT / "box" / "start.py", box)
        shutil.copy(ROOT / "LICENSE", box)
        files = sorted(f for f in box.rglob("*") if f.is_file())
        (box / "FILES.sha256").write_text("".join(
            f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.relative_to(box)}\n" for f in files))
        with tarfile.open(target, "w:gz") as tar:
            tar.add(box, "relay-box")
    print(f"{target.relative_to(ROOT)}: {target.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
