import os
from pathlib import Path

root = Path(os.environ["PROJECT_ROOT"])
main = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
s = main.read_text(encoding="utf-8")

# The native player container stays visible behind HTML5 custom fullscreen.
# Do not let its earlier key handler consume the remote's DPAD events.
handler_start = s.index("    private fun handleRemotePlaybackKey(keyCode: Int): Boolean {")
handler_end = s.index("\\n    override fun dispatchKeyEvent", handler_start)
handler = s[handler_start:handler_end]
native_guard = """        if (::nativePlayerContainer.isInitialized && nativePlayerContainer.visibility == View.VISIBLE) {"""
native_guard_fixed = """        if (::nativePlayerContainer.isInitialized && nativePlayerContainer.visibility == View.VISIBLE && customWebView == null) {"""
if native_guard in handler:
    handler = handler.replace(native_guard, native_guard_fixed, 1)
elif native_guard_fixed not in handler:
    raise SystemExit("Missing native player key-handler guard")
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
    if anchor not in s: raise SystemExit("Missing custom fullscreen field anchor")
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
    if anchor not in s: raise SystemExit("Missing key handler anchor")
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
    if old not in s: raise SystemExit("Missing custom-view show block")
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
    if old not in s: raise SystemExit("Missing custom-view hide block")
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
    raise SystemExit("Missing original HTML fullscreen key block")

main.write_text(s, encoding="utf-8")
print("Installed focusable DPAD controls for HTML5 fullscreen playback.")
