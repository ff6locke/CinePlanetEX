import os
from pathlib import Path

root = Path(os.environ.get("PROJECT_ROOT", "./CinePlanetEX_extracted")).resolve()
main_path = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
engine_path = root / "app/src/main/java/com/cineplanetex/oktv/playback/CinePlanetLibVlcEngine.kt"
if not main_path.is_file() or not engine_path.is_file():
    raise SystemExit(f"Missing source files under {root}")

main = main_path.read_text(encoding="utf-8")
engine = engine_path.read_text(encoding="utf-8")

def rep(src, old, new, label):
    n = src.count(old)
    if n != 1:
        if n == 0 and label in ("audio cache field", "cache audio groups"):
            lines = src.splitlines()
            terms = ("vlcFallback", "vlcHandoff", "onTracksChanged", "currentTracks", "TRACK_TYPE_AUDIO", "ExoPlayer")
            hits = [(i + 1, line) for i, line in enumerate(lines) if any(term in line for term in terms)]
            print("SOURCE DIAGNOSTIC " + label)
            for line_no, line in hits[:100]:
                print(f"{line_no}: {line}")
            print("SOURCE WINDOW MainActivity.kt lines 130-330")
            for line_no, line in enumerate(lines[129:330], 130):
                print(f"{line_no}: {line}")
            print("SOURCE WINDOW MainActivity.kt lines 2540-2605")
            for line_no, line in enumerate(lines[2539:2605], 2540):
                print(f"{line_no}: {line}")
            engine_lines = engine.splitlines()
            print("SOURCE WINDOW CinePlanetLibVlcEngine.kt lines 1-260")
            for line_no, line in enumerate(engine_lines[:260], 1):
                print(f"{line_no}: {line}")
            print("SOURCE WINDOW MainActivity.kt lines 1-130")
            for line_no, line in enumerate(lines[:130], 1):
                print(f"{line_no}: {line}")
            print("SOURCE WINDOW MainActivity.kt lines 2780-2960")
            for line_no, line in enumerate(lines[2779:2960], 2780):
                print(f"{line_no}: {line}")
        raise SystemExit(f"{label}: expected one exact match, got {n}")
    return src.replace(old, new, 1)

if "private var cachedAudioTrackGroups:" not in main:
    main = rep(main,
        "    private var vlcFallbackPlayer: ExoPlayer? = null\n",
        "    private var vlcFallbackPlayer: ExoPlayer? = null\n    private var cachedAudioTrackGroups: List<androidx.media3.common.Tracks.Group> = emptyList()\n",
        "audio cache field")

if "val audioGroups = tracks.groups.filter { it.type == C.TRACK_TYPE_AUDIO }" not in main:
    main = rep(main,
        "                override fun onTracksChanged(tracks: androidx.media3.common.Tracks) {\n                    handoffForDts(player)\n",
        "                override fun onTracksChanged(tracks: androidx.media3.common.Tracks) {\n                    val audioGroups = tracks.groups.filter { it.type == C.TRACK_TYPE_AUDIO }\n                    if (audioGroups.isNotEmpty()) cachedAudioTrackGroups = audioGroups\n                    handoffForDts(player)\n",
        "cache audio groups")

if "val currentGroups = player.currentTracks.groups.filter { it.type == trackType }" not in main:
    main = rep(main,
        "        val groups = player.currentTracks.groups.filter { it.type == trackType }\n",
        "        val currentGroups = player.currentTracks.groups.filter { it.type == trackType }\n        val groups = if (trackType == C.TRACK_TYPE_AUDIO && vlcHandoffActive && currentGroups.isEmpty()) cachedAudioTrackGroups else currentGroups\n",
        "track selector cached groups")

old_stop = """    private fun stopLibVlcHandoff(p: ExoPlayer) {
        val eng = vlcEngine ?: return
        val pos = eng.currentTimeMs()
        eng.release()
        clearCrumb()
        vlcEngine = null
        vlcHandoffActive = false
        vlcStarting = false
        vlcFallbackPlayer = null
        vlcLayout?.visibility = View.GONE
        playerView.videoSurfaceView?.visibility = View.VISIBLE
        playerView.setShutterBackgroundColor(android.graphics.Color.BLACK)
        playerView.setBackgroundColor(android.graphics.Color.BLACK)
        p.seekTo(pos)
        if (p.playbackState == Player.STATE_IDLE) p.prepare()
        p.play()
        netLog("DTS handoff back to ExoPlayer pos=$pos; ExoPlayer renderers re-prepared")
    }
"""
new_stop = """    private fun stopLibVlcHandoff(p: ExoPlayer) {
        val eng = vlcEngine ?: return
        val pos = eng.currentTimeMs().takeIf { it > 0L } ?: vlcResumePositionMs
        vlcResumePositionMs = pos
        vlcRelay.stop()
        eng.release()
        clearCrumb()
        vlcEngine = null
        vlcHandoffActive = false
        vlcStarting = false
        vlcFallbackPlayer = null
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
    main = rep(main, old_stop, new_stop, "VLC to Exo reverse handoff")

old_action = """                    // DTS handoff is handled by onTracksChanged. Do not restart ExoPlayer here:
                    // restarting races renderer shutdown against LibVLC startup.
                    Toast.makeText(this, "已选择: $desc", Toast.LENGTH_SHORT).show()
"""
new_action = """                    val chosenMime = fmt.sampleMimeType ?: ""
                    if (trackType == C.TRACK_TYPE_AUDIO && vlcHandoffActive && !chosenMime.startsWith("audio/vnd.dts")) {
                        stopLibVlcHandoff(player)
                    }
                    Toast.makeText(this, "已选择: $desc", Toast.LENGTH_SHORT).show()
"""
if 'val chosenMime = fmt.sampleMimeType ?: ""' not in main:
    main = rep(main, old_action, new_action, "selected non-DTS track")

old_auto = """                    .clearOverridesOfType(trackType)
                    .build()
                Toast.makeText(this, "已切换为自动", Toast.LENGTH_SHORT).show()
"""
new_auto = """                    .clearOverridesOfType(trackType)
                    .build()
                if (trackType == C.TRACK_TYPE_AUDIO && vlcHandoffActive) stopLibVlcHandoff(player)
                Toast.makeText(this, "已切换为自动", Toast.LENGTH_SHORT).show()
"""
if "if (trackType == C.TRACK_TYPE_AUDIO && vlcHandoffActive) stopLibVlcHandoff(player)" not in main:
    main = rep(main, old_auto, new_auto, "automatic audio track")

old_rewind = """                    exoPlayer?.let { p ->
                        val target = maxOf(0L, p.currentPosition - 15000L)
                        p.seekTo(target)
                        val dur = p.duration.coerceAtLeast(0L)
"""
new_rewind = """                    exoPlayer?.let { p ->
                        val vlc = vlcEngine
                        val current = vlc?.currentTimeMs() ?: p.currentPosition
                        val duration = vlc?.durationMs() ?: p.duration
                        val target = (current - 15000L).coerceAtLeast(0L)
                        if (vlc != null) vlc.seekTo(target) else p.seekTo(target)
                        val dur = duration.coerceAtLeast(0L)
"""
if "val current = vlc?.currentTimeMs() ?: p.currentPosition" not in main:
    main = rep(main, old_rewind, new_rewind, "remote rewind")

old_forward = """                    exoPlayer?.let { p ->
                        val dur = if (p.duration > 0L) p.duration else Long.MAX_VALUE
                        val target = minOf(dur, p.currentPosition + 15000L)
                        p.seekTo(target)
                        val clockStr = if (p.duration > 0L) "${formatMsClock(target)} / ${formatMsClock(p.duration)}" else formatMsClock(target)
"""
new_forward = """                    exoPlayer?.let { p ->
                        val vlc = vlcEngine
                        val current = vlc?.currentTimeMs() ?: p.currentPosition
                        val duration = vlc?.durationMs() ?: p.duration
                        val dur = if (duration > 0L) duration else Long.MAX_VALUE
                        val target = minOf(dur, current + 15000L)
                        if (vlc != null) vlc.seekTo(target) else p.seekTo(target)
                        val clockStr = if (duration > 0L) "${formatMsClock(target)} / ${formatMsClock(duration)}" else formatMsClock(target)
"""
if "val dur = if (duration > 0L) duration else Long.MAX_VALUE" not in main:
    main = rep(main, old_forward, new_forward, "remote fast-forward")

old_rewind2 = """                    exoPlayer?.let { p ->
                        val target = maxOf(0L, p.currentPosition - 15000L)
                        p.seekTo(target)
                        nativeStatusText.text = "快退 15秒 (${target / 1000}s)"
"""
new_rewind2 = """                    exoPlayer?.let { p ->
                        val vlc = vlcEngine
                        val current = vlc?.currentTimeMs() ?: p.currentPosition
                        val target = (current - 15000L).coerceAtLeast(0L)
                        if (vlc != null) vlc.seekTo(target) else p.seekTo(target)
                        nativeStatusText.text = "快退 15秒 (${target / 1000}s)"
"""
if old_rewind2 in main:
    main = rep(main, old_rewind2, new_rewind2, "second remote rewind")

old_forward2 = """                    exoPlayer?.let { p ->
                        val dur = if (p.duration > 0) p.duration else Long.MAX_VALUE
                        val target = minOf(dur, p.currentPosition + 15000L)
                        p.seekTo(target)
                        nativeStatusText.text = "快进 15秒 (${target / 1000}s)"
"""
new_forward2 = """                    exoPlayer?.let { p ->
                        val vlc = vlcEngine
                        val current = vlc?.currentTimeMs() ?: p.currentPosition
                        val duration = vlc?.durationMs() ?: p.duration
                        val dur = if (duration > 0L) duration else Long.MAX_VALUE
                        val target = minOf(dur, current + 15000L)
                        if (vlc != null) vlc.seekTo(target) else p.seekTo(target)
                        nativeStatusText.text = "快进 15秒 (${target / 1000}s)"
"""
if old_forward2 in main:
    main = rep(main, old_forward2, new_forward2, "second remote fast-forward")

main = main.replace("""        playerView.showController()
        playerView.post {
            playerView.findViewById<View>(androidx.media3.ui.R.id.exo_play_pause)?.apply {
                isFocusable = true
                isFocusableInTouchMode = true
                requestFocus()
            }
        }
""", """        playerView.hideController()
        showPlayerHudTemporarily(10000L)
""", 1)

if "private var pendingStartPositionMs = 0L" not in engine:
    engine = rep(engine,
        "    private var attachedLayout: VLCVideoLayout? = null\n    private var released = false\n",
        "    private var attachedLayout: VLCVideoLayout? = null\n    private var released = false\n    private var pendingStartPositionMs = 0L\n    private val mainHandler = android.os.Handler(android.os.Looper.getMainLooper())\n",
        "VLC pending seek fields")

if "VLC_START_SEEK applied=" not in engine:
    engine = rep(engine,
        '        log("VLC_AUDIO output=android_audiotrack selected=$outputSelected digital_passthrough=$digitalOutputEnabled")\n    }\n',
        """        log("VLC_AUDIO output=android_audiotrack selected=$outputSelected digital_passthrough=$digitalOutputEnabled")
        mediaPlayer.setEventListener { event ->
            if (event.type == MediaPlayer.Event.Playing) {
                val target = pendingStartPositionMs
                if (target > 0L) {
                    pendingStartPositionMs = 0L
                    mainHandler.postDelayed({
                        if (!released) {
                            mediaPlayer.setTime(target)
                            log("VLC_START_SEEK applied=$target current=${mediaPlayer.time}")
                        }
                    }, 500L)
                }
            }
        }
    }
""", "VLC Playing event seek")

if "Do not seek before play" not in engine:
    engine = rep(engine,
        "        if (startPositionMs > 0L) mediaPlayer.setTime(startPositionMs)\n        mediaPlayer.play()\n",
        "        // Network streams may reset setTime() called before playback starts.\n        pendingStartPositionMs = startPositionMs.coerceAtLeast(0L)\n        mediaPlayer.play()\n",
        "defer VLC initial seek")

if "VLC_SEEK requested=" not in engine:
    engine = rep(engine,
        "    fun seekTo(positionMs: Long) { if (!released) mediaPlayer.setTime(positionMs.coerceAtLeast(0L)) }\n",
        """    fun seekTo(positionMs: Long) {
        if (released) return
        val target = positionMs.coerceAtLeast(0L)
        pendingStartPositionMs = 0L
        mediaPlayer.setTime(target)
        log("VLC_SEEK requested=$target current=${mediaPlayer.time}")
    }
""", "VLC seek method")

main_path.write_text(main, encoding="utf-8")
engine_path.write_text(engine, encoding="utf-8")
print("DTS playback patch applied to extracted source.")
