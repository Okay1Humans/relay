"""Open the live site as 40 new devices and compare who has the feature with who should.

    python site/check_rollout.py surprise-flight     (needs Playwright and Chrome)
"""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

LIVE, HERE = "https://okay1humans.github.io/relay", Path(__file__).resolve().parent
name = sys.argv[1]
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    percent, on, wrong = None, 0, 0
    for _ in range(40):
        page = browser.new_context().new_page()
        page.goto(f"{LIVE}/flights/")
        page.wait_for_selector(".flights tbody tr")
        page.wait_for_timeout(250)
        device = page.evaluate("localStorage.getItem('relay:device')")
        percent = page.evaluate(f"fetch('{LIVE}/data/config.json', {{cache: 'no-cache'}}).then(r => r.json())")["flags"][name]["percent"]
        should = int.from_bytes(hashlib.sha256(f"{name}:{device}".encode()).digest()[:8]) % 10_000 / 100 < percent
        has = page.get_by_role("button", name="Show me a flight that went wrong").count() == 1
        on, wrong = on + has, wrong + (has != should)
        page.context.close()
    browser.close()
log = HERE / "rollout-check.json"
runs = json.loads(log.read_text()) if log.exists() else []
runs.append({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "flag": name, "percent": percent, "devices": 40, "with_feature": on, "on_the_wrong_side": wrong})
log.write_text(json.dumps(runs, indent=1) + "\n")
print(runs[-1])
sys.exit(bool(wrong))
