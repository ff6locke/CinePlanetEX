import os
from pathlib import Path

root = Path(os.environ.get("GRADLE_DIR") or os.environ["PROJECT_ROOT"])
main = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
s = main.read_text(encoding="utf-8")

# This legacy HUD rewrite only applies to the older native bottomHud layout.
# Newer source revisions use a different player HUD; leave them untouched.
if "    private lateinit var bottomHud: LinearLayout\n" not in s:
    print("Player HUD layout patch skipped: current source uses a different HUD structure.")
    raise SystemExit(0)

def once(old, new, label):
    global s
    if old not in s:
        raise SystemExit(f"Could not locate {label}")
    s = s.replace(old, new, 1)

# The script runs after patch_player_menu_polish.py; make the operation explicit and fail-safe.
once("    private lateinit var bottomHud: LinearLayout\n",
     "    private lateinit var bottomHud: LinearLayout\n    private lateinit var settingsHud: LinearLayout\n",
     "bottom HUD field")

# Remove the full-screen button block.
a = s.find('        val fullscreenBtn = TextView(this).apply {')
b = s.find('        topHud.addView(fullscreenBtn)\n', a)
if a < 0 or b < 0:
    raise SystemExit("Could not locate fullscreen HUD control block")
s = s[:a] + s[b + len('        topHud.addView(fullscreenBtn)\n'):]

# Remove the Quark original-quality toggle block.
a = s.find('        val nativeQuarkTierBtn = TextView(this).apply {')
b = s.find('        val nativeVideoBtn = TextView(this).apply {', a)
if a < 0 or b < 0:
    raise SystemExit("Could not locate Quark HUD control block")
s = s[:a] + s[b:]

# Remove the speed HUD button and speed readout from the visible HUD.
s = s.replace('        topHud.addView(topLeftSpeedText)\n', '', 1)
s = s.replace('        topHud.addView(nativeSpeedBtn)\n', '', 1)

# Replace the complete settings-control attachment block by stable boundaries.
a = s.find('        topHud.addView(nativeAudioBtn)')
b = s.find('        topHud.addView(nativeAspectBtn)\n', a)
if a < 0 or b < 0:
    raise SystemExit("Could not locate settings-control attachment boundaries")
b += len('        topHud.addView(nativeAspectBtn)\n')
for required in ("nativeAudioBtn", "nativeVideoBtn", "nativeSubBtn", "nativeAspectBtn"):
    if required not in s[a:b]:
        raise SystemExit(f"Missing {required} in settings-control block")
s = s[:a] + '''        settingsHud = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setBackgroundColor(Color.TRANSPARENT)
            setPadding(0, 0, 0, 0)
            visibility = View.GONE
        }
        settingsHud.addView(nativeAudioBtn)
        settingsHud.addView(View(this), LinearLayout.LayoutParams(10, 1))
        settingsHud.addView(nativeVideoBtn)
        settingsHud.addView(View(this), LinearLayout.LayoutParams(10, 1))
        settingsHud.addView(nativeSubBtn)
        settingsHud.addView(View(this), LinearLayout.LayoutParams(10, 1))
        settingsHud.addView(nativeAspectBtn)
''' + s[b:]

# Include the lower settings row in DPAD focus traversal.
for control in ("nativeAudioBtn", "nativeVideoBtn", "nativeSubBtn", "nativeAspectBtn"):
    marker = f"        settingsHud.addView({control})"
    if marker not in s:
        raise SystemExit(f"Missing {control} in lower HUD row")
    s = s.replace(marker, f"        {control}.isFocusable = true\n        {control}.isFocusableInTouchMode = true\n" + marker, 1)

# Attach the settings row at the bottom, below the main playback row.
once('''        bottomWrapper.addView(episodeScroll)
        bottomWrapper.addView(bottomHud)
''',
'''        bottomWrapper.addView(episodeScroll)
        bottomWrapper.addView(bottomHud)
''', "bottom wrapper")

# Remove references to the deleted Quark and speed HUD buttons from focus styling.
once('''        listOf<View>(
            closeBtn, nativeSpeedBtn, nativeAspectBtn, nativeQuarkTierBtn,
''',
'''        listOf<View>(
            closeBtn, nativeAudioBtn, nativeVideoBtn, nativeSubBtn, nativeAspectBtn,
''', "TV focus style list")

# Keep settings row visibility aligned with the HUD lifecycle.
once('''            topHud.visibility = View.GONE
            bottomHud.visibility = View.GONE
            episodeStripHud.visibility = View.GONE
''',
'''            topHud.visibility = View.GONE
            bottomHud.visibility = View.GONE
            if (::settingsHud.isInitialized) settingsHud.visibility = View.GONE
            episodeStripHud.visibility = View.GONE
''', "HUD auto-hide")

once('''            topHud.visibility = View.GONE
            bottomHud.visibility = View.GONE
            if (::episodeStripHud.isInitialized) episodeStripHud.visibility = View.GONE
''',
'''            topHud.visibility = View.GONE
            bottomHud.visibility = View.GONE
            if (::settingsHud.isInitialized) settingsHud.visibility = View.GONE
            if (::episodeStripHud.isInitialized) episodeStripHud.visibility = View.GONE
''', "mini-player HUD hide")

once('''        topHud.visibility = View.VISIBLE
        bottomHud.visibility = View.VISIBLE
''',
'''        topHud.visibility = View.VISIBLE
        bottomHud.visibility = View.VISIBLE
        if (::settingsHud.isInitialized) settingsHud.visibility = View.VISIBLE
''', "HUD show")

once('''        if (::bottomHud.isInitialized) bottomHud.visibility = View.GONE
        if (::episodeStripHud.isInitialized) episodeStripHud.visibility = View.GONE
''',
'''        if (::bottomHud.isInitialized) bottomHud.visibility = View.GONE
        if (::settingsHud.isInitialized) settingsHud.visibility = View.GONE
        if (::episodeStripHud.isInitialized) episodeStripHud.visibility = View.GONE
''', "immediate HUD hide")

once("""        bottomHud.addView(nativeSeekBar, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))""",
     """        bottomHud.addView(nativeSeekBar, LinearLayout.LayoutParams((110 * resources.displayMetrics.density).toInt(), LinearLayout.LayoutParams.WRAP_CONTENT))""",
     "shorter seek bar")

once("""        bottomHud.addView(engineSwitchBtn)
        bottomHud.addView(View(this), LinearLayout.LayoutParams(8, 1))
        bottomHud.addView(tunnelBtn)
""",
     """        bottomHud.addView(engineSwitchBtn)
        bottomHud.addView(View(this), LinearLayout.LayoutParams(6, 1))
        bottomHud.addView(settingsHud)
        bottomHud.addView(View(this), LinearLayout.LayoutParams(6, 1))
        bottomHud.addView(tunnelBtn)
""", "settings buttons between engine and tunnel")

if "nativeQuarkTierBtn" in s:
    raise SystemExit("Deleted Quark control still referenced")
main.write_text(s, encoding="utf-8")
print("Moved Audio, Video Quality, Subtitle and Aspect Ratio to the lower HUD row; removed Quark, Speed and Fullscreen HUD controls.")
