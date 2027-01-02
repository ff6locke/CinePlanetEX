import os
from pathlib import Path

root = Path(os.environ["PROJECT_ROOT"])
main = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
s = main.read_text(encoding="utf-8")

old = """        nativePlayerContainer.isFocusable = true
        nativePlayerContainer.isFocusableInTouchMode = true
        nativePlayerContainer.requestFocus()
        hideSystemUI()
        showPlayerHudTemporarily(2800L, showEpisodes = false)
"""
new = """        // Mini mode blocks all descendants so the VOD page can receive DPAD.
        // Restore descendant focus before showing the fullscreen HUD; otherwise
        // the container keeps focus and every DPAD key falls back to playback.
        nativePlayerContainer.descendantFocusability = ViewGroup.FOCUS_AFTER_DESCENDANTS
        nativePlayerContainer.isFocusable = false
        nativePlayerContainer.isFocusableInTouchMode = false
        nativePlayerContainer.clearFocus()
        hideSystemUI()
        showPlayerHudTemporarily(7000L, showEpisodes = false)
        nativePlayerContainer.post {
            focusFirstPlayerHudControl()
        }
"""
if old in s:
    s = s.replace(old, new, 1)
elif "nativePlayerContainer.descendantFocusability = ViewGroup.FOCUS_AFTER_DESCENDANTS" not in s:
    print("Native player focus restore patch skipped: current fullscreen restore code already differs.")
    raise SystemExit(0)

# Make OK activate the focused HUD control, not silently toggle playback when
# the fullscreen container itself still owns focus.
old = """                KeyEvent.KEYCODE_DPAD_CENTER, KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER, KeyEvent.KEYCODE_BUTTON_A -> {
                    if (hudTvFocusActive && hudVisible) {
                        val focused = currentFocus
                        if (focused != null && focused.isFocusable && focused !== nativePlayerContainer && focused !== playerView) {
                            focused.performClick()
                            return true
                        }
                    }
                    toggleNativePlayPause()
                    return true
                }
"""
new = """                KeyEvent.KEYCODE_DPAD_CENTER, KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER, KeyEvent.KEYCODE_BUTTON_A -> {
                    if (hudVisible) {
                        val buttons = nativeHudButtons()
                        val focused = currentFocus
                        if (focused != null && buttons.any { it === focused }) {
                            focused.performClick()
                        } else {
                            focusFirstPlayerHudControl()
                        }
                        return true
                    }
                    toggleNativePlayPause()
                    return true
                }
"""
if old in s:
    s = s.replace(old, new, 1)
elif "val buttons = nativeHudButtons()" not in s[s.index("private fun handleRemotePlaybackKey"):s.index("override fun dispatchKeyEvent")]:
    raise SystemExit("Could not locate native player OK-key block")

# While the native HUD is visible, left/right must navigate its controls.
# Seeking is only the fallback when the HUD is hidden.
s = s.replace(
    "if (hudTvFocusActive && hudVisible && keyCode == KeyEvent.KEYCODE_DPAD_LEFT) {",
    "if (hudVisible && keyCode == KeyEvent.KEYCODE_DPAD_LEFT) {", 1
)
s = s.replace(
    "if (hudTvFocusActive && hudVisible && keyCode == KeyEvent.KEYCODE_DPAD_RIGHT) {",
    "if (hudVisible && keyCode == KeyEvent.KEYCODE_DPAD_RIGHT) {", 1
)

# Make the first control focus request resilient to the container's old mini
# preview focus policy and ensure the TV focus mode is activated.
old = """    private fun focusFirstPlayerHudControl() {
        hudTvFocusActive = true
"""
new = """    private fun focusFirstPlayerHudControl() {
        if (miniPreviewActive) return
        if (::nativePlayerContainer.isInitialized) {
            nativePlayerContainer.descendantFocusability = ViewGroup.FOCUS_AFTER_DESCENDANTS
        }
        hudTvFocusActive = true
"""
if old in s:
    s = s.replace(old, new, 1)
elif "private fun focusFirstPlayerHudControl() {\n        if (miniPreviewActive) return" not in s:
    raise SystemExit("Could not locate focusFirstPlayerHudControl")

main.write_text(s, encoding="utf-8")
print("Restored native HUD descendant focus after mini preview and routed OK/left/right to focused buttons.")
