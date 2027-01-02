import os, re
from pathlib import Path
root = Path(os.environ.get("GRADLE_DIR") or os.environ["PROJECT_ROOT"])
main = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
s = main.read_text(encoding="utf-8")
anchor = "    private fun showPlayerHudTemporarily("
if anchor not in s:
    print("Player default-focus patch skipped: current player HUD uses a different helper layout.")
    raise SystemExit(0)
helper = """    private fun focusFirstPlayerHudControl() {
        if (miniPreviewActive) return
        if (::nativePlayerContainer.isInitialized) {
            nativePlayerContainer.descendantFocusability = ViewGroup.FOCUS_AFTER_DESCENDANTS
        }
        hudTvFocusActive = true
        mainHandler.removeCallbacks(hideHudRunnable)
        mainHandler.postDelayed(hideHudRunnable, 5000L)
        val buttons = nativeHudButtons()
        buttons.forEach { it.isFocusable = true; it.isFocusableInTouchMode = true }
        val nextEpisode = nextEpBtn?.takeIf { button -> buttons.any { it === button } }
        val playPause = nativePlayPauseBtn.takeIf { button -> buttons.any { it === button } }
        (nextEpisode ?: playPause ?: buttons.firstOrNull())?.requestFocus()
    }

"""
s = re.sub(r"    private fun focusFirstPlayerHudControl\(\) \{.*?\n    \}\n", "", s, count=1, flags=re.S)
s = s.replace(anchor, helper + anchor, 1)
start = s.find("    private fun toggleNativePlayPause() {")
if start < 0: raise SystemExit("Could not locate toggleNativePlayPause()")
end = s.find("\n    private fun ", start + 10)
if end < 0: end = len(s)
body = s[start:end]
if "focusNativePlayPauseButton()" not in body:
    body, count = re.subn(r"(showPlayerHudTemporarily\([^\n]*\)\n)", r"\1        focusNativePlayPauseButton()\n", body, count=1)
    if count != 1: raise SystemExit("Could not insert Play/Pause focus into hidden-HUD OK handler")
    s = s[:start] + body + s[end:]
if "private fun focusNativePlayPauseButton()" not in s:
    raise SystemExit("Missing focusNativePlayPauseButton() helper")
main.write_text(s, encoding="utf-8")
print("Installed stable Next Episode menu focus and hidden-HUD OK Play/Pause focus.")
