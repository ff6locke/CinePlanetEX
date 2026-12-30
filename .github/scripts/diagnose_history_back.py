import os, re
from pathlib import Path
root = Path(os.environ["PROJECT_ROOT"])
files = {
 "HTML": root / "app/src/main/assets/index.html",
 "MAIN": root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt",
}
terms = {
 "HTML": ["renderHistoryView", "history-icon", "historyIcon", "history"],
 "MAIN": ["onBackPressed", "OnBackPressed", "miniPlayer", "mini player", "miniWindow", "setNativePreviewBounds", "history"]
}
for label, path in files.items():
    if not path.exists():
        print(f"DIAG {label} missing: {path}")
        continue
    data = path.read_text(encoding="utf-8")
    print(f"\\n===== {label} {path} =====")
    seen = set()
    for term in terms[label]:
        for m in list(re.finditer(re.escape(term), data, re.I))[:5]:
            a, b = max(0, m.start()-450), min(len(data), m.end()+900)
            key=(a,b)
            if key in seen: continue
            seen.add(key)
            print(f"\\n--- {term} @ {m.start()} ---\\n{data[a:b]}")
