import os
from pathlib import Path

root = Path(os.environ["PROJECT_ROOT"])
html = root / "app/src/main/assets/index.html"
h = html.read_text(encoding="utf-8")

# Re-render the history list when an asynchronously fetched (header-protected) poster arrives.
old_rerender = 'posterRerenderTimer = setTimeout(() => { try { renderVodGrid(); } catch (_) {} }, 300);'
new_rerender = 'posterRerenderTimer = setTimeout(() => { try { renderVodGrid(); } catch (_) {} try { renderHistoryView(); } catch (_) {} }, 300);'
if old_rerender in h and new_rerender not in h:
    h = h.replace(old_rerender, new_rerender, 1)

anchor = '        const safeTitle = String(item.title || "未命名影片").replace(/</g, "&lt;").replace(/>/g, "&gt;");\n'
old_insert = '''        const rawHistoryTitle = String(item.title || "").trim();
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
new_insert = '''        const rawHistoryTitle = String(item.title || "").trim();
        const baseHistoryTitle = String(item.baseTitle || rawHistoryTitle.split(" · ")[0]).trim();
        const normalizeHistoryTitle = value => String(value || "").replace(/\\s+/g, "").toLowerCase();
        let historyPoster = String(item.pic || item.poster || "").trim();
        if (!historyPoster) {
          try {
            const vodMap = JSON.parse(localStorage.getItem("cineplanetex_vod_history_v1") || "{}");
            const snapshots = Object.values(vodMap);
            const hasEpisodeUrl = v => Array.isArray(v?.episodes) &&
              v.episodes.some(ep => ep && String(ep.url || "") === String(item.url || ""));
            const snapshot = snapshots.find(hasEpisodeUrl) || snapshots.find(v => v &&
              (normalizeHistoryTitle(v.title) === normalizeHistoryTitle(baseHistoryTitle) ||
               normalizeHistoryTitle(v.title) === normalizeHistoryTitle(rawHistoryTitle)));
            historyPoster = String(snapshot?.pic || snapshot?.poster || "").trim();
          } catch (_) {}
        }
        if (!historyPoster && Array.isArray(VOD_DATA)) {
          const vod = VOD_DATA.find(v => v &&
            (normalizeHistoryTitle(v.title) === normalizeHistoryTitle(baseHistoryTitle) ||
             normalizeHistoryTitle(v.title) === normalizeHistoryTitle(rawHistoryTitle)));
          historyPoster = String(vod?.pic || vod?.poster || "").trim();
        }
        const loadedHistoryPoster = historyPoster ? posterSrc(historyPoster) : "";
        const safePoster = /^(https?:\\/\\/|data:image\\/)/i.test(loadedHistoryPoster)
          ? loadedHistoryPoster.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
          : "";
        const bannerHtml = safePoster
          ? '<img class="history-vod-banner" src="' + safePoster + '" alt="" loading="lazy" referrerpolicy="no-referrer" style="display:block;width:100%;height:132px;object-fit:cover;object-position:center;border-radius:10px;margin-bottom:2px;background:#111827;">'
          : '<div class="history-vod-banner-placeholder" style="width:100%;height:132px;border-radius:10px;margin-bottom:2px;background:linear-gradient(135deg,#1e293b,#0f172a);display:flex;align-items:center;justify-content:center;color:#64748b;font-size:12px;">暂无海报</div>';
'''

if old_insert in h:
    h = h.replace(old_insert, new_insert, 1)
elif new_insert not in h:
    if anchor not in h:
        raise SystemExit("Could not find history title rendering anchor")
    h = h.replace(anchor, anchor + new_insert, 1)

# Ensure future VOD snapshots persist the source artwork under both supported keys.
snapshot_old = '            poster: item.poster || "",\n'
snapshot_new = '            poster: item.pic || item.poster || "",\n            pic: item.pic || item.poster || "",\n'
if snapshot_old in h and snapshot_new not in h:
    h = h.replace(snapshot_old, snapshot_new, 1)

# Ensure the banner remains part of each history card.
card_anchor = '''          <div class="telemetry-box focusable" tabindex="0" style="display:flex;flex-direction:column;justify-content:space-between;gap:10px;">
            ${bannerHtml}
            <div>
              <div style="font-size:14px;font-weight:700;margin-bottom:4px;word-break:break-word;">${safeTitle}</div>'''
if card_anchor not in h:
    raise SystemExit("Could not find history card banner insertion")
html.write_text(h, encoding="utf-8")
print("Fixed history banners to read VOD pic/poster fields, use posterSrc() for protected images, and refresh after native poster fetch.")
