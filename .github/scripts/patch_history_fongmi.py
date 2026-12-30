import os
from pathlib import Path

root = Path(os.environ["PROJECT_ROOT"])
html = root / "app/src/main/assets/index.html"
s = html.read_text(encoding="utf-8")

# FongMi-style compact history rows: poster thumbnail, series title, episode/file
# name, a real progress bar, elapsed/total time, and the existing audio-track label.
start = s.find('        return `\n          <div class="telemetry-box focusable"', s.find("function renderHistoryView"))
if start < 0:
    raise SystemExit("Could not find History card template")

end_marker = '\n        `;\n      }).join("");'
end = s.find(end_marker, start)
if end < 0:
    raise SystemExit("Could not find end of History card template")
end += len('\n        `;')

replacement = '''        const historyBaseTitle = String(item.baseTitle || baseHistoryTitle || rawHistoryTitle).trim();
        const episodeFileName = rawHistoryTitle.includes(" · ")
          ? rawHistoryTitle.slice(rawHistoryTitle.indexOf(" · ") + 3).trim()
          : String(item.fileName || item.episodeName || "").trim();
        const displayFileName = episodeFileName || (() => {
          try {
            const path = new URL(String(item.url || "")).pathname || "";
            return decodeURIComponent(path.split("/").pop() || "");
          } catch (_) { return ""; }
        })();
        const escapeHistoryText = value => String(value || "")
          .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
        const safeBaseTitle = escapeHistoryText(historyBaseTitle || rawHistoryTitle || "未命名影片");
        const safeFileName = escapeHistoryText(displayFileName || "默认线路");
        const progressPercent = dur > 0 ? Math.max(0, Math.min(100, pos / dur * 100)) : 0;
        const posterThumbHtml = safePoster
          ? '<img class="history-vod-thumb" src="' + safePoster + '" alt="" loading="lazy" referrerpolicy="no-referrer" style="width:58px;height:78px;flex:0 0 58px;object-fit:cover;border-radius:7px;background:#111827;">'
          : '<div class="history-vod-thumb" style="width:58px;height:78px;flex:0 0 58px;display:flex;align-items:center;justify-content:center;border-radius:7px;background:#1e293b;color:#64748b;font-size:10px;">暂无海报</div>';
        return `
          <div class="telemetry-box focusable history-card" tabindex="0" style="display:flex;flex-direction:row;align-items:flex-start;gap:11px;padding:12px;">
            ${posterThumbHtml}
            <div style="min-width:0;flex:1;display:flex;flex-direction:column;gap:5px;">
              <div class="history-vod-title" style="font-size:14px;font-weight:700;line-height:1.35;word-break:break-word;">${safeBaseTitle}</div>
              <div class="history-file-name" style="font-size:12px;color:#94a3b8;line-height:1.35;word-break:break-all;">${safeFileName}</div>
              <div style="height:4px;background:rgba(148,163,184,.22);border-radius:99px;overflow:hidden;margin-top:3px;">
                <div class="history-progress-fill" style="height:100%;width:${progressPercent.toFixed(1)}%;background:#38bdf8;border-radius:99px;"></div>
              </div>
              <div style="display:flex;justify-content:space-between;gap:8px;align-items:center;font-size:11px;color:#38bdf8;">
                <span>${posText}</span><span>${dur > 0 ? formatHistoryTime(dur) : "时长未知"}</span>
              </div>
              ${audioTrackHtml}
              <div style="display:flex;gap:8px;align-items:center;margin-top:3px;">
                <button class="btn-primary-sm history-resume-btn" data-idx="${idx}" type="button" style="flex:1;">▶ 继续播放</button>
                <button class="btn-secondary-sm history-del-btn" data-idx="${idx}" type="button">删除</button>
              </div>
            </div>
          </div>
        `;'''
s = s[:start] + replacement + s[end:]
html.write_text(s, encoding="utf-8")
print("Applied compact FongMi-style History rows with title, episode/file name, and playback progress bar.")
