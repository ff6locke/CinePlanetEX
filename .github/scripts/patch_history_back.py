import os
from pathlib import Path

root = Path(os.environ["PROJECT_ROOT"])
html = root / "app/src/main/assets/index.html"
s = html.read_text(encoding="utf-8")

# Make only the clock glyph smaller; keep the History tab label and hit target unchanged.
old_icon = '<button class="nav-tab" data-view="historyView" type="button">🕒 历史</button>'
new_icon = '<button class="nav-tab" data-view="historyView" type="button"><span style="font-size:11px;vertical-align:1px;">🕒</span> 历史</button>'
if old_icon in s:
    s = s.replace(old_icon, new_icon, 1)
elif new_icon not in s:
    raise SystemExit("Could not find History navigation tab to resize its icon")

# When resuming a VOD from History, the modal is rebuilt asynchronously. Explicitly
# refresh the native preview rectangle immediately before selecting the episode so
# Back returns the player to the episode preview in the full VOD detail page.
old = '''                if (targetBtn) {
                  clearInterval(autoPlayTimer);
                  targetBtn.click();
                } else if (tries >= 25) {'''
new = '''                if (targetBtn) {
                  clearInterval(autoPlayTimer);
                  const syncHistoryVodPreview = () => {
                    try {
                      const video = document.getElementById("modalVideoPlayer");
                      const stage = video && video.closest(".preview-stage");
                      const rect = stage && stage.getBoundingClientRect();
                      if (rect && rect.width > 0 && rect.height > 0 &&
                          window.OktvNative && typeof window.OktvNative.setNativePreviewBounds === "function") {
                        window.OktvNative.setNativePreviewBounds(rect.left, rect.top, rect.width, rect.height);
                        return true;
                      }
                    } catch (_) {}
                    return false;
                  };
                  syncHistoryVodPreview();
                  requestAnimationFrame(syncHistoryVodPreview);
                  setTimeout(syncHistoryVodPreview, 120);
                  setTimeout(syncHistoryVodPreview, 350);
                  targetBtn.click();
                } else if (tries >= 25) {'''
if old not in s:
    raise SystemExit("Could not find History VOD episode auto-select block")
s = s.replace(old, new, 1)
html.write_text(s, encoding="utf-8")
print("Resized the History clock icon and synchronized native preview bounds when resuming a History VOD.")
