#!/usr/bin/env python3
"""Prevent a remote HLS.js CDN request from blocking the app's first screen."""
from pathlib import Path
import os

root = Path(os.environ.get("PROJECT_ROOT", "CinePlanetEX_extracted"))
candidates = [
    root / "app/src/main/assets/index.html",
    root / "main/assets/index.html",
]
candidates.extend(root.glob("**/src/main/assets/index.html"))
html = next((p for p in candidates if p.exists()), None)
if html is None:
    raise SystemExit("Could not locate app/src/main/assets/index.html")

source = html.read_text(encoding="utf-8")
old = '<script src="https://cdn.jsdelivr.net/npm/hls.js@1.5.15/dist/hls.min.js"></script>'
new = '<script defer src="https://cdn.jsdelivr.net/npm/hls.js@1.5.15/dist/hls.min.js"></script>'
if old in source:
    source = source.replace(old, new, 1)
elif new not in source:
    raise SystemExit("Could not find the expected HLS.js script tag")
html.write_text(source, encoding="utf-8")
print("HLS.js is now deferred; remote CDN latency cannot block initial HTML parsing.")
