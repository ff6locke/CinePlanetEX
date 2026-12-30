#!/usr/bin/env python3
"""Enable Media3 Dolby Vision profile-aware decoding and compatible HDR fallback."""
from pathlib import Path
import os

root = Path(os.environ.get("PROJECT_ROOT", "CinePlanetEX_extracted"))
gradle = root / "app" / "build.gradle.kts"
if not gradle.exists():
    candidates = list(root.glob("**/app/build.gradle.kts"))
    if not candidates:
        raise SystemExit(f"Could not find app/build.gradle.kts under {root}")
    gradle = candidates[0]

text = gradle.read_text(encoding="utf-8")
new = "1.12.0-rc02"
count = text.count(":1.3.1")
if count:
    text = text.replace(":1.3.1", ":" + new)
    gradle.write_text(text, encoding="utf-8")
elif new not in text:
    raise SystemExit("No Media3 1.3.1 dependencies found; refusing an unverified upgrade")

final = gradle.read_text(encoding="utf-8")
if "androidx.media3:" in final and "1.3.1" in final:
    raise SystemExit("Some Media3 dependencies still use 1.3.1")
main = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
source = main.read_text(encoding="utf-8")
if "setEnableDecoderFallback(true)" not in source:
    raise SystemExit("Media3 decoder fallback is not enabled in MainActivity")

print(f"Media3 upgraded to {new}; dependencies changed={count}; decoder fallback enabled.")
