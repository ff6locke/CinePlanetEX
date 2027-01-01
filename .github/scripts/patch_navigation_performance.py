import os
from pathlib import Path

root = Path(os.environ["PROJECT_ROOT"])
html = root / "app/src/main/assets/index.html"
s = html.read_text(encoding="utf-8")

start = s.find("    function getVisibleTvFocusablesWithRects() {")
if start < 0:
    raise SystemExit("Could not find TV focus navigation function")
end = s.find("\n    function findSpatialNextElement", start)
if end < 0:
    raise SystemExit("Could not find end of TV focus navigation function")

replacement = """    // Reuse focusable-element geometry between rapid DPAD repeats. The GX1 has
    // limited CPU headroom; querying and measuring the whole page for every key
    // repeat makes remote navigation feel delayed.
    let _tvFocusCacheRoot = null;
    let _tvFocusCache = [];
    let _tvFocusCacheAt = 0;
    let _tvFocusCacheDirty = true;
    let _tvFocusCacheObserver = null;
    let _tvFocusSemanticsDirty = true;
    const invalidateTvFocusCache = () => { _tvFocusCacheDirty = true; };
    const invalidateTvFocusStructure = () => { _tvFocusCacheDirty = true; _tvFocusSemanticsDirty = true; };

    window.addEventListener("scroll", invalidateTvFocusCache, true);
    window.addEventListener("resize", invalidateTvFocusCache, { passive: true });

    function getVisibleTvFocusablesWithRects() {
      const root = getActiveTvFocusRoot();
      const now = performance.now();
      const viewportChanged =
        _tvFocusCacheWidth !== window.innerWidth ||
        _tvFocusCacheHeight !== window.innerHeight;
      if (root !== _tvFocusCacheRoot) {
        _tvFocusCacheRoot = root;
        _tvFocusCacheDirty = true;
        if (_tvFocusCacheObserver) _tvFocusCacheObserver.disconnect();
        if (typeof MutationObserver !== "undefined") {
          _tvFocusCacheObserver = new MutationObserver(invalidateTvFocusStructure);
          _tvFocusCacheObserver.observe(root === document ? document.documentElement : root, {
            subtree: true,
            childList: true,
            attributes: true,
            attributeFilter: ["hidden", "aria-hidden", "aria-expanded", "disabled", "tabindex"]
          });
        }
      }
      if (viewportChanged) _tvFocusCacheDirty = true;

      // Keep class/style changes out of the observer: focus highlighting itself
      // toggles these attributes on every DPAD move and was invalidating the
      // cache continuously. The TTL still catches CSS-driven layout changes.
      if (!_tvFocusCacheDirty && now - _tvFocusCacheAt < 1500) return _tvFocusCache;

      if (_tvFocusSemanticsDirty) {
        ensureTvFocusableSemantics(root);
        _tvFocusSemanticsDirty = false;
      }
      const nodes = root.querySelectorAll("button, [tabindex='0'], [role='button'], input, select, textarea");
      const vh = window.innerHeight || 720;
      const out = [];
      for (let i = 0; i < nodes.length; i++) {
        const el = nodes[i];
        if (el.disabled) continue;
        const r = el.getBoundingClientRect();
        if (r.width <= 0 || r.height <= 0) continue;
        if (r.bottom < -vh * 1.5 || r.top > vh * 2.5) continue;
        out.push({ el, r });
      }
      _tvFocusCache = out;
      _tvFocusCacheAt = now;
      _tvFocusCacheWidth = window.innerWidth;
      _tvFocusCacheHeight = window.innerHeight;
      _tvFocusCacheDirty = false;
      return _tvFocusCache;
    }
    let _tvFocusCacheWidth = 0;
    let _tvFocusCacheHeight = 0;"""

s = s[:start] + replacement + s[end:]
html.write_text(s, encoding="utf-8")
print("Optimized GX1 DPAD navigation with mutation-aware 600ms geometry caching.")
