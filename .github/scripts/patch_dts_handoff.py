import os
from pathlib import Path

root = Path(os.environ["PROJECT_ROOT"])
source = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
text = source.read_text(encoding="utf-8")

start = text.find("    private fun startLibVlcHandoff(p: ExoPlayer) {")
end = text.find("    private fun openLibVlcAt(pos: Long, haveDirect: Boolean) {", start)
if start < 0 or end < 0:
    raise SystemExit("Could not locate current startLibVlcHandoff/openLibVlcAt methods")

replacement = '''    private fun startLibVlcHandoff(p: ExoPlayer) {
        if (vlcStarting) return
        val proxyLink = isLocalSpiderLink(lastPlayUrl)
        val pos = p.currentPosition
        if (proxyLink && cloudSourceJson.isNotBlank() && lastCloudDirectUrl.isBlank()) {
            // Resolve the direct cloud address first; then release ExoPlayer before VLC takes AudioTrack.
            vlcStarting = true
            crumb("1a resolve cloud direct link")
            ioExecutor.execute {
                val direct = try { resolveCloudForSpiderInternal(cloudSourceFlag, cloudSourceJson) } catch (_: Throwable) { "" }
                runOnUiThread {
                    vlcStarting = false
                    stopExoThenOpenVlc(p, pos, direct.isNotBlank())
                }
            }
        } else {
            stopExoThenOpenVlc(p, pos, lastCloudDirectUrl.isNotBlank())
        }
    }

    // ExoPlayer and LibVLC must never own the HDMI AudioTrack simultaneously.
    private fun stopExoThenOpenVlc(p: ExoPlayer, pos: Long, haveDirect: Boolean) {
        if (vlcStarting) return
        vlcStarting = true
        try {
            p.pause()
            p.stop()
        } catch (t: Throwable) {
            vlcStarting = false
            netLog("DTS ExoPlayer stop failed: ${t.javaClass.simpleName}: ${t.message}")
            return
        }

        var completed = false
        lateinit var listener: Player.Listener
        val handler = android.os.Handler(android.os.Looper.getMainLooper())
        val finish = {
            if (!completed) {
                completed = true
                try { p.removeListener(listener) } catch (_: Throwable) {}
                handler.removeCallbacksAndMessages("dts-vlc-handoff")
                vlcStarting = false
                netLog("DTS ExoPlayer released state=${p.playbackState}; opening LibVLC at pos=$pos")
                openLibVlcAt(pos, haveDirect)
            }
        }
        listener = object : Player.Listener {
            override fun onPlaybackStateChanged(playbackState: Int) {
                if (playbackState == Player.STATE_IDLE) finish()
            }
        }
        p.addListener(listener)
        handler.postAtTime(finish, "dts-vlc-handoff", android.os.SystemClock.uptimeMillis() + 2500L)
        if (p.playbackState == Player.STATE_IDLE) finish()
    }

'''
text = text[:start] + replacement + text[end:]
source.write_text(text, encoding="utf-8")
print("Patched DTS handoff: ExoPlayer stop + wait for STATE_IDLE before LibVLC opens")
