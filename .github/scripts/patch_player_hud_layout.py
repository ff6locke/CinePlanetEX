import os
from pathlib import Path

root = Path(os.environ.get("GRADLE_DIR") or os.environ["PROJECT_ROOT"])
main = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
s = main.read_text(encoding="utf-8")

def replace_once(old, new, label):
    global s
    if old not in s:
        raise SystemExit(f"Could not locate {label}")
    s = s.replace(old, new, 1)

# Add a dedicated lower settings row, separate from playback/episode controls.
replace_once(
    "    private lateinit var bottomHud: LinearLayout\n",
    "    private lateinit var bottomHud: LinearLayout\n    private lateinit var settingsHud: LinearLayout\n",
    "HUD field declarations"
)

# Remove the full-screen HUD button.
start = s.find('        val fullscreenBtn = TextView(this).apply {')
if start < 0:
    raise SystemExit("Could not locate fullscreen HUD button")
end = s.find('        topHud.addView(fullscreenBtn)\n', start)
if end < 0:
    raise SystemExit("Could not locate fullscreen HUD button attachment")
s = s[:start] + s[end + len('        topHud.addView(fullscreenBtn)\n'):]

# Remove Quark original-quality toggle from the player HUD (playback preference remains elsewhere).
start = s.find('        val nativeQuarkTierBtn = TextView(this).apply {')
if start < 0:
    raise SystemExit("Could not locate Quark original-quality HUD control")
end = s.find('        val nativeVideoBtn = TextView(this).apply {', start)
if end < 0:
    raise SystemExit("Could not locate video quality control after Quark HUD control")
s = s[:start] + s[end:]

# Keep only Back + title/status in the top HUD. The four requested settings go to the lower row.
old = '''        topHud.addView(nativeAudioBtn)
        topHud.addView(View(this), LinearLayout.LayoutParams(10, 1))
        topHud.addView(nativeVideoBtn)
        topHud.addView(View(this), LinearLayout.LayoutParams(10, 1))
        topHud.addView(nativeSubBtn)
        topHud.addView(View(this), LinearLayout.LayoutParams(10, 1))
        topHud.addView(nativeSpeedBtn)
        topHud.addView(View(this), LinearLayout.LayoutParams(10, 1))
        topHud.addView(nativeAspectBtn)
'''
new = '''        settingsHud = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL or Gravity.END
            setBackgroundColor(Color.parseColor("#D907090E"))
            setPadding(24, 8, 24, 10)
            visibility = View.GONE
        }
        settingsHud.addView(nativeAudioBtn)
        settingsHud.addView(View(this), LinearLayout.LayoutParams(10, 1))
        settingsHud.addView(nativeVideoBtn)
        settingsHud.addView(View(this), LinearLayout.LayoutParams(10, 1))
        settingsHud.addView(nativeSubBtn)
        settingsHud.addView(View(this), LinearLayout.LayoutParams(10, 1))
        settingsHud.addView(nativeAspectBtn)
'''
replace_once(old, new, "moving audio/video/subtitle/aspect controls into lower settings row")

# Remove speed button from the top HUD. Keep its backing value for existing playback-speed state code,
# but it is no longer attached to any visible HUD.
replace_once('''        topHud.addView(topLeftSpeedText)
''', '''        topHud.addView(topLeftSpeedText)
''', "top HUD speed indicator")
# Remove old speed/aspect/Quark entries from focus styling and add the lower-row settings.
replace_once('''        listOf<View>(
            closeBtn, nativeSpeedBtn, nativeAspectBtn, nativeQuarkTierBtn,
            prevEpBtn, nativePlayPauseBtn, nextEpBtn, epListToggleBtn, sourceSwitchBtn,
''', '''        listOf<View>(
            closeBtn, nativeAudioBtn, nativeVideoBtn, nativeSubBtn, nativeAspectBtn,
            prevEpBtn, nativePlayPauseBtn, nextEpBtn, epListToggleBtn, sourceSwitchBtn,
''', "HUD focus styling list")

# Remove speed and Quark buttons from top-HUD additions (speed button is intentionally hidden).
if 'topHud.addView(nativeSpeedBtn)' in s:
    s = s.replace('        topHud.addView(nativeSpeedBtn)\n', '', 1)
if 'nativeQuarkTierBtn' in s:
    raise SystemExit("Quark HUD control reference remains after removal")

# Add the settings row at the very bottom, below the playback/episode control row.
replace_once('''        bottomWrapper.addView(episodeScroll)
        bottomWrapper.addView(bottomHud)
''', '''        bottomWrapper.addView(episodeScroll)
        bottomWrapper.addView(bottomHud)
        bottomWrapper.addView(settingsHud)
''', "bottom HUD wrapper insertion")

# Include lower-row controls in directional DPAD focus navigation.
replace_once('''        if (::bottomHud.isInitialized && bottomHud.visibility == View.VISIBLE) {
            collectNativeHudButtons(bottomHud, found)
        }
''', '''        if (::bottomHud.isInitialized && bottomHud.visibility == View.VISIBLE) {
            collectNativeHudButtons(bottomHud, found)
        }
        if (::settingsHud.isInitialized && settingsHud.visibility == View.VISIBLE) {
            collectNativeHudButtons(settingsHud, found)
        }
''', "native HUD focus collection")

# Keep the lower row in sync with show/hide and mini-player states.
replace_once('''            topHud.visibility = View.GONE
            bottomHud.visibility = View.GONE
            episodeStripHud.visibility = View.GONE
''', '''            topHud.visibility = View.GONE
            bottomHud.visibility = View.GONE
            if (::settingsHud.isInitialized) settingsHud.visibility = View.GONE
            episodeStripHud.visibility = View.GONE
''', "auto-hide HUD runnable")
replace_once('''            topHud.visibility = View.GONE
            bottomHud.visibility = View.GONE
            if (::episodeStripHud.isInitialized) episodeStripHud.visibility = View.GONE
''', '''            topHud.visibility = View.GONE
            bottomHud.visibility = View.GONE
            if (::settingsHud.isInitialized) settingsHud.visibility = View.GONE
            if (::episodeStripHud.isInitialized) episodeStripHud.visibility = View.GONE
''', "mini-player HUD hiding")
replace_once('''        topHud.visibility = View.VISIBLE
        bottomHud.visibility = View.VISIBLE
''', '''        topHud.visibility = View.VISIBLE
        bottomHud.visibility = View.VISIBLE
        if (::settingsHud.isInitialized) settingsHud.visibility = View.VISIBLE
''', "showing lower settings HUD")
replace_once('''        if (::bottomHud.isInitialized) bottomHud.visibility = View.GONE
        if (::episodeStripHud.isInitialized) episodeStripHud.visibility = View.GONE
''', '''        if (::bottomHud.isInitialized) bottomHud.visibility = View.GONE
        if (::settingsHud.isInitialized) settingsHud.visibility = View.GONE
        if (::episodeStripHud.isInitialized) episodeStripHud.visibility = View.GONE
''', "immediate HUD hide")

main.write_text(s, encoding="utf-8")
print("Moved Audio, Video Quality, Subtitle and Aspect controls to a separate bottom HUD row; removed Quark, Speed and Fullscreen HUD buttons.")
