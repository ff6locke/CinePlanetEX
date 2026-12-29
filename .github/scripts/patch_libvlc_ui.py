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
end_marker = '        netLog("DTS handoff to libVLC pos=$pos direct=$useDirect")'
end = s.find(end_marker, start)
if start < 0 or end < 0:
    raise SystemExit("Could not locate DTS UI handoff block")
end += len(end_marker)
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
        playerView.useController = true
        playerView.setShowBuffering(androidx.media3.ui.PlayerView.SHOW_BUFFERING_WHEN_PLAYING)
        playerView.showController()
        playerView.findViewById<android.view.View>(androidx.media3.ui.R.id.exo_buffering)?.visibility = View.GONE
        netLog("DTS handoff to LibVLC through existing Media3 PlayerView pos=$pos direct=$useDirect")
        // Briefly show the existing CinePlanet HUD, then hide it automatically.
        showPlayerHudTemporarily(3500L, showEpisodes = false)"""
s = s[:start] + replacement + s[end:]

# On return from VLC, restore the original ExoPlayer to PlayerView before releasing the adapter.
s = s.replace("        hideVlcControls()\n        playerView.useController = true\n", "        hideVlcControls()\n        playerView.player = p\n        vlcAdapter = null\n        playerView.useController = true\n", 1)
# Release path (activity teardown) restores the current ExoPlayer reference when available.
needle = "        vlcEngine = null\n        vlcLayout?.visibility = View.GONE\n"
if needle in s:
    s = s.replace(needle, "        vlcEngine = null\n        vlcAdapter = null\n        try { exoPlayer?.let { playerView.player = it } } catch (_: Throwable) {}\n        vlcLayout?.visibility = View.GONE\n", 1)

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
main.write_text(s, encoding="utf-8")
print("Integrated LibVLC adapter into the existing PlayerView; removed separate VLC controls.")
