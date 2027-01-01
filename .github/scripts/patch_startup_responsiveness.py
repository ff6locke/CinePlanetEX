#!/usr/bin/env python3
"""Move the initial remote catalogue fetch off the first interactive startup window."""
from pathlib import Path
import os

root = Path(os.environ["PROJECT_ROOT"])
html = root / "app/src/main/assets/index.html"
source = html.read_text(encoding="utf-8")

old = '    setTimeout(() => { loadFromConfigInput(1); restoreCmsClassBar(); }, 250);'
new = """    // Let the first screen paint and accept DPAD input before starting network,
    // JSON parsing, catalogue rendering, and native history/class restoration.
    // GX1 devices have limited CPU headroom; doing all of this at 250ms causes
    // the first few remote-key presses to queue behind startup work.
    setTimeout(() => {
      const startCatalogue = () => {
        try { loadFromConfigInput(1); } catch (e) {
          try { showToast("启动加载失败，请重新选择接口"); } catch (_) {}
        }
      };
      if (typeof window.requestIdleCallback === "function") {
        window.requestIdleCallback(startCatalogue, { timeout: 1800 });
      } else {
        setTimeout(startCatalogue, 500);
      }
    }, 1400);
    setTimeout(() => {
      const restoreClasses = () => { try { restoreCmsClassBar(); } catch (_) {} };
      if (typeof window.requestIdleCallback === "function") {
        window.requestIdleCallback(restoreClasses, { timeout: 2200 });
      } else {
        setTimeout(restoreClasses, 700);
      }
    }, 1900);"""
if old not in source:
    if new in source:
        print("Startup responsiveness patch already applied.")
    else:
        raise SystemExit("Could not find the original 250ms startup initialization")
else:
    source = source.replace(old, new, 1)
    html.write_text(source, encoding="utf-8")
    print("Deferred remote catalogue loading and class restoration until after first interactive paint.")
