import os
import re
from pathlib import Path

root = Path(os.environ["GRADLE_DIR"])
main = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
s = main.read_text(encoding="utf-8")

engine_field = "    private var vlcEngine: com.cineplanetex.oktv.playback.CinePlanetLibVlcEngine? = null\n"
if "private var selectedPlaybackEngine" not in s:
    if engine_field not in s:
        raise SystemExit("Could not locate LibVLC engine field for player selector")
    s = s.replace(engine_field, engine_field + '    private var selectedPlaybackEngine = "EXO"\n' + "    private var playerSwitchButton: android.widget.TextView? = null\n", 1)

pattern = re.compile(
    r'            if \(preferExoAfterLeavingDts\) \{\s*'
    r'if \(!isDtsSelected\(p\)\) preferExoAfterLeavingDts = false\s*'
    r'return\s*'
    r'\}\s*'
    r'val wantVlc = .*?\n'
    r'            if \(wantVlc && vlcEngine == null\) startLibVlcHandoff\(p\)\s*'
    r'else if \(!wantVlc && vlcEngine != null\) stopLibVlcHandoff\(p\)',
    re.S
)
replacement = '''            val wantVlc = selectedPlaybackEngine == "VLC"
            if (wantVlc && vlcEngine == null) startLibVlcHandoff(p)
            else if (!wantVlc && vlcEngine != null) stopLibVlcHandoff(p)'''
s, count = pattern.subn(replacement, s, count=1)
if count != 1 and 'val wantVlc = selectedPlaybackEngine == "VLC"' not in s:
    raise SystemExit("Could not replace automatic DTS handoff with selected-player routing")

old_audio = '''                            if (selected.second.contains("DTS", ignoreCase = true)) {
                                Toast.makeText(this, "DTS passthrough active / DTS 直通播放", Toast.LENGTH_SHORT).show()
                            } else {
                                // Leaving DTS/DTS-HD: release LibVLC and resume the default ExoPlayer track.
                                preferExoAfterLeavingDts = true
                                Toast.makeText(this, "Switching to ExoPlayer / 切换到 ExoPlayer", Toast.LENGTH_SHORT).show()
                                mainHandler.post { exoPlayer?.let { stopLibVlcHandoff(it) } }
                            }'''
new_audio = '''                            // Silent track change; retain the selected playback engine.'''
if old_audio in s:
    s = s.replace(old_audio, new_audio, 1)
elif "Switching to ExoPlayer / 切换到 ExoPlayer" in s:
    raise SystemExit("Could not patch VLC audio selection so it keeps VLC active")

# Put the selector in the existing bottom HUD, beside the episode and tunnel controls.
# Do not add a floating button to the video surface.
floating_anchor = "        nativePlayerContainer.addView(centerSpeedText, speedLp)\\n"
if floating_anchor in s:
    s = s.replace(floating_anchor, floating_anchor, 1)

switch_anchor = "        val sourceSwitchBtn = TextView(this).apply {"
if "val engineSwitchBtn = TextView(this)" not in s:
    if switch_anchor not in s:
        raise SystemExit("Could not locate bottom-HUD controls beside the tunnel switch")
    switch_ui = '''        val engineSwitchBtn = TextView(this).apply {
            text = selectedPlaybackEngine
            setTextColor(Color.WHITE)
            textSize = 13f
            setPadding(14, 8, 14, 8)
            setBackgroundColor(Color.parseColor("#26FFFFFF"))
            isFocusable = true
            setOnClickListener {
                val next = if (selectedPlaybackEngine == "EXO") "VLC" else "EXO"
                selectPlaybackEngine(next)
            }
        }
        playerSwitchButton = engineSwitchBtn

'''
    s = s.replace(switch_anchor, switch_ui + switch_anchor, 1)

tunnel_anchor = "        bottomHud.addView(tunnelBtn)\n"
if "bottomHud.addView(engineSwitchBtn)" not in s:
    if tunnel_anchor not in s:
        raise SystemExit("Could not locate tunnel button position in bottom HUD")
    s = s.replace(tunnel_anchor, "        bottomHud.addView(engineSwitchBtn)\n        bottomHud.addView(View(this), LinearLayout.LayoutParams(8, 1))\n" + tunnel_anchor, 1)

focus_old = "            refreshBtn, tunnelBtn, externalPlayerBtn"
focus_new = "            refreshBtn, tunnelBtn, externalPlayerBtn, engineSwitchBtn"
if focus_old in s:
    s = s.replace(focus_old, focus_new, 1)

method_anchor = "    private fun toggleNativePlayPause() {"
if "private fun selectPlaybackEngine(engine: String)" not in s:
    method = '''    private fun selectPlaybackEngine(engine: String) {
        val next = if (engine.equals("VLC", ignoreCase = true)) "VLC" else "EXO"
        val p = exoPlayer
        if (p == null) return
        selectedPlaybackEngine = next
        playerSwitchButton?.text = next
        netLog("PLAYER_SWITCH selected=" + next + " position=" + activePositionMs())
        if (next == "VLC") {
            if (vlcEngine == null && !vlcStarting) startLibVlcHandoff(p)
        } else {
            if (vlcEngine != null) stopLibVlcHandoff(p)
        }
        showPlayerHudTemporarily(2500L)
    }

'''
    if method_anchor not in s:
        raise SystemExit("Could not locate native playback controls for engine switch method")
    s = s.replace(method_anchor, method + method_anchor, 1)

# Suppress the player-selection confirmation toasts requested for CinePlanetEX.
# Keep genuine playback errors and other user feedback intact.
# Suppress only the specific player-selection toast calls. Keep matching on a
# single source line: DOTALL here can consume unrelated Kotlin methods between
# the first Toast.makeText and a later DTS string.
toast_patterns = [
    re.compile(r'Toast\\.makeText\\([^\\n]*(?:DTS.{0,80}(?:VLC|vlc)|(?:VLC|vlc).{0,80}DTS|exo player selected as player|selected as player)[^\\n]*\\)\\.show\\(\\)', re.I),
]
for toast_pattern in toast_patterns:
    s, removed = toast_pattern.subn("", s)
    if removed:
        print(f"Removed {removed} unwanted player-selection toast(s)")

main.write_text(s, encoding="utf-8")
print("Added EXO/VLC session selector; audio-track changes no longer change the selected engine.")
