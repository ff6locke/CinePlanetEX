import os
from pathlib import Path

root = Path(os.environ.get("GRADLE_DIR") or os.environ["PROJECT_ROOT"])
main = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
s = main.read_text(encoding="utf-8")

if "private fun navigatePlayerHudFocus(keyCode: Int): Boolean" not in s:
    anchor = "    private fun showPlayerHudTemporarily("
    if anchor not in s:
        raise SystemExit("Could not locate player HUD helper insertion point")
    helper = r'''    // Navigate every visible player control with the remote's four-way D-pad.
    // Left/right seek only while the HUD is hidden; when the HUD is visible they
    // move focus just like up/down.
    private fun navigatePlayerHudFocus(keyCode: Int): Boolean {
        if (!::topHud.isInitialized) return true
        val hudVisible = topHud.visibility == View.VISIBLE
        if (!hudVisible) {
            showPlayerHudTemporarily(5000L, showEpisodes = false)
            focusFirstPlayerHudControl()
            return true
        }

        val candidates = mutableListOf<View>()
        fun collect(view: View) {
            if (view.visibility != View.VISIBLE || !view.isShown || !view.isEnabled) return
            if (view.isFocusable && view !is ViewGroup) candidates.add(view)
            if (view is ViewGroup) {
                for (i in 0 until view.childCount) collect(view.getChildAt(i))
            }
        }
        if (::episodeStripHud.isInitialized && episodeStripHud.visibility == View.VISIBLE) collect(episodeStripHud)
        if (::bottomHud.isInitialized && bottomHud.visibility == View.VISIBLE) collect(bottomHud)
        if (::topHud.isInitialized && topHud.visibility == View.VISIBLE) collect(topHud)
        val controls = candidates.distinct()
        if (controls.isEmpty()) return true

        hudTvFocusActive = true
        mainHandler.removeCallbacks(hideHudRunnable)
        mainHandler.postDelayed(hideHudRunnable, 5000L)

        val focused = currentFocus?.takeIf { it in controls }
        if (focused == null) {
            controls.first().requestFocus()
            return true
        }

        val direction = when (keyCode) {
            KeyEvent.KEYCODE_DPAD_LEFT -> View.FOCUS_LEFT
            KeyEvent.KEYCODE_DPAD_RIGHT -> View.FOCUS_RIGHT
            KeyEvent.KEYCODE_DPAD_UP -> View.FOCUS_UP
            else -> View.FOCUS_DOWN
        }
        val nativeNext = focused.focusSearch(direction)
        if (nativeNext != null && nativeNext !== focused && nativeNext in controls) {
            nativeNext.requestFocus()
            return true
        }

        val from = android.graphics.Rect()
        focused.getGlobalVisibleRect(from)
        val fx = from.centerX()
        val fy = from.centerY()
        val directional = controls.mapNotNull { candidate ->
            if (candidate === focused) return@mapNotNull null
            val rect = android.graphics.Rect()
            if (!candidate.getGlobalVisibleRect(rect)) return@mapNotNull null
            val dx = rect.centerX() - fx
            val dy = rect.centerY() - fy
            val primary = when (direction) {
                View.FOCUS_LEFT -> -dx
                View.FOCUS_RIGHT -> dx
                View.FOCUS_UP -> -dy
                else -> dy
            }
            if (primary <= 0) return@mapNotNull null
            val secondary = if (direction == View.FOCUS_LEFT || direction == View.FOCUS_RIGHT) kotlin.math.abs(dy) else kotlin.math.abs(dx)
            Triple(candidate, primary, secondary)
        }
        val next = directional.minWithOrNull(
            compareBy<Triple<View, Int, Int>> { it.second * 4 + it.third }
        )?.first
        if (next != null) {
            next.requestFocus()
        } else {
            // Wrap to the opposite edge when no control exists in that direction.
            val wrap = controls.minByOrNull { candidate ->
                val rect = android.graphics.Rect()
                candidate.getGlobalVisibleRect(rect)
                when (direction) {
                    View.FOCUS_LEFT -> -rect.centerX()
                    View.FOCUS_RIGHT -> rect.centerX()
                    View.FOCUS_UP -> -rect.centerY()
                    else -> rect.centerY()
                }
            }
            wrap?.requestFocus()
        }
        return true
    }

'''
    s = s.replace(anchor, helper + anchor, 1)

old_up = '''                KeyEvent.KEYCODE_DPAD_UP -> {
                    if (!hudVisible) {
                        showPlayerHudTemporarily(7000L, showEpisodes = false)
                        focusFirstPlayerHudControl()
                        return true
                    }
                    val focused = currentFocus
                    val next = focused?.focusSearch(View.FOCUS_UP)
                    if (next != null && next !== nativePlayerContainer && next !== playerView) {
                        next.requestFocus()
                    } else {
                        focusFirstPlayerHudControl()
                    }
                    return true
                }'''
new_up = '''                KeyEvent.KEYCODE_DPAD_UP -> {
                    navigatePlayerHudFocus(keyCode)
                    return true
                }'''
if old_up in s:
    s = s.replace(old_up, new_up, 1)
elif new_up not in s:
    raise SystemExit("Could not locate D-pad UP player handler")

old_down = '''                KeyEvent.KEYCODE_DPAD_DOWN -> {
                    if (!hudVisible) {
                        showPlayerHudTemporarily(7000L, showEpisodes = false)
                        focusFirstPlayerHudControl()
                        return true
                    }
                    val focused = currentFocus
                    val next = focused?.focusSearch(View.FOCUS_DOWN)
                    if (next != null && next !== nativePlayerContainer && next !== playerView) {
                        next.requestFocus()
                    } else {
                        hidePlayerHudImmediately()
                    }
                    return true
                }'''
new_down = '''                KeyEvent.KEYCODE_DPAD_DOWN -> {
                    navigatePlayerHudFocus(keyCode)
                    return true
                }'''
if old_down in s:
    s = s.replace(old_down, new_down, 1)
elif new_down not in s:
    raise SystemExit("Could not locate D-pad DOWN player handler")

old_left = '''                KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_MEDIA_REWIND -> {
                    if (hudTvFocusActive && hudVisible && keyCode == KeyEvent.KEYCODE_DPAD_LEFT) {
                        val focused = currentFocus
                        val next = focused?.focusSearch(View.FOCUS_LEFT)
                        if (next != null && next !== nativePlayerContainer && next !== playerView) {
                            next.requestFocus()
                            return true
                        }
                    }
                    run {'''
new_left = '''                KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_MEDIA_REWIND -> {
                    if (hudVisible && keyCode == KeyEvent.KEYCODE_DPAD_LEFT) {
                        navigatePlayerHudFocus(keyCode)
                        return true
                    }
                    run {'''
if old_left in s:
    s = s.replace(old_left, new_left, 1)
elif new_left not in s:
    raise SystemExit("Could not locate D-pad LEFT player handler")

old_right = '''                KeyEvent.KEYCODE_DPAD_RIGHT, KeyEvent.KEYCODE_MEDIA_FAST_FORWARD -> {
                    if (hudTvFocusActive && hudVisible && keyCode == KeyEvent.KEYCODE_DPAD_RIGHT) {
                        val focused = currentFocus
                        val next = focused?.focusSearch(View.FOCUS_RIGHT)
                        if (next != null && next !== nativePlayerContainer && next !== playerView) {
                            next.requestFocus()
                            return true
                        }
                    }
                    run {'''
new_right = '''                KeyEvent.KEYCODE_DPAD_RIGHT, KeyEvent.KEYCODE_MEDIA_FAST_FORWARD -> {
                    if (hudVisible && keyCode == KeyEvent.KEYCODE_DPAD_RIGHT) {
                        navigatePlayerHudFocus(keyCode)
                        return true
                    }
                    run {'''
if old_right in s:
    s = s.replace(old_right, new_right, 1)
elif new_right not in s:
    raise SystemExit("Could not locate D-pad RIGHT player handler")

old_dispatch = '''        if (isFullscreenActive) {
            if (event.action == KeyEvent.ACTION_DOWN && event.repeatCount == 0) {
                handleRemotePlaybackKey(code)
            } else if (event.action == KeyEvent.ACTION_DOWN && (!hudTvFocusActive || topHud.visibility != View.VISIBLE) && (code == KeyEvent.KEYCODE_DPAD_LEFT || code == KeyEvent.KEYCODE_DPAD_RIGHT || code == KeyEvent.KEYCODE_MEDIA_REWIND || code == KeyEvent.KEYCODE_MEDIA_FAST_FORWARD)) {
                handleRemotePlaybackKey(code)
            }
            return true
        }'''
new_dispatch = '''        if (isFullscreenActive) {
            val dpadArrow = code == KeyEvent.KEYCODE_DPAD_LEFT || code == KeyEvent.KEYCODE_DPAD_RIGHT ||
                code == KeyEvent.KEYCODE_DPAD_UP || code == KeyEvent.KEYCODE_DPAD_DOWN
            val focusRepeat = event.action == KeyEvent.ACTION_DOWN && event.repeatCount > 0 &&
                hudTvFocusActive && ::topHud.isInitialized && topHud.visibility == View.VISIBLE && dpadArrow
            if (event.action == KeyEvent.ACTION_DOWN && (event.repeatCount == 0 || focusRepeat)) {
                handleRemotePlaybackKey(code)
            } else if (event.action == KeyEvent.ACTION_DOWN && (!hudTvFocusActive || topHud.visibility != View.VISIBLE) &&
                (code == KeyEvent.KEYCODE_DPAD_LEFT || code == KeyEvent.KEYCODE_DPAD_RIGHT ||
                 code == KeyEvent.KEYCODE_MEDIA_REWIND || code == KeyEvent.KEYCODE_MEDIA_FAST_FORWARD)) {
                handleRemotePlaybackKey(code)
            }
            return true
        }'''
if old_dispatch in s:
    s = s.replace(old_dispatch, new_dispatch, 1)
elif new_dispatch not in s:
    raise SystemExit("Could not locate fullscreen D-pad dispatch block")

main.write_text(s, encoding="utf-8")
print("Player D-pad navigation restored: four-way focus movement while HUD is visible; left/right seek while HUD is hidden.")
