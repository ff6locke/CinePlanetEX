import os
from pathlib import Path
root=Path(os.environ.get("GRADLE_DIR") or os.environ["PROJECT_ROOT"])
p=root/"app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
s=p.read_text(encoding="utf-8")
a=s.find("    private fun navigatePlayerHudFocus(keyCode: Int): Boolean {")
if a < 0:
    a=s.find("    private fun showPlayerHudTemporarily(")
    if a < 0: raise SystemExit("Could not locate player HUD insertion point")
    b=a
else:
    b=s.find("\n    private fun showPlayerHudTemporarily(",a)
    if b < 0: raise SystemExit("Could not locate end of existing D-pad helper")
new=r'''    private fun playerHudFocusableTargets(): List<View> {
        val result = mutableListOf<View>()
        fun visit(v: View) {
            if (v.visibility != View.VISIBLE || !v.isShown || !v.isEnabled) return
            if (v is ViewGroup) {
                for (i in 0 until v.childCount) visit(v.getChildAt(i))
            } else if (v.isFocusable || v is android.widget.SeekBar) {
                v.isFocusable = true
                v.isFocusableInTouchMode = true
                result.add(v)
            }
        }
        if (::episodeStripHud.isInitialized && episodeStripHud.visibility == View.VISIBLE) visit(episodeStripHud)
        if (::bottomHud.isInitialized && bottomHud.visibility == View.VISIBLE) visit(bottomHud)
        if (::topHud.isInitialized && topHud.visibility == View.VISIBLE) visit(topHud)
        return result.distinct()
    }

    private fun requestPlayerHudFocus(v: View?): Boolean {
        if (v == null || !v.isShown || !v.isEnabled) return false
        v.isFocusable = true
        v.isFocusableInTouchMode = true
        return runCatching { v.requestFocus() }.getOrDefault(false) ||
            runCatching { v.requestFocusFromTouch() }.getOrDefault(false)
    }

    private fun navigatePlayerHudFocus(keyCode: Int): Boolean {
        if (!::topHud.isInitialized) return true
        if (topHud.visibility != View.VISIBLE) {
            showPlayerHudTemporarily(5000L, showEpisodes = false)
            focusFirstPlayerHudControl()
            return true
        }
        val controls = playerHudFocusableTargets()
        if (controls.isEmpty()) return true
        hudTvFocusActive = true
        mainHandler.removeCallbacks(hideHudRunnable)
        mainHandler.postDelayed(hideHudRunnable, 5000L)
        val focused = currentFocus?.takeIf { f -> controls.any { it === f } }
        if (focused == null) {
            val first = nextEpBtn?.takeIf { n -> controls.any { it === n } } ?: controls.first()
            requestPlayerHudFocus(first)
            return true
        }
        val direction = when (keyCode) {
            KeyEvent.KEYCODE_DPAD_LEFT -> View.FOCUS_LEFT
            KeyEvent.KEYCODE_DPAD_RIGHT -> View.FOCUS_RIGHT
            KeyEvent.KEYCODE_DPAD_UP -> View.FOCUS_UP
            else -> View.FOCUS_DOWN
        }
        val from = android.graphics.Rect()
        if (!focused.getGlobalVisibleRect(from)) {
            requestPlayerHudFocus(controls.first())
            return true
        }
        val fx=from.centerX()
        val fy=from.centerY()
        val choices=controls.mapNotNull { candidate ->
            if (candidate === focused) return@mapNotNull null
            val r=android.graphics.Rect()
            if (!candidate.getGlobalVisibleRect(r)) return@mapNotNull null
            val dx=r.centerX()-fx
            val dy=r.centerY()-fy
            val primary=when(direction) {
                View.FOCUS_LEFT -> -dx
                View.FOCUS_RIGHT -> dx
                View.FOCUS_UP -> -dy
                else -> dy
            }
            if (primary<=0) return@mapNotNull null
            val secondary=if(direction==View.FOCUS_LEFT || direction==View.FOCUS_RIGHT) kotlin.math.abs(dy) else kotlin.math.abs(dx)
            Triple(candidate,primary,secondary)
        }
        val next=choices.minWithOrNull(compareBy<Triple<View,Int,Int>> { it.second*4+it.third })?.first
        if(next!=null) requestPlayerHudFocus(next) else {
            val wrap=controls.minByOrNull { candidate ->
                val r=android.graphics.Rect()
                candidate.getGlobalVisibleRect(r)
                when(direction) {
                    View.FOCUS_LEFT -> -r.centerX()
                    View.FOCUS_RIGHT -> r.centerX()
                    View.FOCUS_UP -> -r.centerY()
                    else -> r.centerY()
                }
            }
            requestPlayerHudFocus(wrap)
        }
        return true
    }
'''
s=s[:a]+new+s[b:]
old='''        val nextBtn = nextEpBtn
        if (nextBtn != null && nextBtn.isFocusable && nextBtn.visibility == View.VISIBLE && nextBtn.isShown) {
            nextBtn.requestFocus()
            return
        }'''
new2='''        val nextBtn = nextEpBtn
        if (nextBtn != null && nextBtn.visibility == View.VISIBLE && nextBtn.isShown &&
            requestPlayerHudFocus(nextBtn)) return'''
if old in s: s=s.replace(old,new2,1)
oldh='''    private val hideHudRunnable = Runnable {
        if (miniPreviewActive) return@Runnable
        if (::nativePlayerContainer.isInitialized && nativePlayerContainer.visibility == View.VISIBLE) {'''
newh='''    private val hideHudRunnable = Runnable {
        if (miniPreviewActive) return@Runnable
        hudTvFocusActive = false
        if (::nativePlayerContainer.isInitialized && nativePlayerContainer.visibility == View.VISIBLE) {'''
if oldh in s: s=s.replace(oldh,newh,1)

# Route visible-HUD directional input into the explicit geometric focus navigator.
route_anchor = '''            val hudVisible = ::topHud.isInitialized && topHud.visibility == View.VISIBLE
            when (keyCode) {'''
route_replacement = '''            val hudVisible = ::topHud.isInitialized && topHud.visibility == View.VISIBLE
            if (hudVisible && (keyCode == KeyEvent.KEYCODE_DPAD_LEFT ||
                keyCode == KeyEvent.KEYCODE_DPAD_RIGHT || keyCode == KeyEvent.KEYCODE_DPAD_UP ||
                keyCode == KeyEvent.KEYCODE_DPAD_DOWN)) {
                return navigatePlayerHudFocus(keyCode)
            }
            when (keyCode) {'''
if route_anchor not in s:
    if route_replacement not in s:
        raise SystemExit("Could not locate native player key-routing insertion point")
else:
    s=s.replace(route_anchor,route_replacement,1)
# Include custom clickable TextViews and buttons, not only views already marked focusable.
s=s.replace('''            } else if (v.isFocusable || v is android.widget.SeekBar) {
                v.isFocusable = true
                v.isFocusableInTouchMode = true
                result.add(v)
            }''','''            } else if (v.isFocusable || v.isClickable || v is android.widget.SeekBar) {
                v.isFocusable = true
                v.isFocusableInTouchMode = true
                v.setOnFocusChangeListener { view, focused ->
                    view.scaleX = if (focused) 1.06f else 1.0f
                    view.scaleY = if (focused) 1.06f else 1.0f
                    view.elevation = if (focused) 12f else 0f
                    view.isSelected = focused
                }
                result.add(v)
            }''',1)

# Start focus from a real visible child, including nested HUD rows.
fa=s.find('    private fun focusFirstPlayerHudControl() {')
fb=s.find('    private fun playerHudFocusableTargets()',fa)
if fa < 0 or fb < 0: raise SystemExit("Could not locate first-focus helper")
focus_method='''    private fun focusFirstPlayerHudControl() {
        hudTvFocusActive = true
        mainHandler.removeCallbacks(hideHudRunnable)
        mainHandler.postDelayed(hideHudRunnable, 5000L)
        val targets = playerHudFocusableTargets()
        val preferred = nextEpBtn?.takeIf { n -> targets.any { it === n } }
        requestPlayerHudFocus(preferred ?: targets.firstOrNull())
    }

'''
s=s[:fa]+focus_method+s[fb:]

# Only let the episode-grid handler consume directions when an episode chip owns focus.
episode_gate='''            ::episodeStripHud.isInitialized && episodeStripHud.visibility == View.VISIBLE &&
            (code == KeyEvent.KEYCODE_DPAD_LEFT'''
episode_fixed='''            ::episodeStripHud.isInitialized && episodeStripHud.visibility == View.VISIBLE &&
            episodeChipViews.any { it === currentFocus || it.hasFocus() } &&
            (code == KeyEvent.KEYCODE_DPAD_LEFT'''
s=s.replace(episode_gate,episode_fixed,1)

# In mini-preview, keep directional keys in the WebView DOM so the VOD detail page's
# spatial-navigation handler can move between its actual page controls. Never bounce
# focus between the native mini-player and WebView on each UP/DOWN press.
dispatch_start=s.find('    override fun dispatchKeyEvent(event: KeyEvent): Boolean {')
mini_start=s.find('        if (miniPreviewActive) {',dispatch_start)
mini_end=s.find('        if (liveFsActive',mini_start)
if dispatch_start < 0 or mini_start < 0 or mini_end < 0: raise SystemExit("Could not locate mini-preview D-pad dispatch block")
mini_method='''        if (miniPreviewActive) {
            if (event.action == KeyEvent.ACTION_DOWN &&
                (code == KeyEvent.KEYCODE_DPAD_CENTER || code == KeyEvent.KEYCODE_ENTER ||
                 code == KeyEvent.KEYCODE_BUTTON_A || code == KeyEvent.KEYCODE_BUTTON_SELECT) &&
                nativePlayerContainer.hasFocus()) {
                restoreFullscreenFromMini()
                return true
            }
            if (code == KeyEvent.KEYCODE_DPAD_LEFT || code == KeyEvent.KEYCODE_DPAD_RIGHT ||
                code == KeyEvent.KEYCODE_DPAD_UP || code == KeyEvent.KEYCODE_DPAD_DOWN) {
                nativePlayerContainer.clearFocus()
                nativePlayerContainer.isFocusable = false
                nativePlayerContainer.isFocusableInTouchMode = false
                webView.isFocusable = true
                webView.isFocusableInTouchMode = true
                webView.requestFocus()
                return webView.dispatchKeyEvent(event)
            }
            return super.dispatchKeyEvent(event)
        }
'''
s=s[:mini_start]+mini_method+s[mini_end:]

# Deliver held/repeated directional keys too; otherwise the first key only reveals HUD
# and repeats never reach the focus navigator.
old_full='''        if (isFullscreenActive) {
            if (event.action == KeyEvent.ACTION_DOWN && event.repeatCount == 0) {
                handleRemotePlaybackKey(code)
            } else if (event.action == KeyEvent.ACTION_DOWN && (!hudTvFocusActive || topHud.visibility != View.VISIBLE) && (code == KeyEvent.KEYCODE_DPAD_LEFT || code == KeyEvent.KEYCODE_DPAD_RIGHT || code == KeyEvent.KEYCODE_MEDIA_REWIND || code == KeyEvent.KEYCODE_MEDIA_FAST_FORWARD)) {
                handleRemotePlaybackKey(code)
            }
            return true
        }'''
new_full='''        if (isFullscreenActive) {
            val directionalKey = code == KeyEvent.KEYCODE_DPAD_LEFT || code == KeyEvent.KEYCODE_DPAD_RIGHT ||
                code == KeyEvent.KEYCODE_DPAD_UP || code == KeyEvent.KEYCODE_DPAD_DOWN ||
                code == KeyEvent.KEYCODE_MEDIA_REWIND || code == KeyEvent.KEYCODE_MEDIA_FAST_FORWARD
            if (event.action == KeyEvent.ACTION_DOWN && (event.repeatCount == 0 || directionalKey)) {
                handleRemotePlaybackKey(code)
            }
            return true
        }'''
if old_full not in s:
    if new_full not in s: raise SystemExit("Could not locate fullscreen repeat-key dispatch block")
else:
    s=s.replace(old_full,new_full,1)

p.write_text(s,encoding="utf-8")
print("Fixed mini-preview WebView routing, nested player focus, and D-pad repeat dispatch")
