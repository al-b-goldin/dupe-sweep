#!/usr/bin/env python3
"""Prints Dupe Sweep's App Store state and whether the public store page answers.
Exit 0 only when the version is READY_FOR_SALE and https://apps.apple.com/app/id<app> returns 200.
Loads the key IDs from ~/.appstoreconnect/dupesweep.env itself, so it runs unattended with no setup."""
import os, sys, urllib.request
from pathlib import Path
for line in (Path.home() / ".appstoreconnect" / "dupesweep.env").read_text().splitlines():
    if "=" in line:
        k, v = line.split("=", 1); os.environ.setdefault(k.strip(), v.strip())
sys.path.insert(0, str(Path(__file__).resolve().parent))
import asc_signing as a

APP = os.environ.get("ASC_APP_ID", "6847427529")   # any app: set ASC_APP_ID
v = [x for x in a.call("GET", f"/apps/{APP}/appStoreVersions")["data"] if x["attributes"]["platform"] == "MAC_OS"]
state = v[0]["attributes"]["appStoreState"] if v else "NO_VERSION"
try:
    page = urllib.request.urlopen(urllib.request.Request(f"https://apps.apple.com/us/app/id{APP}",
                                  headers={"User-Agent": "Mozilla/5.0"}), timeout=20).status
except Exception as e:
    page = getattr(e, "code", 0)
print(f"state={state} store_page={page}")
sys.exit(0 if state == "READY_FOR_SALE" and page == 200 else 1)
