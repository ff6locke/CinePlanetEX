import os
from pathlib import Path

root = Path(os.environ["PROJECT_ROOT"])
html = root / "app/src/main/assets/index.html"
s = html.read_text(encoding="utf-8")

css_anchor = """    .vod-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(128px, 1fr));
      gap: 10px;
    }"""
css_replacement = css_anchor + """

    /* Two-row VOD viewport: cap the grid without forcing a fixed-height box. */
    #vodGrid.vod-two-row-window {
      overflow-y: auto;
      overflow-x: hidden;
      align-content: start;
      overscroll-behavior: contain;
      scroll-behavior: auto;
      scrollbar-width: none;
    }
    #vodGrid.vod-two-row-window::-webkit-scrollbar { display: none; }"""
if "Two-row VOD viewport: cap the grid without forcing a fixed-height box." not in s:
    if css_anchor not in s:
        raise SystemExit("Could not find .vod-grid CSS anchor")
    s = s.replace(css_anchor, css_replacement, 1)

js_anchor = """    // Cached two-row VOD layout. DPAD focus changes must not trigger a full
    // card measurement pass: that was forcing repeated WebView layout on GX1.
    let _vodRowsCache = null;
    let _vodRowsDirty = true;
    let _vodRowsFramePending = false;

    function invalidateVodRows() {
      _vodRowsDirty = true;
      if (_vodRowsFramePending) return;
      _vodRowsFramePending = true;
      requestAnimationFrame(() => requestAnimationFrame(() => {
        _vodRowsFramePending = false;
        fitVodGridToTwoRows();
      }));
    }

    function vodGridRows() {
      if (!_vodRowsDirty && _vodRowsCache) return _vodRowsCache;
      const grid = document.getElementById("vodGrid");
      if (!grid) { _vodRowsCache = null; return null; }
      const cards = grid.querySelectorAll(".vod-card");
      if (cards.length < 3) {
        _vodRowsCache = null;
        _vodRowsDirty = false;
        return null;
      }
      const gridTop = grid.getBoundingClientRect().top;
      const rows = [];
      const rowByCard = new Map();
      let cardHeight = 0;
      for (let i = 0; i < cards.length; i++) {
        const card = cards[i];
        const rect = card.getBoundingClientRect();
        if (rect.width <= 0 || rect.height <= 0) continue;
        const top = Math.round(rect.top - gridTop + grid.scrollTop);
        let row = rows.length ? rows[rows.length - 1] : null;
        if (!row || Math.abs(row.top - top) > 4) {
          row = { top };
          rows.push(row);
        }
        rowByCard.set(card, rows.length - 1);
        if (rect.height > cardHeight) cardHeight = rect.height;
      }
      if (rows.length < 3 || !cardHeight) {
        _vodRowsCache = null;
        _vodRowsDirty = false;
        return null;
      }
      const stride = rows[1].top - rows[0].top;
      const gap = Math.max(0, stride - cardHeight);
      _vodRowsCache = {
        grid, rows, rowByCard, firstTop: rows[0].top,
        viewportHeight: cardHeight * 2 + gap
      };
      _vodRowsDirty = false;
      return _vodRowsCache;
    }

    function fitVodGridToTwoRows() {
      const grid = document.getElementById("vodGrid");
      if (!grid) return;
      const measured = vodGridRows();
      if (!measured) {
        if (grid.querySelectorAll(".vod-card").length < 3) {
          grid.classList.remove("vod-two-row-window");
          grid.style.removeProperty("max-height");
          grid.style.removeProperty("height");
        }
        return;
      }
      grid.classList.add("vod-two-row-window");
      grid.style.removeProperty("height");
      const nextHeight = measured.viewportHeight + "px";
      if (grid.style.maxHeight !== nextHeight) grid.style.maxHeight = nextHeight;
    }

    function alignVodFocusToRowPair(target) {
      const measured = vodGridRows();
      if (!measured || !target || !measured.grid.contains(target)) return;
      const rowIndex = measured.rowByCard.get(target);
      if (rowIndex === undefined) return;
      const pairStart = Math.floor(rowIndex / 2) * 2;
      const pairTop = measured.rows[pairStart] && measured.rows[pairStart].top;
      if (pairTop !== undefined) {
        const nextScrollTop = Math.max(0, pairTop - measured.firstTop);
        if (Math.abs(measured.grid.scrollTop - nextScrollTop) > 2) {
          measured.grid.scrollTop = nextScrollTop;
        }
      }
    }

    document.addEventListener("focusin", e => {
      const card = e.target && e.target.closest ? e.target.closest("#vodGrid .vod-card") : null;
      if (card) alignVodFocusToRowPair(card);
    }, true);

    window.addEventListener("resize", invalidateVodRows, { passive: true });

    const _vodGridForTwoRows = document.getElementById("vodGrid");
    if (_vodGridForTwoRows && typeof MutationObserver !== "undefined") {
      const _vodGridObserver = new MutationObserver(invalidateVodRows);
      _vodGridObserver.observe(_vodGridForTwoRows, {
        childList: true,
        subtree: true,
        attributes: true,
        attributeFilter: ["hidden"]
      });
      _vodGridForTwoRows.addEventListener("load", e => {
        if (e.target && e.target.tagName === "IMG") invalidateVodRows();
      }, true);
      invalidateVodRows();
    }

    document.addEventListener("focusin", e => {
      if (Date.now() < _userScrollingUntil) return;"""
js_insert = """    // Two-row VOD viewport. Use max-height only (never a forced height),
    // so delayed poster loading cannot collapse the grid into a blank strip.
    function vodGridRows() {
      const grid = document.getElementById("vodGrid");
      if (!grid) return null;
      const cards = Array.from(grid.querySelectorAll(".vod-card"));
      if (cards.length < 3) return null;
      const gridTop = grid.getBoundingClientRect().top;
      const rows = [];
      let cardHeight = 0;
      for (const card of cards) {
        const rect = card.getBoundingClientRect();
        if (rect.width <= 0 || rect.height <= 0) continue;
        const top = Math.round(rect.top - gridTop + grid.scrollTop);
        let row = rows.find(item => Math.abs(item.top - top) <= 4);
        if (!row) {
          row = { top, cards: [] };
          rows.push(row);
        }
        row.cards.push(card);
        cardHeight = Math.max(cardHeight, rect.height);
      }
      rows.sort((a, b) => a.top - b.top);
      if (rows.length < 3 || !cardHeight) return null;
      const stride = rows[1].top - rows[0].top;
      const gap = Math.max(0, stride - cardHeight);
      return { grid, rows, viewportHeight: cardHeight * 2 + gap };
    }

    function fitVodGridToTwoRows() {
      const grid = document.getElementById("vodGrid");
      if (!grid) return;
      const measured = vodGridRows();
      if (!measured) {
        // Wait for the visible layout/posters to settle before applying a cap.
        if (grid.querySelectorAll(".vod-card").length < 3) {
          grid.classList.remove("vod-two-row-window");
          grid.style.removeProperty("max-height");
          grid.style.removeProperty("height");
        }
        return;
      }
      grid.classList.add("vod-two-row-window");
      grid.style.removeProperty("height");
      grid.style.maxHeight = measured.viewportHeight + "px";
    }

    function alignVodFocusToRowPair(target) {
      const measured = vodGridRows();
      if (!measured || !target || !measured.grid.contains(target)) return;
      const { grid, rows } = measured;
      const targetRect = target.getBoundingClientRect();
      const targetTop = targetRect.top - grid.getBoundingClientRect().top + grid.scrollTop;
      let rowIndex = 0;
      for (let i = 0; i < rows.length; i++) {
        if (rows[i].top <= targetTop + 4) rowIndex = i;
      }
      const pairStart = Math.floor(rowIndex / 2) * 2;
      const firstTop = rows[0].top;
      const pairTop = rows[pairStart] && rows[pairStart].top;
      if (pairTop !== undefined) grid.scrollTop = Math.max(0, pairTop - firstTop);
      fitVodGridToTwoRows();
    }

    document.addEventListener("focusin", e => {
      const card = e.target && e.target.closest ? e.target.closest("#vodGrid .vod-card") : null;
      if (card) alignVodFocusToRowPair(card);
    }, true);

    window.addEventListener("resize", () => {
      requestAnimationFrame(() => requestAnimationFrame(fitVodGridToTwoRows));
    }, { passive: true });

    const _vodGridForTwoRows = document.getElementById("vodGrid");
    if (_vodGridForTwoRows && typeof MutationObserver !== "undefined") {
      const _vodGridObserver = new MutationObserver(() => {
        requestAnimationFrame(() => requestAnimationFrame(fitVodGridToTwoRows));
      });
      _vodGridObserver.observe(_vodGridForTwoRows, {
        childList: true, subtree: true,
        attributes: true, attributeFilter: ["class", "style", "hidden"]
      });
    }

    document.addEventListener("focusin", e => {
      if (Date.now() < _userScrollingUntil) return;"""
if "Cached two-row VOD layout. DPAD focus changes" not in s:
    if js_anchor in s:
        s = s.replace(js_anchor, js_insert, 1)
    else:
        # Earlier navigation patches can change the surrounding focus handler.
        # Locate the existing VOD focus guard and replace its listener opener.
        guard = 'if (Date.now() < _userScrollingUntil) return;'
        guard_at = s.find(guard)
        if guard_at < 0:
            raise SystemExit("Could not find VOD scroll focus guard")
        listener_at = s.rfind('document.addEventListener("focusin", e => {', 0, guard_at)
        if listener_at < 0:
            raise SystemExit("Could not find focusin listener before VOD scroll guard")
        s = s[:listener_at] + js_insert + s[guard_at + len(guard):]

html.write_text(s, encoding="utf-8")
print("Applied stable two-row VOD scrolling with max-height only and delayed-layout remeasurement.")
