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

    /* Keep two complete poster rows visible while browsing VOD titles on TV. */
    #vodGrid.vod-two-row-window {
      overflow-y: auto;
      overflow-x: hidden;
      align-content: start;
      overscroll-behavior: contain;
      scroll-behavior: auto;
      scrollbar-width: none;
    }
    #vodGrid.vod-two-row-window::-webkit-scrollbar { display: none; }"""
if "Keep two complete poster rows visible while browsing VOD titles on TV." not in s:
    if css_anchor not in s:
        raise SystemExit("Could not find .vod-grid CSS anchor")
    s = s.replace(css_anchor, css_replacement, 1)

js_anchor = """    document.addEventListener("focusin", e => {
      if (Date.now() < _userScrollingUntil) return;"""
js_insert = """    // VOD browsing window: show two poster rows at a time. Focusing row 3
    // aligns rows 3-4; row 5 aligns rows 5-6, and so on. This keeps the GX1
    // screen stable instead of slowly scrolling one card at a time.
    let _vodTwoRowResizeObserver = null;
    function fitVodGridToTwoRows() {
      const grid = document.getElementById("vodGrid");
      if (!grid) return;
      const cards = Array.from(grid.querySelectorAll(".vod-card"));
      if (cards.length < 3) {
        grid.classList.remove("vod-two-row-window");
        grid.style.height = "";
        grid.style.maxHeight = "";
        return;
      }
      const gridTop = grid.getBoundingClientRect().top;
      const rowTops = [];
      let rowHeight = 0;
      for (const card of cards) {
        const top = Math.round(card.getBoundingClientRect().top - gridTop + grid.scrollTop);
        if (!rowTops.some(v => Math.abs(v - top) <= 3)) {
          rowTops.push(top);
          if (!rowHeight) rowHeight = card.getBoundingClientRect().height;
        }
      }
      rowTops.sort((a, b) => a - b);
      if (rowTops.length < 3 || !rowHeight) return;
      const rowStride = rowTops[1] - rowTops[0];
      const rowGap = Math.max(0, rowStride - rowHeight);
      const visibleHeight = rowHeight * 2 + rowGap;
      grid.classList.add("vod-two-row-window");
      grid.style.height = visibleHeight + "px";
      grid.style.maxHeight = visibleHeight + "px";
    }

    function alignVodFocusToRowPair(target) {
      const grid = document.getElementById("vodGrid");
      if (!grid || !target || !grid.contains(target)) return;
      fitVodGridToTwoRows();
      if (!grid.classList.contains("vod-two-row-window")) return;
      const cards = Array.from(grid.querySelectorAll(".vod-card"));
      const tops = [];
      const gridTop = grid.getBoundingClientRect().top;
      for (const card of cards) {
        const top = Math.round(card.getBoundingClientRect().top - gridTop + grid.scrollTop);
        if (!tops.some(v => Math.abs(v - top) <= 3)) tops.push(top);
      }
      tops.sort((a, b) => a - b);
      const targetTop = Math.round(target.getBoundingClientRect().top - gridTop + grid.scrollTop);
      let rowIndex = 0;
      for (let i = 0; i < tops.length; i++) {
        if (tops[i] <= targetTop + 3) rowIndex = i;
      }
      const pairStart = Math.floor(rowIndex / 2) * 2;
      if (tops[pairStart] !== undefined) {
        grid.scrollTop = Math.max(0, tops[pairStart] - tops[0]);
      }
    }

    document.addEventListener("focusin", e => {
      const card = e.target && e.target.closest ? e.target.closest("#vodGrid .vod-card") : null;
      if (card) alignVodFocusToRowPair(card);
    }, true);

    window.addEventListener("resize", () => requestAnimationFrame(fitVodGridToTwoRows), { passive: true });
    const _vodGridForTwoRows = document.getElementById("vodGrid");
    if (_vodGridForTwoRows && typeof MutationObserver !== "undefined") {
      const _vodGridObserver = new MutationObserver(() => requestAnimationFrame(fitVodGridToTwoRows));
      _vodGridObserver.observe(_vodGridForTwoRows, { childList: true, subtree: true });
    }

    document.addEventListener("focusin", e => {
      if (Date.now() < _userScrollingUntil) return;"""
if (!s.includes("VOD browsing window: show two poster rows at a time.")) {
  if (!s.includes(js_anchor)) throw new Error("Could not find focusin handler anchor");
  s = s.replace(js_anchor, js_insert, 1);
}

html.write_text(s, encoding="utf-8")
print("Configured the VOD title grid to show two rows and scroll in two-row groups for DPAD focus.")
