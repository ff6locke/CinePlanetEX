import os
from pathlib import Path

root = Path(os.environ["PROJECT_ROOT"])
html = root / "app/src/main/assets/index.html"
h = html.read_text(encoding="utf-8")

anchor = '        const safeTitle = String(item.title || "未命名影片").replace(/</g, "&lt;").replace(/>/g, "&gt;");\n'
insert = '''        const rawHistoryTitle = String(item.title || "").trim();
        const baseHistoryTitle = String(item.baseTitle || rawHistoryTitle.split(" · ")[0]).trim();
        const normalizeHistoryTitle = value => String(value || "").replace(/\\s+/g, "").toLowerCase();
        let historyPoster = String(item.poster || "").trim();
        if (!historyPoster) {
          try {
            const vodMap = JSON.parse(localStorage.getItem("cineplanetex_vod_history_v1") || "{}");
            const snapshots = Object.values(vodMap);
            const hasEpisodeUrl = v => Array.isArray(v?.episodes) &&
              v.episodes.some(ep => ep && String(ep.url || "") === String(item.url || ""));
            const snapshot = snapshots.find(hasEpisodeUrl) || snapshots.find(v => v &&
              (normalizeHistoryTitle(v.title) === normalizeHistoryTitle(baseHistoryTitle) ||
               normalizeHistoryTitle(v.title) === normalizeHistoryTitle(rawHistoryTitle)));
            historyPoster = String(snapshot?.poster || "").trim();
          } catch (_) {}
        }
        if (!historyPoster && Array.isArray(VOD_DATA)) {
          const vod = VOD_DATA.find(v => v &&
            (normalizeHistoryTitle(v.title) === normalizeHistoryTitle(baseHistoryTitle) ||
             normalizeHistoryTitle(v.title) === normalizeHistoryTitle(rawHistoryTitle)));
          historyPoster = String(vod?.poster || "").trim();
        }
        const safePoster = /^(https?:\\/\\/|data:image\\/)/i.test(historyPoster)
          ? historyPoster.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
          : "";
        const bannerHtml = safePoster
          ? '<img class="history-vod-banner" src="' + safePoster + '" alt="" loading="lazy" referrerpolicy="no-referrer" style="display:block;width:100%;height:132px;object-fit:cover;object-position:center;border-radius:10px;margin-bottom:2px;background:#111827;">'
          : "";
'''
if anchor not in h:
    raise SystemExit("Could not find history title rendering anchor")
h = h.replace(anchor, anchor + insert, 1)
card_anchor = '''          <div class="telemetry-box focusable" tabindex="0" style="display:flex;flex-direction:column;justify-content:space-between;gap:10px;">
            <div>
              <div style="font-size:14px;font-weight:700;margin-bottom:4px;word-break:break-word;">${safeTitle}</div>'''
card_replacement = '''          <div class="telemetry-box focusable" tabindex="0" style="display:flex;flex-direction:column;justify-content:space-between;gap:10px;">
            ${bannerHtml}
            <div>
              <div style="font-size:14px;font-weight:700;margin-bottom:4px;word-break:break-word;">${safeTitle}</div>'''
if card_anchor not in h:
    raise SystemExit("Could not find history card layout anchor")
h = h.replace(card_anchor, card_replacement, 1)
html.write_text(h, encoding="utf-8")
print("Added VOD poster banners to history cards using saved VOD snapshots and catalog metadata.")