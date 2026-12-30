#!/usr/bin/env python3
"""Enable Media3 Dolby Vision profile-aware decoding and compatible HDR fallback."""
from pathlib import Path
import os
import re

root = Path(os.environ.get("PROJECT_ROOT", "CinePlanetEX_extracted"))
gradle = root / "app" / "build.gradle.kts"
if not gradle.exists():
    candidates = list(root.glob("**/app/build.gradle.kts"))
    if not candidates:
        raise SystemExit(f"Could not find app/build.gradle.kts under {root}")
    gradle = candidates[0]

text = gradle.read_text(encoding="utf-8")
old = "1.3.1"
new = "1.12.0-rc02"
updated, count = re.subn(r"(androidx\\.media3:[^\\s\\\"]+:)" + re.escape(old) + r"(\\\")", r"\\g<1>" + new + r"\\2", text)
if count == 0:
    if new not in text:
        raise SystemExit("No Media3 1.3.1 dependencies found; refusing an unverified upgrade")
else:
    gradle.write_text(updated, encoding="utf-8")

final = gradle.read_text(encoding="utf-8")
if "androidx.media3:" in final and "1.3.1" in final:
    raise SystemExit("Some Media3 dependencies still use 1.3.1")
if "setEnableDecoderFallback(true)" not in (root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt").read_text(encoding="utf-8"):
    raise SystemExit("Media3 decoder fallback is not enabled in MainActivity")

print(f"Media3 upgraded to {new}; dependencies changed={count}; decoder fallback enabled.")
