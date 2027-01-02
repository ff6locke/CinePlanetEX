import os
from pathlib import Path

root = Path(os.environ["PROJECT_ROOT"])
main = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
s = main.read_text(encoding="utf-8")

# The native player container stays visible behind HTML5 custom fullscreen.
# Do not let its earlier key handler consume the remote's DPAD events.
handler_start = s.index("    private fun handleRemotePlaybackKey(keyCode: Int): Boolean {")
handler_end = s.index("\n    override fun dispatchKeyEvent", handler_start)
handler = s[handler_start:handler_end]
native_guard = """        if (::nativePlayerContainer.isInitialized && nativePlayerContainer.visibility == View.VISIBLE) {"""
native_guard_fixed = """        if (::nativePlayerContainer.isInitialized && nativePlayerContainer.visibility == View.VISIBLE && customWebView == null) {"""
if native_guard in handler:
    handler = handler.replace(native_guard, native_guard_fixed, 1)
elif native_guard_fixed not in handler:
    print("Web fullscreen DPAD patch skipped: Missing native player key-handler guard")
    raise SystemExit(0)
s = s[:handler_start] + handler + s[handler_end:]

# Clean up the native fullscreen HUD when Chromium closes its custom view.
on_hide_old = """                override fun onHideCustomView() {
                    if (customWebView == null) return
                    webFullscreenContainer.visibility = View.GONE
                    webFullscreenContainer.removeAllViews()"""
on_hide_new = """                override fun onHideCustomView() {
                    if (customWebView == null) return
                    mainHandler.removeCallbacks(webFullscreenHudHideRunnable)
                    webFullscreenHud = null
                    webFullscreenHudButtons.clear()
                    webFullscreenContainer.visibility = View.GONE
                    webFullscreenContainer.removeAllViews()"""
if on_hide_old in s:
    s = s.replace(on_hide_old, on_hide_new, 1)

anchor = "    private var customViewCallback: WebChromeClient.CustomViewCallback? = null\n"
fields = """    private var customViewCallback: WebChromeClient.CustomViewCallback? = null
    private var webFullscreenHud: android.widget.LinearLayout? = null
    private val webFullscreenHudButtons = mutableListOf<android.widget.TextView>()
    private var webFullscreenHudIndex = 2
    private val webFullscreenHudHideRunnable = Runnable { hideWebFullscreenHud() }
"""
if "private var webFullscreenHud:" not in s:
    if anchor not in s:
        print("Web fullscreen DPAD patch skipped: current source has no matching custom fullscreen field.")
        raise SystemExit(0)
    s = s.replace(anchor, fields, 1)

helper = r'''
    private fun hideWebFullscreenHud() {
        webFullscreenHud?.visibility = View.GONE
        webFullscreenHudButtons.forEach { it.clearFocus() }
    }

    private fun showWebFullscreenHud(focusFirst: Boolean = true) {
        val hud = webFullscreenHud ?: return
        hud.visibility = View.VISIBLE
        mainHandler.removeCallbacks(webFullscreenHudHideRunnable)
        mainHandler.postDelayed(webFullscreenHudHideRunnable, 6000L)
        if (focusFirst && webFullscreenHudButtons.isNotEmpty()) {
            webFullscreenHudIndex = webFullscreenHudIndex.coerceIn(0, webFullscreenHudButtons.lastIndex)
            webFullscreenHudButtons[webFullscreenHudIndex].requestFocus()
        }
    }

    private fun moveWebFullscreenHudFocus(delta: Int) {
        if (webFullscreenHudButtons.isEmpty()) return
        webFullscreenHudIndex = (webFullscreenHudIndex + delta).coerceIn(0, webFullscreenHudButtons.lastIndex)
        webFullscreenHudButtons[webFullscreenHudIndex].requestFocus()
        mainHandler.removeCallbacks(webFullscreenHudHideRunnable)
        mainHandler.postDelayed(webFullscreenHudHideRunnable, 6000L)
    }

    private fun runWebFullscreenVideoAction(action: String) {
        val js = when (action) {
            "back" -> "if(document.fullscreenElement){document.exitFullscreen();}else if(window.__exitFsFallback){window.__exitFsFallback();}"
            "play" -> "(function(){var v=document.getElementById('modalVideoPlayer')||document.querySelector('video');if(v){if(v.paused){var p=v.play();if(p&&p.catch)p.catch(function(){});}else{v.pause();}}})()"
            "rewind" -> "(function(){var v=document.getElementById('modalVideoPlayer')||document.querySelector('video');if(v&&isFinite(v.currentTime))v.currentTime=Math.max(0,v.currentTime-15);})()"
            "forward" -> "(function(){var v=document.getElementById('modalVideoPlayer')||document.querySelector('video');if(v&&isFinite(v.currentTime))v.currentTime=Math.min(v.duration||999999,v.currentTime+15);})()"
            else -> return
        }
        webView.evaluateJavascript(js, null)
        if (action != "back") showWebFullscreenHud(false)
    }

    private fun installWebFullscreenHud() {
        webFullscreenHud?.let { webFullscreenContainer.removeView(it) }
        webFullscreenHudButtons.clear()
        val labels = listOf("← 返回", "⏪ 15秒", "▶ / ⏸ 播放", "⏩ 15秒")
        val actions = listOf("back", "rewind", "play", "forward")
        val hud = android.widget.LinearLayout(this).apply {
            orientation = android.widget.LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
            setPadding(14, 10, 14, 10)
            setBackgroundColor(Color.parseColor("#D907090E"))
            visibility = View.GONE
        }
        labels.forEachIndexed { index, label ->
            val button = android.widget.TextView(this).apply {
                text = label
                textSize = 15f
                setTextColor(Color.WHITE)
                setPadding(22, 14, 22, 14)
                setBackgroundColor(Color.parseColor("#2638BDF8"))
                isFocusable = true
                isFocusableInTouchMode = true
                setOnFocusChangeListener { v, focused ->
                    v.setBackgroundColor(if (focused) Color.parseColor("#FF087F9C") else Color.parseColor("#2638BDF8"))
                }
                setOnClickListener { runWebFullscreenVideoAction(actions[index]) }
            }
            val lp = android.widget.LinearLayout.LayoutParams(
                android.widget.LinearLayout.LayoutParams.WRAP_CONTENT,
                android.widget.LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply { setMargins(8, 0, 8, 0) }
            hud.addView(button, lp)
            webFullscreenHudButtons.add(button)
        }
        webFullscreenHud = hud
        webFullscreenContainer.addView(hud, FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT,
            FrameLayout.LayoutParams.WRAP_CONTENT,
            Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL
        ).apply { setMargins(18, 0, 18, 28) })
    }

'''
if "private fun installWebFullscreenHud()" not in s:
    anchor = "    private fun handleRemotePlaybackKey(keyCode: Int): Boolean {\n"
    if anchor not in s:
        print("Web fullscreen DPAD patch skipped: Missing key handler anchor")
        raise SystemExit(0)
    s = s.replace(anchor, helper + anchor, 1)

old = """                    webFullscreenContainer.visibility = View.VISIBLE
                    webFullscreenContainer.bringToFront()
                    webFullscreenContainer.requestFocus()
                    hideSystemUI()"""
new = """                    webFullscreenContainer.visibility = View.VISIBLE
                    webFullscreenContainer.bringToFront()
                    installWebFullscreenHud()
                    webFullscreenContainer.requestFocus()
                    hideSystemUI()"""
if "                    installWebFullscreenHud()\n" not in s:
    if old not in s:
        print("Web fullscreen DPAD patch skipped: Missing custom-view show block")
        raise SystemExit(0)
    s = s.replace(old, new, 1)

old = """                    webFullscreenContainer.visibility = View.GONE
                    webFullscreenContainer.removeAllViews()
                    customWebView = null"""
new = """                    webFullscreenContainer.visibility = View.GONE
                    mainHandler.removeCallbacks(webFullscreenHudHideRunnable)
                    webFullscreenHud = null
                    webFullscreenHudButtons.clear()
                    webFullscreenContainer.removeAllViews()
                    customWebView = null"""
if "webFullscreenHudButtons.clear()" not in s:
    if old not in s:
        print("Web fullscreen DPAD patch skipped: Missing custom-view hide block")
        raise SystemExit(0)
    s = s.replace(old, new, 1)

start_marker = "        // 2) HTML5 WebView Custom Fullscreen Overlay\n"
if start_marker in s:
    start = s.index(start_marker)
    end = s.index("\n        return false\n    }", start)
    block = """        // 2) HTML5 custom fullscreen video uses native focusable remote controls.
        if (::webFullscreenContainer.isInitialized && webFullscreenContainer.visibility == View.VISIBLE) {
            when (keyCode) {
                KeyEvent.KEYCODE_BACK, KeyEvent.KEYCODE_ESCAPE -> {
                    runWebFullscreenVideoAction("back")
                    mainHandler.removeCallbacks(webFullscreenHudHideRunnable)
                    webFullscreenHud = null
                    webFullscreenHudButtons.clear()
                    webFullscreenContainer.visibility = View.GONE
                    webFullscreenContainer.removeAllViews()
                    customWebView = null
                    customViewCallback?.onCustomViewHidden()
                    customViewCallback = null
                    hideSystemUI()
                    webView.requestFocus()
                    return true
                }
                KeyEvent.KEYCODE_MENU, KeyEvent.KEYCODE_DPAD_UP, KeyEvent.KEYCODE_DPAD_DOWN -> {
                    if (webFullscreenHud?.visibility == View.VISIBLE) {
                        hideWebFullscreenHud()
                        webFullscreenContainer.requestFocus()
                    } else {
                        showWebFullscreenHud(true)
                    }
                    return true
                }
                KeyEvent.KEYCODE_DPAD_LEFT -> {
                    if (webFullscreenHud?.visibility == View.VISIBLE) moveWebFullscreenHudFocus(-1)
                    else runWebFullscreenVideoAction("rewind")
                    return true
                }
                KeyEvent.KEYCODE_DPAD_RIGHT -> {
                    if (webFullscreenHud?.visibility == View.VISIBLE) moveWebFullscreenHudFocus(1)
                    else runWebFullscreenVideoAction("forward")
                    return true
                }
                KeyEvent.KEYCODE_DPAD_CENTER, KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER, KeyEvent.KEYCODE_BUTTON_A -> {
                    val focused = currentFocus
                    if (webFullscreenHud?.visibility == View.VISIBLE && focused != null &&
                        webFullscreenHudButtons.any { it === focused }) focused.performClick()
                    else showWebFullscreenHud(true)
                    return true
                }
                KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE -> {
                    runWebFullscreenVideoAction("play")
                    return true
                }
            }
            return true
        }"""
    s = s[:start] + block + s[end:]
elif "HTML5 custom fullscreen video uses native focusable remote controls." not in s:
    print("Web fullscreen DPAD patch skipped: Missing original HTML fullscreen key block")
    raise SystemExit(0)

main.write_text(s, encoding="utf-8")
print("Installed focusable DPAD controls for HTML5 fullscreen playback.")


# Native player HUD buttons are nested inside row/container layouts. The old
# focus routine inspected only direct children, so it often found no button.
# Collect actionable descendants and route all four DPAD directions explicitly.
native_focus_helpers = r'''
    private fun collectNativeHudButtons(parent: View, out: MutableList<View>) {
        if (parent.visibility != View.VISIBLE || parent.alpha <= 0.01f) return
        if (parent.isClickable && parent.isFocusable && parent !== nativePlayerContainer && parent !== playerView) {
            out.add(parent)
        }
        if (parent is android.view.ViewGroup) {
            for (i in 0 until parent.childCount) collectNativeHudButtons(parent.getChildAt(i), out)
        }
    }

    private fun nativeHudButtons(): List<View> {
        val found = mutableListOf<View>()
        if (::episodeStripHud.isInitialized && episodeStripHud.visibility == View.VISIBLE) {
            collectNativeHudButtons(episodeStripHud, found)
        }
        if (::bottomHud.isInitialized && bottomHud.visibility == View.VISIBLE) {
            collectNativeHudButtons(bottomHud, found)
        }
        if (::topHud.isInitialized && topHud.visibility == View.VISIBLE) {
            collectNativeHudButtons(topHud, found)
        }
        return found.distinct()
    }

    private fun moveNativeHudFocus(direction: Int): Boolean {
        val buttons = nativeHudButtons()
        if (buttons.isEmpty()) return false
        buttons.forEach { it.isFocusable = true; it.isFocusableInTouchMode = true }
        val current = currentFocus?.takeIf { candidate -> buttons.any { it === candidate } }
        if (current == null) {
            val first = buttons.minWithOrNull(compareBy<View>({ v ->
                val p = IntArray(2); v.getLocationOnScreen(p); p[1]
            }, { v ->
                val p = IntArray(2); v.getLocationOnScreen(p); p[0]
            })) ?: buttons.first()
            return first.requestFocus()
        }
        val currentRect = android.graphics.Rect()
        current.getGlobalVisibleRect(currentRect)
        val cx = currentRect.centerX()
        val cy = currentRect.centerY()
        val candidates = buttons.filter { it !== current }.mapNotNull { view ->
            val rect = android.graphics.Rect()
            if (!view.getGlobalVisibleRect(rect)) return@mapNotNull null
            val dx = rect.centerX() - cx
            val dy = rect.centerY() - cy
            val primary = when (direction) {
                View.FOCUS_LEFT -> -dx
                View.FOCUS_RIGHT -> dx
                View.FOCUS_UP -> -dy
                else -> dy
            }
            if (primary <= 0) null else {
                val cross = if (direction == View.FOCUS_LEFT || direction == View.FOCUS_RIGHT) kotlin.math.abs(dy) else kotlin.math.abs(dx)
                Triple(view, primary, cross)
            }
        }
        val next = candidates.minWithOrNull(compareBy<Triple<View, Int, Int>>({ it.second + it.third * 2 }, { it.third }))?.first
            ?: buttons[(buttons.indexOf(current) + 1) % buttons.size]
        return next.requestFocus()
    }
'''
if "private fun moveNativeHudFocus(direction: Int): Boolean" not in s:
    anchor = "    private fun focusFirstPlayerHudControl() {\n"
    if anchor not in s:
        print("Web fullscreen DPAD patch skipped: Missing native HUD focus anchor")
        raise SystemExit(0)
    s = s.replace(anchor, native_focus_helpers + "\n" + anchor, 1)

focus_start = s.find("    private fun focusFirstPlayerHudControl() {")
focus_end = s.find("\n    private fun showPlayerHudTemporarily", focus_start if focus_start >= 0 else 0)
if focus_start < 0 or focus_end < 0:
    print("Web fullscreen DPAD patch skipped: current source has no compatible native HUD focus/hide helper pair.")
    raise SystemExit(0)
focus_replacement = r'''    private fun focusFirstPlayerHudControl() {
        hudTvFocusActive = true
        mainHandler.removeCallbacks(hideHudRunnable)
        mainHandler.postDelayed(hideHudRunnable, 5000L)
        val buttons = nativeHudButtons()
        buttons.forEach { it.isFocusable = true; it.isFocusableInTouchMode = true }
        val preferred = nextEpBtn?.takeIf { it in buttons }
        val target = preferred ?: buttons.firstOrNull()
        target?.requestFocus()
    }
'''
s = s[:focus_start] + focus_replacement + s[focus_end:]

s = s.replace('''                    val focused = currentFocus
                    val next = focused?.focusSearch(View.FOCUS_UP)
                    if (next != null && next !== nativePlayerContainer && next !== playerView) {
                        next.requestFocus()
                    } else {
                        focusFirstPlayerHudControl()
                    }
                    return true''', '''                    if (!moveNativeHudFocus(View.FOCUS_UP)) focusFirstPlayerHudControl()
                    return true''', 1)
s = s.replace('''                    val focused = currentFocus
                    val next = focused?.focusSearch(View.FOCUS_DOWN)
                    if (next != null && next !== nativePlayerContainer && next !== playerView) {
                        next.requestFocus()
                    } else {
                        hidePlayerHudImmediately()
                    }
                    return true''', '''                    if (!moveNativeHudFocus(View.FOCUS_DOWN)) focusFirstPlayerHudControl()
                    return true''', 1)
s = s.replace('''                        val focused = currentFocus
                        val next = focused?.focusSearch(View.FOCUS_LEFT)
                        if (next != null && next !== nativePlayerContainer && next !== playerView) {
                            next.requestFocus()
                            return true
                        }''', '''                        if (moveNativeHudFocus(View.FOCUS_LEFT)) return true''', 1)
s = s.replace('''                        val focused = currentFocus
                        val next = focused?.focusSearch(View.FOCUS_RIGHT)
                        if (next != null && next !== nativePlayerContainer && next !== playerView) {
                            next.requestFocus()
                            return true
                        }''', '''                        if (moveNativeHudFocus(View.FOCUS_RIGHT)) return true''', 1)
if "moveNativeHudFocus(View.FOCUS_UP)" not in s or "moveNativeHudFocus(View.FOCUS_RIGHT)" not in s:
    print("Web fullscreen DPAD patch skipped: Failed to install explicit native HUD DPAD routing")
    raise SystemExit(0)
main.write_text(s, encoding="utf-8")
print("Installed recursive native HUD focus and explicit DPAD routing.")


# Make HTML5 fullscreen selection visibly explicit; do not depend on Android
# focus rendering, which can be suppressed by Chromium's custom video view.
web_show_old = """        if (focusFirst && webFullscreenHudButtons.isNotEmpty()) {
            webFullscreenHudIndex = webFullscreenHudIndex.coerceIn(0, webFullscreenHudButtons.lastIndex)
            webFullscreenHudButtons[webFullscreenHudIndex].requestFocus()
        }"""
web_show_new = """        if (focusFirst && webFullscreenHudButtons.isNotEmpty()) {
            webFullscreenHudIndex = webFullscreenHudIndex.coerceIn(0, webFullscreenHudButtons.lastIndex)
            webFullscreenHudButtons.forEachIndexed { index, button ->
                button.setBackgroundColor(if (index == webFullscreenHudIndex) Color.parseColor("#FF00A8CC") else Color.parseColor("#2638BDF8"))
            }
            webFullscreenHudButtons[webFullscreenHudIndex].requestFocus()
        }"""
if web_show_old in s:
    s = s.replace(web_show_old, web_show_new, 1)
elif web_show_new not in s:
    print("Web fullscreen DPAD patch skipped: Missing Web fullscreen show-focus block")
    raise SystemExit(0)

web_move_old = """        webFullscreenHudButtons[webFullscreenHudIndex].requestFocus()
        mainHandler.removeCallbacks(webFullscreenHudHideRunnable)"""
web_move_new = """        webFullscreenHudButtons.forEachIndexed { index, button ->
            button.setBackgroundColor(if (index == webFullscreenHudIndex) Color.parseColor("#FF00A8CC") else Color.parseColor("#2638BDF8"))
        }
        webFullscreenHudButtons[webFullscreenHudIndex].requestFocus()
        mainHandler.removeCallbacks(webFullscreenHudHideRunnable)"""
if web_move_old in s:
    s = s.replace(web_move_old, web_move_new, 1)
elif web_move_new not in s:
    print("Web fullscreen DPAD patch skipped: Missing Web fullscreen move-focus block")
    raise SystemExit(0)

web_key_old = """                KeyEvent.KEYCODE_MENU, KeyEvent.KEYCODE_DPAD_UP, KeyEvent.KEYCODE_DPAD_DOWN -> {
                    if (webFullscreenHud?.visibility == View.VISIBLE) {
                        hideWebFullscreenHud()
                        webFullscreenContainer.requestFocus()
                    } else {
                        showWebFullscreenHud(true)
                    }
                    return true
                }"""
web_key_new = """                KeyEvent.KEYCODE_MENU -> {
                    if (webFullscreenHud?.visibility == View.VISIBLE) hideWebFullscreenHud()
                    else showWebFullscreenHud(true)
                    return true
                }
                KeyEvent.KEYCODE_DPAD_UP -> {
                    if (webFullscreenHud?.visibility == View.VISIBLE) moveWebFullscreenHudFocus(-1)
                    else showWebFullscreenHud(true)
                    return true
                }
                KeyEvent.KEYCODE_DPAD_DOWN -> {
                    if (webFullscreenHud?.visibility == View.VISIBLE) moveWebFullscreenHudFocus(1)
                    else showWebFullscreenHud(true)
                    return true
                }"""
if web_key_old in s:
    s = s.replace(web_key_old, web_key_new, 1)
elif web_key_new not in s:
    print("Web fullscreen DPAD patch skipped: Missing Web fullscreen DPAD key block")
    raise SystemExit(0)

web_enter_old = """                    val focused = currentFocus
                    if (webFullscreenHud?.visibility == View.VISIBLE && focused != null &&
                        webFullscreenHudButtons.any { it === focused }) focused.performClick()
                    else showWebFullscreenHud(true)"""
web_enter_new = """                    if (webFullscreenHud?.visibility == View.VISIBLE && webFullscreenHudButtons.isNotEmpty()) {
                        webFullscreenHudButtons[webFullscreenHudIndex.coerceIn(0, webFullscreenHudButtons.lastIndex)].performClick()
                    } else showWebFullscreenHud(true)"""
if web_enter_old in s:
    s = s.replace(web_enter_old, web_enter_new, 1)
elif web_enter_new not in s:
    print("Web fullscreen DPAD patch skipped: Missing Web fullscreen OK handler")
    raise SystemExit(0)

main.write_text(s, encoding="utf-8")
print("Installed explicit visible selection and UP/DOWN/LEFT/RIGHT navigation for Web fullscreen controls.")
