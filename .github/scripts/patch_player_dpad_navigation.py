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
p.write_text(s,encoding="utf-8")
print("Explicit four-way player focus routing installed")
