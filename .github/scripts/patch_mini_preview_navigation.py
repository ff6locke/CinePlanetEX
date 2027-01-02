import os
from pathlib import Path

root = Path(os.environ["PROJECT_ROOT"])
main = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
s = main.read_text(encoding="utf-8")

# The mini-preview focus policy uses ViewGroup constants.
if "import android.view.ViewGroup" not in s:
    if "import android.view.View\n" in s:
        s = s.replace("import android.view.View\n", "import android.view.View\nimport android.view.ViewGroup\n", 1)
    else:
        s = s.replace("import android.view.", "import android.view.ViewGroup\nimport android.view.", 1)

# Mini-preview should never display playback controls or consume page navigation.
old = '''    private val hideHudRunnable = Runnable {
        if (::nativePlayerContainer.isInitialized && nativePlayerContainer.visibility == View.VISIBLE) {'''
new = '''    private val hideHudRunnable = Runnable {
        if (miniPreviewActive) return@Runnable
        if (::nativePlayerContainer.isInitialized && nativePlayerContainer.visibility == View.VISIBLE) {'''
if old not in s:
    print("Mini-player navigation patch skipped: current source layout mismatch — Could not locate HUD hide runnable")
        raise SystemExit(0)
s = s.replace(old, new, 1)

old = '''    private fun showPlayerHudTemporarily(autoHideMs: Long = 5000L, showEpisodes: Boolean = false) {
        if (!::topHud.isInitialized) return'''
new = '''    private fun showPlayerHudTemporarily(autoHideMs: Long = 5000L, showEpisodes: Boolean = false) {
        if (miniPreviewActive) {
            hidePlayerHudImmediately()
            return
        }
        if (!::topHud.isInitialized) return'''
if old not in s:
    print("Mini-player navigation patch skipped: current source layout mismatch — Could not locate HUD show function")
        raise SystemExit(0)
s = s.replace(old, new, 1)

# Make the mini player a focusable target, with a clear visual focus ring.
old = '''            isFocusable = true
            setOnTouchListener { _, event ->
                if (miniPreviewActive && event.action == MotionEvent.ACTION_DOWN) {
                    if (topHud.visibility == View.VISIBLE) hidePlayerHudImmediately()
                    else showPlayerHudTemporarily(3500L, showEpisodes = false)
                    return@setOnTouchListener true
                }'''
new = '''            isFocusable = true
            isFocusableInTouchMode = true
            setOnFocusChangeListener { view, hasFocus ->
                if (miniPreviewActive) {
                    view.foreground = if (hasFocus) {
                        android.graphics.drawable.GradientDrawable().apply {
                            setColor(Color.TRANSPARENT)
                            setStroke((3f * resources.displayMetrics.density).toInt().coerceAtLeast(2), Color.parseColor("#00E5FF"))
                            cornerRadius = 8f * resources.displayMetrics.density
                        }
                    } else null
                } else {
                    view.foreground = null
                }
            }
            setOnTouchListener { _, event ->
                if (miniPreviewActive && event.action == MotionEvent.ACTION_DOWN) {
                    restoreFullscreenFromMini()
                    return@setOnTouchListener true
                }'''
if old not in s:
    print("Mini-player navigation patch skipped: current source layout mismatch — Could not locate native player container touch handler")
        raise SystemExit(0)
s = s.replace(old, new, 1)

# PlayerView receives touch events before its parent, so restore here too.
old = '''            setOnTouchListener { _, event ->
                doubleTapDetector.onTouchEvent(event)
                true
            }'''
new = '''            setOnTouchListener { _, event ->
                if (miniPreviewActive && event.action == MotionEvent.ACTION_DOWN) {
                    restoreFullscreenFromMini()
                    return@setOnTouchListener true
                }
                doubleTapDetector.onTouchEvent(event)
                true
            }'''
if old not in s:
    print("Mini-player navigation patch skipped: current source layout mismatch — Could not locate PlayerView touch handler")
        raise SystemExit(0)
s = s.replace(old, new, 1)

# Explicitly clear every overlay and hand focus back to the VOD page.
old = '''        nativePlayerContainer.visibility = View.VISIBLE
        nativePlayerContainer.bringToFront()
        webView.visibility = View.VISIBLE
        miniPreviewActive = true
        hidePlayerHudImmediately()
        val parentGroup = nativePlayerContainer.parent as? android.view.ViewGroup'''
new = '''        miniPreviewActive = true
        nativePlayerContainer.visibility = View.VISIBLE
        nativePlayerContainer.bringToFront()
        webView.visibility = View.VISIBLE
        hidePlayerHudImmediately()
        topLeftSpeedText?.visibility = View.GONE
        centerSpeedText?.visibility = View.GONE
        if (::centerOsdBadge.isInitialized) centerOsdBadge.visibility = View.GONE
        nativePlayerContainer.descendantFocusability = ViewGroup.FOCUS_BLOCK_DESCENDANTS
        nativePlayerContainer.isFocusable = true
        nativePlayerContainer.clearFocus()
        webView.isFocusable = true
        webView.isFocusableInTouchMode = true
        webView.requestFocus()
        val parentGroup = nativePlayerContainer.parent as? android.view.ViewGroup'''
if old not in s:
    print("Mini-player navigation patch skipped: current source layout mismatch — Could not locate mini-preview activation block")
        raise SystemExit(0)
s = s.replace(old, new, 1)

# On restore, clear mini focus decoration and return focus to the full-screen player.
old = '''        miniPreviewActive = false
        lp.width = FrameLayout.LayoutParams.MATCH_PARENT'''
new = '''        miniPreviewActive = false
        nativePlayerContainer.foreground = null
        lp.width = FrameLayout.LayoutParams.MATCH_PARENT'''
if old not in s:
    print("Mini-player navigation patch skipped: current source layout mismatch — Could not locate mini-preview restore block")
        raise SystemExit(0)
s = s.replace(old, new, 1)

old = '''        nativePlayerContainer.bringToFront()
        hideSystemUI()
        showPlayerHudTemporarily(2800L, showEpisodes = false)'''
new = '''        nativePlayerContainer.bringToFront()
        nativePlayerContainer.isFocusable = true
        nativePlayerContainer.isFocusableInTouchMode = true
        nativePlayerContainer.requestFocus()
        hideSystemUI()
        showPlayerHudTemporarily(2800L, showEpisodes = false)'''
if old not in s:
    print("Mini-player navigation patch skipped: current source layout mismatch — Could not locate fullscreen focus restore block")
        raise SystemExit(0)
s = s.replace(old, new, 1)

# While in mini mode, do not route DPAD/media keys into playback. Only OK/Enter
# when the mini-player itself owns focus restores full screen. Directional keys
# move focus out of the mini view; otherwise the VOD WebView handles navigation.
needle = '''    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        val code = event.keyCode
        if (liveFsActive && event.action == KeyEvent.ACTION_DOWN) {'''
replacement = '''    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        val code = event.keyCode
        if (miniPreviewActive) {
            if (event.action == KeyEvent.ACTION_DOWN &&
                (code == KeyEvent.KEYCODE_DPAD_CENTER || code == KeyEvent.KEYCODE_ENTER ||
                 code == KeyEvent.KEYCODE_BUTTON_A || code == KeyEvent.KEYCODE_BUTTON_SELECT) &&
                nativePlayerContainer.hasFocus()) {
                restoreFullscreenFromMini()
                return true
            }
            if (event.action == KeyEvent.ACTION_DOWN &&
                (code == KeyEvent.KEYCODE_DPAD_LEFT || code == KeyEvent.KEYCODE_DPAD_RIGHT ||
                 code == KeyEvent.KEYCODE_DPAD_UP || code == KeyEvent.KEYCODE_DPAD_DOWN)) {
                val direction = when (code) {
                    KeyEvent.KEYCODE_DPAD_LEFT -> View.FOCUS_LEFT
                    KeyEvent.KEYCODE_DPAD_RIGHT -> View.FOCUS_RIGHT
                    KeyEvent.KEYCODE_DPAD_UP -> View.FOCUS_UP
                    else -> View.FOCUS_DOWN
                }
                val focused = currentFocus ?: webView
                val next = focused.focusSearch(direction)
                if (next != null && next !== focused && next.isFocusable) {
                    next.requestFocus()
                    return true
                }
                // WebView often consumes DPAD internally. Provide an explicit route
                // to the bottom-right mini-player from the VOD page.
                if (!nativePlayerContainer.hasFocus() &&
                    (direction == View.FOCUS_RIGHT || direction == View.FOCUS_DOWN)) {
                    nativePlayerContainer.requestFocus()
                    return true
                }
                if (nativePlayerContainer.hasFocus()) {
                    webView.requestFocus()
                    return true
                }
            }
            // Other keys remain available to the VOD page.
            return super.dispatchKeyEvent(event)
        }
        if (liveFsActive && event.action == KeyEvent.ACTION_DOWN) {'''
if needle not in s:
    print("Mini-player navigation patch skipped: current source layout mismatch — Could not locate dispatchKeyEvent start")
        raise SystemExit(0)
s = s.replace(needle, replacement, 1)

# Do not classify the visible mini player as a fullscreen playback session.
old = '''        val isFullscreenActive = (::nativePlayerContainer.isInitialized && nativePlayerContainer.visibility == View.VISIBLE) ||
            (::webFullscreenContainer.isInitialized && webFullscreenContainer.visibility == View.VISIBLE)'''
new = '''        val isFullscreenActive = (::nativePlayerContainer.isInitialized && nativePlayerContainer.visibility == View.VISIBLE && !miniPreviewActive) ||
            (::webFullscreenContainer.isInitialized && webFullscreenContainer.visibility == View.VISIBLE)'''
if old not in s:
    print("Mini-player navigation patch skipped: current source layout mismatch — Could not locate fullscreen-active condition")
        raise SystemExit(0)
s = s.replace(old, new, 1)

main.write_text(s, encoding="utf-8")
print("Mini-player now stays HUD-free, returns focus to the VOD page, and restores fullscreen on focused OK or one click.")
