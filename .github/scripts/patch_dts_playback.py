import os
from pathlib import Path

root = Path(os.environ.get("PROJECT_ROOT", "./CinePlanetEX_extracted")).resolve()
main_path = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
engine_path = root / "app/src/main/java/com/cineplanetex/oktv/playback/CinePlanetLibVlcEngine.kt"
if not main_path.is_file() or not engine_path.is_file():
    raise SystemExit(f"Missing source files under {root}")

main = main_path.read_text(encoding="utf-8")
engine = engine_path.read_text(encoding="utf-8")

def replace_once(src, old, new, label):
    count = src.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one source match, found {count}")
    return src.replace(old, new, 1)

# A DTS track must be handed to LibVLC without stopping/preparing ExoPlayer.
old_restart = """                    // A DTS track chosen mid-playback stalls if the audio path is changed in place. Restart from the same
                    // position, as a fresh start with the DTS track does (the GX1 starts with DTS and plays).
                    if (trackType == C.TRACK_TYPE_AUDIO && (fmt.sampleMimeType ?: "").startsWith("audio/vnd.dts")) {
                        val pos = player.currentPosition
                        netLog("DTS restart at pos=$pos")
                        player.stop()
                        player.prepare()
                        player.seekTo(pos)
                        player.play()
                    }
"""
if old_restart in main:
    main = replace_once(main, old_restart, "", "remove ExoPlayer DTS restart")
elif "netLog(\"DTS restart at pos=$pos\")" in main:
    raise SystemExit("DTS restart block changed unexpectedly; refusing partial patch")

# Return from VLC only after ExoPlayer is READY, then restore the VLC playback position.
old_stop = """    private fun stopLibVlcHandoff(p: ExoPlayer) {
        val eng = vlcEngine ?: return
        val pos = eng.currentTimeMs()
        eng.release()
        clearCrumb()
        vlcEngine = null
        vlcLayout?.visibility = View.GONE
        playerView.videoSurfaceView?.visibility = View.VISIBLE
        playerView.setShutterBackgroundColor(android.graphics.Color.BLACK)
        playerView.setBackgroundColor(android.graphics.Color.BLACK)
        p.seekTo(pos)
        p.play()
        netLog("DTS handoff back to ExoPlayer pos=$pos")
    }
"""
new_stop = """    private fun stopLibVlcHandoff(p: ExoPlayer) {
        val eng = vlcEngine ?: return
        val pos = eng.currentTimeMs().takeIf { it > 0L } ?: p.currentPosition
        vlcRelay.stop()
        eng.release()
        clearCrumb()
        vlcEngine = null
        vlcLayout?.visibility = View.GONE
        playerView.videoSurfaceView?.visibility = View.VISIBLE
        playerView.setShutterBackgroundColor(android.graphics.Color.BLACK)
        playerView.setBackgroundColor(android.graphics.Color.BLACK)
        p.playWhenReady = false
        val readyListener = object : Player.Listener {
            override fun onPlaybackStateChanged(playbackState: Int) {
                if (playbackState == Player.STATE_READY) {
                    p.removeListener(this)
                    p.seekTo(pos.coerceAtLeast(0L))
                    p.play()
                    netLog("DTS handoff back to ExoPlayer READY pos=$pos")
                }
            }
        }
        p.addListener(readyListener)
        p.prepare()
        netLog("DTS handoff back to ExoPlayer preparing pos=$pos")
    }
"""
if "DTS handoff back to ExoPlayer READY pos=" not in main:
    main = replace_once(main, old_stop, new_stop, "READY-gated VLC-to-ExoPlayer handoff")

# Keep the requested seek until LibVLC reports that playback has actually started.
if "private var pendingStartPositionMs = 0L" not in engine:
    engine = replace_once(engine,
        "    private var attachedLayout: VLCVideoLayout? = null\n    private var released = false\n",
        "    private var attachedLayout: VLCVideoLayout? = null\n    private var released = false\n    private var pendingStartPositionMs = 0L\n    private val mainHandler = android.os.Handler(android.os.Looper.getMainLooper())\n",
        "LibVLC pending seek state")

old_open_tail = """        mediaPlayer.media = media
        media.release()
        if (startPositionMs > 0L) mediaPlayer.setTime(startPositionMs)
        mediaPlayer.play()
"""
new_open_tail = """        mediaPlayer.media = media
        media.release()
        pendingStartPositionMs = startPositionMs.coerceAtLeast(0L)
        mediaPlayer.setEventListener { event ->
            if (event.type == MediaPlayer.Event.Playing) {
                val target = pendingStartPositionMs
                if (target > 0L) {
                    pendingStartPositionMs = 0L
                    mainHandler.postDelayed({
                        if (!released) {
                            mediaPlayer.setTime(target)
                            android.util.Log.i("CinePlanetDTS", "VLC_START_SEEK applied=$target current=${mediaPlayer.time}")
                        }
                    }, 500L)
                }
            }
        }
        mediaPlayer.play()
"""
if "VLC_START_SEEK applied=" not in engine:
    engine = replace_once(engine, old_open_tail, new_open_tail, "defer initial VLC seek until Playing")

old_seek = "    fun seekTo(positionMs: Long) { if (!released) mediaPlayer.setTime(positionMs.coerceAtLeast(0L)) }\n"
new_seek = """    fun seekTo(positionMs: Long) {
        if (released) return
        val target = positionMs.coerceAtLeast(0L)
        mediaPlayer.setTime(target)
        android.util.Log.i("CinePlanetDTS", "VLC_SEEK requested=$target current=${mediaPlayer.time}")
    }
    fun durationMs(): Long = if (released) 0L else mediaPlayer.length.coerceAtLeast(0L)
"""
if "fun durationMs()" not in engine:
    engine = replace_once(engine, old_seek, new_seek, "LibVLC seek and duration access")

main_path.write_text(main, encoding="utf-8")
engine_path.write_text(engine, encoding="utf-8")
print("DTS handoff patch applied to actual source.")
