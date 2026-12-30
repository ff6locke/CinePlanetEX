import os
import re
from pathlib import Path

root = Path(os.environ["GRADLE_DIR"])
main = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
s = main.read_text(encoding="utf-8")

field = "    private var vlcEngine: com.cineplanetex.oktv.playback.CinePlanetLibVlcEngine? = null\n"
if "private var vlcAdapter:" not in s:
    if field not in s:
        raise SystemExit("Could not locate vlcEngine field")
    s = s.replace(field, field + "    private var vlcAdapter: com.cineplanetex.oktv.playback.CinePlanetLibVlcPlayerAdapter? = null\n    private var vlcSpinnerViewGuard: Runnable? = null\n", 1)

start = s.find("        // LibVLC owns playback now: hide ExoPlayer's controller and use VLC controls.")
if start < 0:
    start = s.find("        // Keep the original ExoPlayer/Media3 GUI, but send its commands to the LibVLC adapter.")
if start < 0:
    raise SystemExit("Could not locate either original or adapter DTS UI handoff block")
end_marker = '        netLog("DTS handoff to libVLC pos=$pos direct=$useDirect")'
end = s.find(end_marker, start)
if end >= 0:
    end += len(end_marker)
else:
    clock_marker = "        vlcProgressHandler.post(vlcClock)"
    clock_end = s.find(clock_marker, start)
    if clock_end < 0:
        raise SystemExit("Could not locate end of existing LibVLC PlayerView handoff block")
    end = clock_end + len(clock_marker)

replacement = """        // LibVLC is the playback engine; expose it through the existing Media3 PlayerView.
        // Do not add a second VLC button/seekbar panel.
        vlcEngine = eng
        val adapter = com.cineplanetex.oktv.playback.CinePlanetLibVlcPlayerAdapter(eng)
        vlcAdapter = adapter
        playerView.player = adapter
        // Keep the Media3-only center loading view hidden while LibVLC owns playback.
        val spinnerGuard = object : Runnable {
            override fun run() {
                if (vlcEngine != null) {
                    // Suppress controller pop-ups as well as the Media3 buffering view
                    // for the entire time LibVLC owns this VOD session.
                    playerView.setControllerAutoShow(false)
                    playerView.hideController()
                    val spinner = playerView.findViewById<android.view.View>(androidx.media3.ui.R.id.exo_buffering)
                    spinner?.visibility = View.GONE
                    spinner?.alpha = 0f
                    spinner?.isClickable = false
                    mainHandler.postDelayed(this, 250L)
                }
            }
        }
        vlcSpinnerViewGuard = spinnerGuard
        mainHandler.post(spinnerGuard)
        playerView.useController = false
        // Prevent PlayerView from auto-opening its Exo/Media3 controller on VLC adapter
        // READY/track-change events. Remote-key interaction can still show it on demand.
        playerView.setControllerAutoShow(false)
        playerView.setShowBuffering(androidx.media3.ui.PlayerView.SHOW_BUFFERING_WHEN_PLAYING)
        playerView.hideController()
        mainHandler.postDelayed({ if (vlcEngine === eng) playerView.hideController() }, 300L)
        playerView.findViewById<android.view.View>(androidx.media3.ui.R.id.exo_buffering)?.visibility = View.GONE
        netLog("DTS handoff to LibVLC with controls hidden pos=$pos direct=$useDirect")"""
s = s[:start] + replacement + s[end:]

# Restore ExoPlayer as the PlayerView's actual player before releasing LibVLC.
# This must be applied here (after the handoff block rewrite), otherwise the earlier
# DTS patch's cleanup can be overwritten and PlayerView remains bound to the VLC adapter.
stop_start = s.find("    private fun stopLibVlcHandoff(p: ExoPlayer) {")
stop_end = s.find("\n    }", stop_start)
if stop_start < 0 or stop_end < 0:
    raise SystemExit("Could not locate final stopLibVlcHandoff method for PlayerView restoration")
stop_block = s[stop_start:stop_end]
restore = """        vlcSpinnerViewGuard?.let { mainHandler.removeCallbacks(it) }
        vlcSpinnerViewGuard = null
        hideVlcControls()
        playerView.player = p
        vlcAdapter = null
        playerView.useController = false
        playerView.setControllerAutoShow(false)
        playerView.hideController()
        playerView.setShowBuffering(androidx.media3.ui.PlayerView.SHOW_BUFFERING_WHEN_PLAYING)
"""
if "playerView.player = p" not in stop_block:
    pos = stop_block.find("        val pos = eng.currentTimeMs()")
    if pos < 0:
        raise SystemExit("Could not locate VLC position capture in stopLibVlcHandoff")
    line_end = stop_block.find("\n", pos)
    stop_block = stop_block[:line_end+1] + restore + stop_block[line_end+1:]
    s = s[:stop_start] + stop_block + s[stop_end:]

# On return from VLC, restore the original ExoPlayer to PlayerView before releasing the adapter.
s = s.replace("        hideVlcControls()\n        playerView.useController = false\n", "        hideVlcControls()\n        playerView.player = p\n        vlcAdapter = null\n        playerView.useController = false\n", 1)
# Release path (activity teardown) restores the current ExoPlayer reference when available.
needle = "        vlcEngine = null\n        vlcLayout?.visibility = View.GONE\n"
if needle in s:
    s = s.replace(needle, "        vlcEngine = null\n        vlcAdapter = null\n        try { exoPlayer?.let { playerView.player = it } } catch (_: Throwable) {}\n        vlcLayout?.visibility = View.GONE\n", 1)

# Disable automatic controller pop-ups for every VOD, not only during the LibVLC handoff.
# This keeps the normal Media3/Exo controller closed on initial load and audio-track changes.
# Explicit remote-key interaction can still reveal the controller.
transition_anchor = "override fun onMediaItemTransition"
transition_pos = s.find(transition_anchor)
if transition_pos >= 0:
    body_pos = s.find("{", transition_pos)
    if body_pos < 0:
        raise SystemExit("Could not locate onMediaItemTransition body")
    guard = """
                    playerView.setControllerAutoShow(false)
                    playerView.hideController()
                    playerView.postDelayed({ playerView.hideController() }, 350L)
"""
    if "setControllerAutoShow(false)" not in s[body_pos:body_pos+500]:
        s = s[:body_pos+1] + guard + s[body_pos+1:]

# Keep automatic controller display disabled when returning from LibVLC to ExoPlayer.
s = s.replace("        playerView.setControllerAutoShow(true)\\n", "        playerView.setControllerAutoShow(false)\\n")
s = s.replace("        playerView.setControllerAutoShow(true)\n", "        playerView.setControllerAutoShow(false)\n")

# The old panel is deliberately disabled; keep a no-op cleanup method for existing call sites.
s = re.sub(
    r"    private var vlcControlsView: android\.view\.View\? = null\n    private var vlcSeekBar: android\.widget\.SeekBar\? = null\n    private var vlcClockLabel: android\.widget\.TextView\? = null\n\n    private fun showVlcControls\(engine: com\.cineplanetex\.oktv\.playback\.CinePlanetLibVlcEngine\) \{.*?\n    private fun hideVlcControls\(\) \{.*?\n    \}\n",
    "    // Separate VLC controls were removed. The existing Media3 PlayerView controls the VLC adapter.\n    private fun hideVlcControls() {}\n",
    s,
    count=1,
    flags=re.S
)
if "private fun showVlcControls(" in s or "vlcSeekBar" in s or "vlcClockLabel" in s:
    raise SystemExit("Old separate VLC controls were not fully removed")
# Remove DTS/VLC playback confirmation toasts from the generated activity.
s = re.sub(
    r'(?m)^\s*Toast\.makeText\([^\n]*(?:DTS|VLC)[^\n]*\)\.show\(\)\s*$',
    '',
    s,
)
# Hide the controller immediately when a LibVLC handoff begins.
start_method = "    private fun startLibVlcHandoff(p: ExoPlayer) {"
start_at = s.find(start_method)
if start_at < 0:
    raise SystemExit("Could not locate startLibVlcHandoff to hide the interface immediately")
body_at = s.find("\n", start_at) + 1
hide_now = """        playerView.setControllerAutoShow(false)
        playerView.hideController()
        playerView.findViewById<android.view.View>(androidx.media3.ui.R.id.exo_buffering)?.visibility = View.GONE
"""
if "playerView.setControllerAutoShow(false)" not in s[body_at:body_at+500]:
    s = s[:body_at] + hide_now + s[body_at:]

# CinePlanetEX uses its own FongMi/OKTV HUD for both playback engines.
# Never re-enable Media3 PlayerView's built-in controller when VLC hands back to Exo,
# otherwise a second Exo menu appears in sync with the custom HUD.
s = s.replace("playerView.useController = true", "playerView.useController = false")
s = s.replace("playerView.setControllerAutoShow(true)", "playerView.setControllerAutoShow(false)")

main.write_text(s, encoding="utf-8")
print("Integrated LibVLC adapter into the existing PlayerView; removed separate VLC controls.")
