import os
from pathlib import Path

root = Path(os.environ["PROJECT_ROOT"])
main = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
s = main.read_text(encoding="utf-8")

# The initial OK press shows the HUD after pausing/playing. Keep focus on the
# play/pause button instead of leaving focus on the first top-row button (Back).
marker = "    private fun toggleNativePlayPause() {\n"
helper = """    private fun focusNativePlayPauseButton() {
        if (miniPreviewActive || !::nativePlayPauseBtn.isInitialized) return
        nativePlayPauseBtn.isFocusable = true
        nativePlayPauseBtn.isFocusableInTouchMode = true
        hudTvFocusActive = true
        nativePlayPauseBtn.requestFocus()
    }

"""
if helper not in s:
    if marker not in s:
        raise SystemExit("Could not locate toggleNativePlayPause")
    s = s.replace(marker, helper + marker, 1)

# Focus play/pause after the HUD is revealed by the OK/play-pause action.
s = s.replace(
    "            showPlayerHudTemporarily(2500L)\n            return\n",
    "            showPlayerHudTemporarily(2500L)\n            focusNativePlayPauseButton()\n            return\n", 1
)
s = s.replace(
    "            showPlayerHudTemporarily(15000L)\n",
    "            showPlayerHudTemporarily(15000L)\n            focusNativePlayPauseButton()\n", 1
)
s = s.replace(
    "            showPlayerHudTemporarily(2200L)\n",
    "            showPlayerHudTemporarily(2200L)\n            focusNativePlayPauseButton()\n", 1
)

# The default HUD focus must be play/pause, never the Return button or episode
# navigation control.
old = """        val preferred = nextEpBtn?.takeIf { it in buttons }
        val target = preferred ?: buttons.firstOrNull()
        target?.requestFocus()
"""
new = """        val target = nativePlayPauseBtn.takeIf { it in buttons }
            ?: buttons.firstOrNull { it.contentDescription?.toString()?.contains("播放") == true }
            ?: buttons.firstOrNull()
        target?.requestFocus()
"""
if old in s:
    s = s.replace(old, new, 1)
elif "val target = nativePlayPauseBtn.takeIf { it in buttons }" not in s:
    # patch_player_default_focus.py already installs the requested Next Episode
    # default. Do not overwrite that behavior with the older Play/Pause default.
    if "nextEpisode ?: playPause" not in s:
        raise SystemExit("Could not verify the current default HUD focus selection")

# Do not wrap to an unrelated button when there is no control in the requested
# geometric direction. In particular UP/DOWN must never become LEFT/RIGHT.
old = """        val next = candidates.minWithOrNull(compareBy<Triple<View, Int, Int>>({ it.second + it.third * 2 }, { it.third }))?.first
            ?: buttons[(buttons.indexOf(current) + 1) % buttons.size]
        return next.requestFocus()
"""
new = """        val next = candidates.minWithOrNull(compareBy<Triple<View, Int, Int>>({ it.second + it.third * 2 }, { it.third }))?.first
            ?: return false
        return next.requestFocus()
"""
if old in s:
    s = s.replace(old, new, 1)
elif "?: return false\n        return next.requestFocus()" not in s:
    raise SystemExit("Could not locate directional focus fallback")

# UP/DOWN move only to controls actually above/below the current button. If no
# vertical neighbour exists, keep the current selection instead of resetting.
s = s.replace(
    "                    if (!moveNativeHudFocus(View.FOCUS_UP)) focusFirstPlayerHudControl()\n",
    "                    moveNativeHudFocus(View.FOCUS_UP)\n", 1
)
s = s.replace(
    "                    if (!moveNativeHudFocus(View.FOCUS_DOWN)) focusFirstPlayerHudControl()\n",
    "                    moveNativeHudFocus(View.FOCUS_DOWN)\n", 1
)

# When the HUD is hidden, seek keys stay in seek mode. Do not reveal the HUD
# during the first seek repeat; otherwise subsequent held repeats become
# button-navigation events.
s = s.replace(
    '                        showPlayerHudTemporarily(2600L)\n',
    '                        // Keep the HUD hidden while seeking; held DPAD repeats must continue seeking.\n',
    2
)

main.write_text(s, encoding="utf-8")
print("Fixed play/pause initial focus, true geometric UP/DOWN navigation, and continuous hidden-HUD seeking.")
