import os
from pathlib import Path

root = Path(os.environ.get("GRADLE_DIR") or os.environ["PROJECT_ROOT"])
main = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
s = main.read_text(encoding="utf-8")

# Opening the visible player menu should land on Next Episode. This is
# deliberately separate from the hidden-HUD OK action, which toggles playback
# and focuses the Play/Pause button via focusNativePlayPauseButton().
start = s.find("    private fun focusFirstPlayerHudControl() {")
end = s.find("\n    private fun playerHudFocusableTargets()", start)
if start < 0 or end < 0:
    raise SystemExit("Could not locate player HUD initial-focus helper")

replacement = """    private fun focusFirstPlayerHudControl() {
        if (miniPreviewActive) return
        if (::nativePlayerContainer.isInitialized) {
            nativePlayerContainer.descendantFocusability = ViewGroup.FOCUS_AFTER_DESCENDANTS
        }
        hudTvFocusActive = true
        mainHandler.removeCallbacks(hideHudRunnable)
        mainHandler.postDelayed(hideHudRunnable, 5000L)
        val targets = playerHudFocusableTargets()
        val nextEpisode = nextEpBtn?.takeIf { button ->
            targets.any { it === button }
        }
        val playPause = nativePlayPauseBtn.takeIf { button ->
            targets.any { it === button }
        }
        requestPlayerHudFocus(nextEpisode ?: playPause ?: targets.firstOrNull())
    }
"""
s = s[:start] + replacement + s[end:]

# The hidden-HUD OK action must continue through toggleNativePlayPause(), and
# that method must move focus to the native play/pause control after revealing
# the HUD. Fail the patch rather than silently shipping a partial behavior.
toggle_start = s.find("    private fun toggleNativePlayPause() {")
if toggle_start < 0:
    raise SystemExit("Could not locate toggleNativePlayPause()")
toggle_end = s.find("\n    private fun ", toggle_start + 10)
if toggle_end < 0:
    toggle_end = len(s)
toggle_body = s[toggle_start:toggle_end]
if "focusNativePlayPauseButton()" not in toggle_body:
    # Insert after the first HUD-show call in the toggle handler.
    import re
    toggle_body, count = re.subn(
        r"(showPlayerHudTemporarily\([^\n]*\)\n)",
        r"\1            focusNativePlayPauseButton()\n",
        toggle_body,
        count=1,
    )
    if count != 1:
        raise SystemExit("Could not ensure hidden-HUD OK focuses Play/Pause")
    s = s[:toggle_start] + toggle_body + s[toggle_end:]

main.write_text(s, encoding="utf-8")
print("Player menu opens on Next Episode; hidden-HUD OK pauses/plays and focuses Play/Pause.")
