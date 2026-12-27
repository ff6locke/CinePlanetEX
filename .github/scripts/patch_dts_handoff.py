import os
from pathlib import Path

root = Path(os.environ["PROJECT_ROOT"])
source = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
lines = source.read_text(encoding="utf-8").splitlines()

terms = (
    "handoffForDts", "startLibVlcHandoff", "continueLibVlcHandoff",
    "openLibVlcAt", "resumeExoAfterVlcFailure", "stopLibVlcHandoff",
    "onTracksChanged", "vlcHandoffActive", "vlcStarting", "dts_debug",
    "setAudioOutput", "eng.open("
)
hits = []
for i, line in enumerate(lines):
    if any(term in line for term in terms):
        hits.append(i)

ranges = []
for i in hits:
    a, b = max(0, i - 8), min(len(lines), i + 32)
    if ranges and a <= ranges[-1][1]:
        ranges[-1] = (ranges[-1][0], max(ranges[-1][1], b))
    else:
        ranges.append((a, b))

print("=== CURRENT MainActivity.kt DTS HANDOFF SOURCE ===")
for a, b in ranges:
    print(f"--- lines {a + 1}-{b} ---")
    for n in range(a, b):
        print(f"{n + 1}: {lines[n]}")

engine = root / "app/src/main/java/com/cineplanetex/oktv/playback/CinePlanetLibVlcEngine.kt"
if engine.exists():
    print("=== CURRENT CinePlanetLibVlcEngine.kt ===")
    for n, line in enumerate(engine.read_text(encoding="utf-8").splitlines(), 1):
        print(f"{n}: {line}")

raise SystemExit("DIAGNOSTIC ONLY: source printed; no source modifications or APK build.")
