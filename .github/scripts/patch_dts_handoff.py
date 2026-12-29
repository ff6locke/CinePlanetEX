import os
from pathlib import Path

root = Path(os.environ["PROJECT_ROOT"])
source = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
text = source.read_text(encoding="utf-8")
# After a user leaves a DTS/DTS-HD track, keep ExoPlayer active and do not immediately
# hand the same stream back to LibVLC while ExoPlayer is restoring its default track.
flag = "    private var preferExoAfterLeavingDts = false\n"
if "preferExoAfterLeavingDts" not in text:
    dts_anchor = "    private val DTS_VIA_VLC = true\n"
    if dts_anchor not in text:
        raise SystemExit("Could not locate DTS_VIA_VLC setting for Exo return preference")
    text = text.replace(dts_anchor, dts_anchor + flag, 1)
handoff_old = """            val wantVlc = isDtsSelected(p) && (DTS_VIA_VLC || !dtsDecodableHere(p)) && !vlcUnsafe()
            if (wantVlc && vlcEngine == null) startLibVlcHandoff(p)
            else if (!wantVlc && vlcEngine != null) stopLibVlcHandoff(p)"""
handoff_new = """            if (preferExoAfterLeavingDts) {
                if (!isDtsSelected(p)) preferExoAfterLeavingDts = false
                return
            }
            val wantVlc = isDtsSelected(p) && (DTS_VIA_VLC || !dtsDecodableHere(p)) && !vlcUnsafe()
            if (wantVlc && vlcEngine == null) startLibVlcHandoff(p)
            else if (!wantVlc && vlcEngine != null) stopLibVlcHandoff(p)"""
if handoff_old in text:
    text = text.replace(handoff_old, handoff_new, 1)
elif "if (preferExoAfterLeavingDts)" not in text:
    raise SystemExit("Could not locate handoffForDts decision block")

# Keep the VLC surface hidden during the engine/audio handoff. The LibVLC Vout
# event reveals it only after video output is actually ready.
text = text.replace("layout.visibility = View.VISIBLE", "layout.visibility = View.INVISIBLE", 1)


# Keep the LibVLC video layout hidden until its first actual video output.
text = text.replace("vlcLayout?.visibility = View.VISIBLE", "vlcLayout?.visibility = View.INVISIBLE", 1)


start = text.find("    private fun startLibVlcHandoff(p: ExoPlayer) {")
end = text.find("    private fun openLibVlcAt(pos: Long, haveDirect: Boolean) {", start)
if start < 0 or end < 0:
    raise SystemExit("Could not locate current startLibVlcHandoff/openLibVlcAt methods")

replacement = '''    private fun startLibVlcHandoff(p: ExoPlayer) {
        if (vlcStarting) return
        val proxyLink = isLocalSpiderLink(lastPlayUrl)
        val pos = p.currentPosition
        if (proxyLink && cloudSourceJson.isNotBlank() && lastCloudDirectUrl.isBlank()) {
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
        val finish = Runnable {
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
                if (playbackState == Player.STATE_IDLE) finish.run()
            }
        }
        p.addListener(listener)
        handler.postAtTime(finish, "dts-vlc-handoff", android.os.SystemClock.uptimeMillis() + 2500L)
        if (p.playbackState == Player.STATE_IDLE) finish.run()
    }

'''
text = text[:start] + replacement + text[end:]
# Clear only the previous-session diagnostic/unsafe latch at app startup.
# A stale vlc_unsafe preference otherwise disables LibVLC again after relaunch.
on_create = "override fun onCreate(savedInstanceState: Bundle?) {"
super_call = "        super.onCreate(savedInstanceState)"
if on_create not in text or super_call not in text:
    raise SystemExit("Could not locate MainActivity onCreate/super call for startup reset")
if 'remove("vlc_unsafe")' not in text:
    text = text.replace(
        super_call,
        super_call + '\n        getSharedPreferences("dts_debug", MODE_PRIVATE).edit()'
        + '.remove("vlc_unsafe").remove("step").apply()',
        1
    )

# When returning from VLC, ExoPlayer was previously left in STATE_IDLE by stop().
# Re-prepare it at the position reached in VLC; seekTo()+play() alone leaves audio-only/
# black-video sessions on some Android TV devices.
old_stop = '''        p.seekTo(pos)
        p.play()
        netLog("DTS handoff back to ExoPlayer pos=$pos")
'''
new_stop = '''        try {
            // Re-select ExoPlayer's default audio track instead of retaining the DTS override.
            p.trackSelectionParameters = p.trackSelectionParameters.buildUpon()
                .clearOverridesOfType(C.TRACK_TYPE_AUDIO)
                .setTrackTypeDisabled(C.TRACK_TYPE_AUDIO, false)
                .build()
            p.seekTo(pos)
            p.prepare()
            p.play()
            netLog("DTS handoff back to ExoPlayer prepared at pos=$pos")
        } catch (t: Throwable) {
            netLog("DTS ExoPlayer resume failed: ${t.javaClass.simpleName}: ${t.message}")
            Toast.makeText(this, "ExoPlayer 恢复失败: ${t.javaClass.simpleName}", Toast.LENGTH_LONG).show()
        }
'''
if old_stop not in text:
    raise SystemExit("Could not find ExoPlayer return-from-VLC block")
text = text.replace(old_stop, new_stop, 1)

# Also restore the ExoPlayer surface when the Activity releases LibVLC (close/reopen).
old_release = '''        vlcEngine = null
        vlcLayout?.visibility = View.GONE
        clearCrumb()
'''
new_release = '''        vlcEngine = null
        vlcLayout?.visibility = View.GONE
        try {
            playerView.videoSurfaceView?.visibility = View.VISIBLE
            playerView.setShutterBackgroundColor(android.graphics.Color.BLACK)
            playerView.setBackgroundColor(android.graphics.Color.BLACK)
        } catch (_: Throwable) {}
        clearCrumb()
'''
if old_release not in text:
    raise SystemExit("Could not find LibVLC release surface-restoration block")
text = text.replace(old_release, new_release, 1)

# The ExoPlayer buffering indicator is unrelated while LibVLC owns playback.
old_controller = '''        playerView.showController()
        playerView.post {
'''
new_controller = '''        playerView.showController()
        playerView.findViewById<android.view.View>(androidx.media3.ui.R.id.exo_buffering)?.visibility = View.GONE
        playerView.post {
            playerView.findViewById<android.view.View>(androidx.media3.ui.R.id.exo_buffering)?.visibility = View.GONE
'''
if old_controller not in text:
    raise SystemExit("Could not find PlayerView controller setup")
text = text.replace(old_controller, new_controller, 1)

# Route the PlayerView seek-bar scrub to the active LibVLC clock.
if "private var vlcTimeBarListener" not in text:
    anchor = "    private var vlcStarting = false"
    if anchor not in text:
        raise SystemExit("Could not locate vlcStarting property")
    text = text.replace(
        anchor,
        anchor + '\n    private var vlcTimeBarListener: androidx.media3.ui.TimeBar.OnScrubListener? = null'
        + '\n    private val vlcProgressHandler = android.os.Handler(android.os.Looper.getMainLooper())'
        + '\n    private var vlcProgressRunnable: Runnable? = null',
        1
    )

old_open_controls = '''        playerView.showController()
        playerView.findViewById<android.view.View>(androidx.media3.ui.R.id.exo_buffering)?.visibility = View.GONE
        playerView.post {
            playerView.findViewById<android.view.View>(androidx.media3.ui.R.id.exo_buffering)?.visibility = View.GONE
'''
new_open_controls = '''        // LibVLC owns playback now: hide ExoPlayer's controller and use VLC controls.
        vlcEngine = eng
        playerView.useController = false
        playerView.hideController()
        playerView.setShowBuffering(androidx.media3.ui.PlayerView.SHOW_BUFFERING_NEVER)
        showVlcControls(eng)
        vlcProgressRunnable?.let { vlcProgressHandler.removeCallbacks(it) }
        val vlcClock = object : Runnable {
            override fun run() {
                val active = vlcEngine
                if (active != null) {
                    val bar = playerView.findViewById<android.view.View>(androidx.media3.ui.R.id.exo_progress) as? androidx.media3.ui.TimeBar
                    // Suppress the stale ExoPlayer spinner while LibVLC owns playback.
                    playerView.findViewById<android.view.View>(androidx.media3.ui.R.id.exo_buffering)?.visibility = View.GONE
                    val duration = active.durationMs()
                    if (duration > 0L) {
                        bar?.setDuration(duration)
                        bar?.setPosition(active.currentTimeMs().coerceAtMost(duration))
                        bar?.setBufferedPosition(active.currentTimeMs().coerceAtMost(duration))
                    }
                    vlcProgressHandler.postDelayed(this, 500L)
                }
            }
        }
        vlcProgressRunnable = vlcClock
        vlcProgressHandler.post(vlcClock)
        val timeBar = playerView.findViewById<android.view.View>(androidx.media3.ui.R.id.exo_progress) as? androidx.media3.ui.TimeBar
        vlcTimeBarListener?.let { timeBar?.removeListener(it) }
        val vlcScrubber = object : androidx.media3.ui.TimeBar.OnScrubListener {
            override fun onScrubStart(timeBar: androidx.media3.ui.TimeBar, position: Long) {}
            override fun onScrubMove(timeBar: androidx.media3.ui.TimeBar, position: Long) {}
            override fun onScrubStop(timeBar: androidx.media3.ui.TimeBar, position: Long, canceled: Boolean) {
                if (!canceled) vlcEngine?.seekTo(position)
            }
        }
        timeBar?.addListener(vlcScrubber)
        vlcTimeBarListener = vlcScrubber
        playerView.findViewById<android.view.View>(androidx.media3.ui.R.id.exo_buffering)?.visibility = View.GONE
        playerView.post {
            playerView.findViewById<android.view.View>(androidx.media3.ui.R.id.exo_buffering)?.visibility = View.GONE
'''
if old_open_controls not in text:
    raise SystemExit("Could not locate PlayerView controls for VLC seek routing")
text = text.replace(old_open_controls, new_open_controls, 1)

# Remove the old late assignment because VLC is now published before the polling loop.
old_engine_assignment = '''        vlcEngine = eng
        netLog("DTS handoff to libVLC pos=$pos direct=$useDirect")
'''
if old_engine_assignment not in text:
    raise SystemExit("Could not find trailing LibVLC engine assignment")
text = text.replace(old_engine_assignment, '''        netLog("DTS handoff to libVLC pos=$pos direct=$useDirect")
''', 1)

old_stop_head = '''        val pos = eng.currentTimeMs()
        eng.release()
'''
new_stop_head = '''        val pos = eng.currentTimeMs()
        vlcProgressRunnable?.let { vlcProgressHandler.removeCallbacks(it) }
        vlcProgressRunnable = null
        playerView.setShowBuffering(androidx.media3.ui.PlayerView.SHOW_BUFFERING_WHEN_PLAYING)
        try {
            val timeBar = playerView.findViewById<android.view.View>(androidx.media3.ui.R.id.exo_progress) as? androidx.media3.ui.TimeBar
            vlcTimeBarListener?.let { timeBar?.removeListener(it) }
            vlcTimeBarListener = null
        } catch (_: Throwable) {}
        eng.release()
'''
if old_stop_head not in text:
    raise SystemExit("Could not locate VLC stop path to remove seek listener")
text = text.replace(old_stop_head, new_stop_head, 1)


# Extend the buffering auto-refresh threshold from 30s to 90s.
old_timer = "mainHandler.postDelayed(bufferStallRunnable, 30000L)"
new_timer = "mainHandler.postDelayed(bufferStallRunnable, 90000L)"
if old_timer not in text:
    raise SystemExit("Could not find 30-second buffering auto-refresh timer")
text = text.replace(old_timer, new_timer, 1)
text = text.replace("AUTOREFRESH buffering over 30s", "AUTOREFRESH buffering over 90s", 1)
text = text.replace("缓冲超过30秒，自动刷新", "缓冲超过90秒，自动刷新", 1)

# Locate buffering configuration and print nearby lines for safe review.
import re
for candidate in root.rglob("*"):
    if candidate.suffix.lower() not in {".kt", ".java", ".xml", ".properties"}:
        continue
    try:
        lines = candidate.read_text(encoding="utf-8").splitlines()
    except Exception:
        continue
    for index, line in enumerate(lines):
        if re.search(r"setBufferDurationsMs|bufferForPlayback|targetBufferBytes|LoadControl", line):
            lo, hi = max(0, index - 3), min(len(lines), index + 8)
            for n in range(lo, hi):
                print(f"BUFFER_CONFIG {candidate.relative_to(root)}:{n+1}: {lines[n].strip()[:350]}")

import re
for candidate in root.rglob("*"):
    if candidate.suffix.lower() not in {".kt", ".java", ".xml", ".properties"}:
        continue
    try:
        lines = candidate.read_text(encoding="utf-8").splitlines()
    except Exception:
        continue
    for number, line in enumerate(lines, 1):
        if re.search(r"(?i)(refresh|buffer|timeout|30000|30_000|30\\s*\\*\\s*1000)", line):
            print(f"BUFFER_SCAN {candidate.relative_to(root)}:{number}: {line.strip()[:350]}")


# Diagnostic: expose audio-track UI and selection code for the next handoff repair.
for i, line in enumerate(text.splitlines()):
    if re.search(r"(?i)(audioTrack|audio_track|TrackSelection|setTrackSelection|exo_audio|showTrack|trackSelector|selectedAudio)", line):
        print(f"AUDIO_TRACK_SOURCE {i+1}: {line[:500]}")

# Diagnostic: expose the actual LibVLC clock and track-return paths in Actions logs.
for candidate in root.rglob("CinePlanetLibVlcEngine.kt"):
    lines = candidate.read_text(encoding="utf-8").splitlines()
    print("=== VLC ENGINE SOURCE DIAGNOSTIC ===")
    for i, line in enumerate(lines):
        if any(k in line for k in ("currentTimeMs", "durationMs", "seekTo(", "setEventListener", "MediaPlayer.Event", "play()", "pause()", "release()")):
            lo, hi = max(0, i - 3), min(len(lines), i + 5)
            for n in range(lo, hi):
                print(f"VLC_ENGINE {n+1}: {lines[n][:300]}")
for key in ("private fun stopLibVlcHandoff", "private fun handoffForDts", "override fun onTracksChanged", "private fun openLibVlcAt"):
    i = text.find(key)
    if i >= 0:
        print(f"=== MAIN ACTIVITY {key} ===")
        print(text[i:i+6500])


# Add a minimal controller owned by LibVLC while DTS playback is active.
if "private fun showVlcControls(" not in text:
    vlc_controls = r'''    private var vlcControlsView: android.view.View? = null
    private var vlcSeekBar: android.widget.SeekBar? = null
    private var vlcClockLabel: android.widget.TextView? = null

    private fun showVlcControls(engine: com.cineplanetex.oktv.playback.CinePlanetLibVlcEngine) {
        val parent = playerView.parent as? android.view.ViewGroup ?: return
        hideVlcControls()
        val panel = android.widget.LinearLayout(this).apply {
            orientation = android.widget.LinearLayout.VERTICAL
            setPadding(16, 8, 16, 8)
            setBackgroundColor(0xCC101010.toInt())
        }
        val row = android.widget.LinearLayout(this).apply { orientation = android.widget.LinearLayout.HORIZONTAL }
        val play = android.widget.Button(this).apply {
            text = "Pause"
            setOnClickListener {
                if (engine.isPlaying()) { engine.pause(); text = "Play" }
                else { engine.play(); text = "Pause" }
            }
        }
        val clock = android.widget.TextView(this).apply {
            setTextColor(android.graphics.Color.WHITE)
            text = "00:00"
            gravity = android.view.Gravity.CENTER
        }
        val audio = android.widget.Button(this).apply {
            text = "Audio"
            setOnClickListener { showVlcAudioTrackDialog() }
        }
        row.addView(play, android.widget.LinearLayout.LayoutParams(0, -2, 1f))
        row.addView(clock, android.widget.LinearLayout.LayoutParams(0, -2, 2f))
        row.addView(audio, android.widget.LinearLayout.LayoutParams(0, -2, 1f))
        val seek = android.widget.SeekBar(this).apply {
            max = 1000
            setOnSeekBarChangeListener(object : android.widget.SeekBar.OnSeekBarChangeListener {
                override fun onProgressChanged(s: android.widget.SeekBar, p: Int, user: Boolean) {}
                override fun onStartTrackingTouch(s: android.widget.SeekBar) {}
                override fun onStopTrackingTouch(s: android.widget.SeekBar) {
                    val d = vlcEngine?.durationMs() ?: 0L
                    if (d > 0L) vlcEngine?.seekTo(d * s.progress / 1000L)
                }
            })
        }
        panel.addView(row)
        panel.addView(seek)
        parent.addView(panel, android.widget.FrameLayout.LayoutParams(-1, -2, android.view.Gravity.BOTTOM))
        vlcControlsView = panel
        vlcSeekBar = seek
        vlcClockLabel = clock
    }

    private fun hideVlcControls() {
        vlcControlsView?.let { (it.parent as? android.view.ViewGroup)?.removeView(it) }
        vlcControlsView = null
        vlcSeekBar = null
        vlcClockLabel = null
    }

    private fun showVlcAudioTrackDialog() {
        val tracks = vlcEngine?.audioTrackOptions() ?: emptyList()
        if (tracks.isEmpty()) {
            Toast.makeText(this, "No LibVLC audio tracks", Toast.LENGTH_SHORT).show()
            return
        }
        android.app.AlertDialog.Builder(this)
            .setTitle("Audio track")
            .setItems(tracks.map { it.second }.toTypedArray()) { _, which ->
                vlcEngine?.selectAudioTrack(tracks[which].first)
            }
            .setNegativeButton("Cancel", null)
            .show()
    }

'''
    text = text.replace(
        "    private fun showTrackSelectorDialog(trackType: Int, dialogTitle: String) {",
        vlc_controls + "    private fun showTrackSelectorDialog(trackType: Int, dialogTitle: String) {",
        1
    )
    text = text.replace(
        "    private fun showTrackSelectorDialog(trackType: Int, dialogTitle: String) {",
        "    private fun showTrackSelectorDialog(trackType: Int, dialogTitle: String) {\n        if (vlcEngine != null && trackType == C.TRACK_TYPE_AUDIO) { showVlcAudioTrackDialog(); return }",
        1
    )
    text = text.replace("        playerView.showController()", "        playerView.useController = true\n        playerView.showController()", 1)
    clock_start = text.find("val vlcClock")
    clock_anchor = "                    if (duration > 0L) {"
    clock_pos = text.find(clock_anchor, clock_start)
    if clock_start < 0 or clock_pos < 0:
        raise SystemExit("Could not find LibVLC clock duration update")
    clock_insert = '                    if (duration > 0L) {\n                        vlcSeekBar?.progress = ((active.currentTimeMs().coerceAtMost(duration) * 1000L) / duration).toInt()\n                        vlcClockLabel?.text = android.text.format.DateUtils.formatElapsedTime(active.currentTimeMs() / 1000L) + " / " + android.text.format.DateUtils.formatElapsedTime(duration / 1000L)'
    text = text[:clock_pos] + text[clock_pos:].replace(clock_anchor, clock_insert, 1)
    text = text.replace(
        "        val pos = eng.currentTimeMs()",
        "        val pos = eng.currentTimeMs()\n        hideVlcControls()\n        playerView.useController = true",
        1
    )
    text = text.replace(
        "        vlcEngine = null\n        vlcLayout?.visibility = View.GONE",
        "        vlcEngine = null\n        hideVlcControls()\n        playerView.useController = true\n        vlcLayout?.visibility = View.GONE",
        1
    )

# Preserve the local cloud proxy's raw HTTP response framing for LibVLC.
relay_source = root / "app/src/main/java/com/cineplanetex/oktv/playback/CinePlanetHeaderRelay.kt"
relay_text = relay_source.read_text(encoding="utf-8")
if "private fun pipeLoopbackHttp(" not in relay_text:
    relay_text = relay_text.replace(
        "import java.net.InetAddress\n",
        "import java.net.InetAddress\nimport java.net.InetSocketAddress\nimport java.io.BufferedInputStream\nimport java.io.BufferedOutputStream\n",
        1
    )
    old_request = "                reader.readLine() ?: return\n                var range: String? = null"
    new_request = "                val requestLine = reader.readLine() ?: return\n                val requestParts = requestLine.split(' ')\n                val requestMethod = requestParts.getOrNull(0)?.uppercase() ?: \"GET\"\n                var range: String? = null"
    if old_request not in relay_text:
        raise SystemExit("Could not locate relay request-line parser")
    relay_text = relay_text.replace(old_request, new_request, 1)
    old_conn = "                val conn = URL(target).openConnection() as HttpURLConnection"
    new_conn = """                val targetUrl = URL(target)
                if (targetUrl.protocol.equals("http", ignoreCase = true) &&
                    (targetUrl.host == "127.0.0.1" || targetUrl.host.equals("localhost", ignoreCase = true))) {
                    pipeLoopbackHttp(targetUrl, requestMethod, range, out)
                    return
                }
                val conn = targetUrl.openConnection() as HttpURLConnection"""
    if old_conn not in relay_text:
        raise SystemExit("Could not locate relay HttpURLConnection creation")
    relay_text = relay_text.replace(old_conn, new_conn, 1)
    helper = r'''    // Tunnel the in-app proxy's HTTP response bytes unchanged.
    private fun pipeLoopbackHttp(url: URL, method: String, range: String?, clientOut: OutputStream) {
        val port = if (url.port > 0) url.port else 80
        val path = (url.path.takeIf { it.isNotBlank() } ?: "/") +
            (url.query?.let { "?$it" } ?: "")
        Socket().use { upstream ->
            upstream.connect(InetSocketAddress(url.host, port), 15000)
            upstream.soTimeout = 120000
            val request = BufferedOutputStream(upstream.getOutputStream())
            fun header(line: String) {
                request.write((line + "\r\n").toByteArray(Charsets.ISO_8859_1))
            }
            header("$method $path HTTP/1.1")
            header("Host: \${url.host}:$port")
            header("Connection: close")
            header("Accept-Encoding: identity")
            for ((name, value) in upstreamHeaders) {
                if (name.isBlank() || value.isBlank()) continue
                if (name.equals("Host", true) || name.equals("Connection", true) ||
                    name.equals("Proxy-Connection", true) || name.equals("Content-Length", true) ||
                    name.equals("Transfer-Encoding", true) || name.equals("Accept-Encoding", true) ||
                    name.equals("Range", true)) continue
                header("$name: $value")
            }
            if (!range.isNullOrBlank()) header("Range: $range")
            header("")
            request.flush()
            log("loopback raw relay method=$method range=\${range ?: "none"} host=\${url.host}:$port")
            val copied = BufferedInputStream(upstream.getInputStream()).copyTo(clientOut, 64 * 1024)
            clientOut.flush()
            log("loopback raw relay complete bytes=$copied")
        }
    }

'''
    helper = helper.replace(r"\${", "${")
    anchor = "    private fun writeStatus(out: OutputStream, code: Int, msg: String) {"
    if anchor not in relay_text:
        raise SystemExit("Could not locate relay helper insertion point")
    relay_text = relay_text.replace(anchor, helper + anchor, 1)
    relay_source.write_text(relay_text, encoding="utf-8")
    print("Patched loopback relay to tunnel raw HTTP responses")
else:
    print("Loopback raw HTTP relay patch already present")

# Print relay implementation for diagnosis of DTS handoff stream truncation.
relay_source = root / "app/src/main/java/com/cineplanetex/oktv/playback/CinePlanetHeaderRelay.kt"
if relay_source.exists():
    print("=== CINEPLANET HEADER RELAY SOURCE BEGIN ===")
    for line_no, line in enumerate(relay_source.read_text(encoding="utf-8").splitlines(), 1):
        print(f"RELAY_SOURCE {line_no}: {line}")
    print("=== CINEPLANET HEADER RELAY SOURCE END ===")

# Always remove any LibVLC-only control layer when returning to ExoPlayer.
# This is deliberately independent of the optional control-creation block above:
# some upstream revisions already contain showVlcControls(), which skips that block.
stop_start = text.find("    private fun stopLibVlcHandoff(p: ExoPlayer) {")
if stop_start < 0:
    raise SystemExit("Could not locate stopLibVlcHandoff for unconditional UI cleanup")
stop_pos = text.find("        val pos = eng.currentTimeMs()", stop_start)
if stop_pos < 0:
    raise SystemExit("Could not locate VLC position capture for UI cleanup")
cleanup = """        hideVlcControls()
        playerView.useController = true
"""
if cleanup.strip() not in text[stop_pos:stop_pos+500]:
    line_end = text.find("\n", stop_pos)
    text = text[:line_end+1] + cleanup + text[line_end+1:]

# Also clear the custom VLC controls and restore the normal PlayerView when the
# activity/player is closed, so they cannot leak into the next non-DTS video.
release_start = text.find("    private fun releaseLibVlcHandoff() {")
if release_start >= 0:
    release_end = text.find("\n    }", release_start)
    block = text[release_start:release_end if release_end >= 0 else len(text)]
    if "hideVlcControls()" not in block:
        marker = "        vlcEngine = null"
        at = block.find(marker)
        if at >= 0:
            absolute = release_start + at
            text = text[:absolute] + "        hideVlcControls()\n        playerView.useController = true\n" + text[absolute:]

# A new media item starts a fresh handoff decision. Do not carry a previous
# 'prefer Exo after leaving DTS' latch into the next video.
transition_anchor = "override fun onMediaItemTransition"
transition_pos = text.find(transition_anchor)
if transition_pos >= 0:
    body_pos = text.find("{", transition_pos)
    if body_pos >= 0 and "preferExoAfterLeavingDts = false" not in text[body_pos:body_pos+300]:
        text = text[:body_pos+1] + "\n                    preferExoAfterLeavingDts = false" + text[body_pos+1:]

source.write_text(text, encoding="utf-8")
print("Patched DTS handoff: ExoPlayer stop + wait for STATE_IDLE before LibVLC opens; always clean VLC UI on return/exit")
