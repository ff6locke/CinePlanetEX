import os
from pathlib import Path

root = Path(os.environ["GRADLE_DIR"])
main = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
s = main.read_text(encoding="utf-8")

anchor = "    private fun toggleNativePlayPause() {"
idx = s.find(anchor)
if idx < 0: raise SystemExit("toggleNativePlayPause anchor not found")
helpers = """    // All native HUD and remote controls use the active playback engine.
    private fun activePositionMs(): Long = vlcEngine?.currentTimeMs() ?: (exoPlayer?.currentPosition ?: 0L).coerceAtLeast(0L)
    private fun activeDurationMs(): Long = vlcEngine?.durationMs() ?: (exoPlayer?.duration ?: 0L).coerceAtLeast(0L)
    private fun activeIsPlaying(): Boolean = vlcEngine?.isPlaying() ?: (exoPlayer?.isPlaying == true)
    private fun seekActiveTo(positionMs: Long) {
        val duration = activeDurationMs()
        val target = if (duration > 0L) positionMs.coerceIn(0L, duration) else positionMs.coerceAtLeast(0L)
        val vlc = vlcEngine
        if (vlc != null) {
            vlc.noteSeekStarted(target)
            vlc.seekTo(target)
            netLog("VLC_UI seek target=$target duration=$duration")
        } else {
            exoPlayer?.seekTo(target)
        }
    }

"""
if "private fun activePositionMs()" not in s:
    s = s[:idx] + helpers + s[idx:]

# Replace the native seek bar's Exo-only duration and seek calls.
s = s.replace("val dur = exoPlayer?.duration ?: 0L", "val dur = activeDurationMs()", 2)
s = s.replace("exoPlayer?.seekTo(target)", "seekActiveTo(target)", 1) # native seek bar occurrence only

# Replace the native HUD progress ticker's Exo-only snapshot.
s = s.replace("""                val p = exoPlayer
                if (p != null && ::nativeSeekBar.isInitialized && ::nativeTimeText.isInitialized) {
                    val dur = p.duration.coerceAtLeast(0L)
                    val pos = p.currentPosition.coerceAtLeast(0L)
""","""                if ((exoPlayer != null || vlcEngine != null) && ::nativeSeekBar.isInitialized && ::nativeTimeText.isInitialized) {
                    val dur = activeDurationMs()
                    val pos = activePositionMs()
""",1)
s = s.replace('nativePlayPauseBtn.text = if (p.isPlaying) "⏸ 暂停" else "▶ 播放"', 'nativePlayPauseBtn.text = if (activeIsPlaying()) "⏸ 暂停" else "▶ 播放"',1)

# Route remote left/right key seeking in both dispatchKeyEvent and onKeyDown.
old = """                    exoPlayer?.let { p ->
                        val target = maxOf(0L, p.currentPosition - 15000L)
                        p.seekTo(target)
                        val dur = p.duration.coerceAtLeast(0L)
"""
new = """                    run {
                        val target = maxOf(0L, activePositionMs() - 15000L)
                        seekActiveTo(target)
                        val dur = activeDurationMs()
"""
s = s.replace(old,new,1)
old = """                    exoPlayer?.let { p ->
                        val dur = if (p.duration > 0) p.duration else Long.MAX_VALUE
                        val target = minOf(dur, p.currentPosition + 15000L)
                        p.seekTo(target)
                        val clockStr = if (p.duration > 0L) "${formatMsClock(target)} / ${formatMsClock(p.duration)}" else formatMsClock(target)
"""
new = """                    run {
                        val dur = activeDurationMs().takeIf { it > 0L } ?: Long.MAX_VALUE
                        val target = minOf(dur, activePositionMs() + 15000L)
                        seekActiveTo(target)
                        val clockStr = if (dur != Long.MAX_VALUE) "${formatMsClock(target)} / ${formatMsClock(dur)}" else formatMsClock(target)
"""
s = s.replace(old,new,1)
# The second set in onKeyDown.
old = """                    exoPlayer?.let { p ->
                        val target = maxOf(0L, p.currentPosition - 15000L)
                        p.seekTo(target)
                        nativeStatusText.text = "快退 15秒 (${target / 1000}s)"
"""
new = """                    run {
                        val target = maxOf(0L, activePositionMs() - 15000L)
                        seekActiveTo(target)
                        nativeStatusText.text = "快退 15秒 (${target / 1000}s)"
"""
s = s.replace(old,new,1)
old = """                    exoPlayer?.let { p ->
                        val dur = if (p.duration > 0) p.duration else Long.MAX_VALUE
                        val target = minOf(dur, p.currentPosition + 15000L)
                        p.seekTo(target)
                        nativeStatusText.text = "快进 15秒 (${target / 1000}s)"
"""
new = """                    run {
                        val dur = activeDurationMs().takeIf { it > 0L } ?: Long.MAX_VALUE
                        val target = minOf(dur, activePositionMs() + 15000L)
                        seekActiveTo(target)
                        nativeStatusText.text = "快进 15秒 (${target / 1000}s)"
"""
s = s.replace(old,new,1)

# Route play/pause button and center key to VLC during DTS.
old = """    private fun toggleNativePlayPause() {
        val p = exoPlayer ?: return
        if (p.isPlaying) { p.pause()"""
new = """    private fun toggleNativePlayPause() {
        val vlc = vlcEngine
        if (vlc != null) {
            if (vlc.isPlaying()) { vlc.pause(); nativeStatusText.text = "已暂停 (按确认键继续)" }
            else { vlc.play(); nativeStatusText.text = hardwareStatusText() }
            showPlayerHudTemporarily(2500L)
            return
        }
        val p = exoPlayer ?: return
        if (p.isPlaying) { p.pause()"""
s = s.replace(old,new,1)

# Existing onKeyDown center and hide-HUD logic must check the active engine.
s = s.replace("topHud.visibility == View.VISIBLE && exoPlayer?.isPlaying == true", "topHud.visibility == View.VISIBLE && activeIsPlaying()",1)
old = """                    exoPlayer?.let { p ->
                        if (p.isPlaying) {
                            p.pause()
                            nativeStatusText.text = "已暂停 (按确认键继续)"
                            showPlayerHudTemporarily(10000L)
                        } else {
                            p.play()
                            nativeStatusText.text = hardwareStatusText()
                            showPlayerHudTemporarily(2000L)
                        }
                    }
"""
new = """                    val vlc = vlcEngine
                    if (vlc != null) {
                        if (vlc.isPlaying()) { vlc.pause(); nativeStatusText.text = "已暂停 (按确认键继续)" }
                        else { vlc.play(); nativeStatusText.text = hardwareStatusText() }
                        showPlayerHudTemporarily(2500L)
                    } else exoPlayer?.let { p ->
                        if (p.isPlaying) { p.pause(); nativeStatusText.text = "已暂停 (按确认键继续)"; showPlayerHudTemporarily(10000L) }
                        else { p.play(); nativeStatusText.text = hardwareStatusText(); showPlayerHudTemporarily(2000L) }
                    }
"""
s = s.replace(old,new,1)

# Never let Media3's own center spinner obscure the video while VLC reports transient buffering.
s = s.replace("playerView.setShowBuffering(androidx.media3.ui.PlayerView.SHOW_BUFFERING_WHEN_PLAYING)", "playerView.setShowBuffering(androidx.media3.ui.PlayerView.SHOW_BUFFERING_NEVER)",1)

# Remove the Media3 buffering indicator while LibVLC owns the video output.
# Hiding alone is not enough because PlayerView can update its visibility again.
spinner_anchor = "playerView.player = adapter"
if spinner_anchor in s and "removeView(exoBufferingView)" not in s:
    s = s.replace(
        spinner_anchor,
        spinner_anchor + """
        playerView.findViewById<android.view.View>(androidx.media3.ui.R.id.exo_buffering)?.let { exoBufferingView ->
            (exoBufferingView.parent as? android.view.ViewGroup)?.removeView(exoBufferingView)
        }
""",
        1
    )

# Poll VLC audio tracks briefly; LibVLC may expose them only after the stream starts.
start = s.find("    private fun showVlcAudioTrackDialog() {")
end = s.find("\n    private fun showTrackSelectorDialog", start)
if start < 0 or end < 0: raise SystemExit("VLC audio dialog function not found")
dialog = """    private fun showVlcAudioTrackDialog() {
        val engine = vlcEngine ?: return
        val deadline = android.os.SystemClock.uptimeMillis() + 6000L
        fun loadTracks() {
            if (vlcEngine !== engine) return
            val tracks = engine.audioTrackOptions()
            if (tracks.isNotEmpty()) {
                val currentId = engine.currentAudioTrackId()
                val currentIndex = tracks.indexOfFirst { it.first == currentId }
                val labels = tracks.map { it.second }
                netLog("VLC_UI audio tracks count=${tracks.size} current=$currentId ids=${tracks.joinToString { "${it.first}:${it.second}" }}")
                android.app.AlertDialog.Builder(this)
                    .setTitle("Audio track / 音轨")
                    .setSingleChoiceItems(labels.toTypedArray(), currentIndex) { dialog, which ->
                        val selected = tracks[which]
                        val wasPlaying = engine.isPlaying()
                        val beforePosition = engine.currentTimeMs()
                        dialog.dismiss()
                        netLog("VLC_UI audio switch requested id=${selected.first} name=${selected.second} wasPlaying=$wasPlaying position=$beforePosition")
                        // LibVLC's JNI track switch can block while the decoder/output is
                        // reconfigured. Never run it on Android's main/UI thread.
                        Thread({
                            val accepted = engine.selectAudioTrack(selected.first)
                            mainHandler.post {
                                if (vlcEngine !== engine) return@post
                                val actualId = engine.currentAudioTrackId()
                                netLog("VLC_UI audio switch completed id=${selected.first} accepted=$accepted actual=$actualId position=${engine.currentTimeMs()} wasPlaying=$wasPlaying")
                                if (!accepted) {
                                    Toast.makeText(this, "音轨切换失败 / Audio track switch failed", Toast.LENGTH_LONG).show()
                                } else {
                                    mainHandler.postDelayed({
                                        if (vlcEngine === engine) {
                                            netLog("VLC_UI audio switch verify requested=${selected.first} actual=${engine.currentAudioTrackId()} playing=${engine.isPlaying()}")
                                        }
                                    }, 500L)
                                }
                            }
                        }, "VLC-AudioTrack-Switch").start()
                    }
                    .setNegativeButton("Cancel", null)
                    .show()
            } else if (android.os.SystemClock.uptimeMillis() < deadline) {
                mainHandler.postDelayed({ loadTracks() }, 350L)
            } else {
                netLog("VLC_UI audio tracks unavailable after 6s; started=${engine.hasStarted()} duration=${engine.durationMs()}")
                Toast.makeText(this, "音轨尚未就绪 / Audio tracks not ready", Toast.LENGTH_SHORT).show()
            }
        }
        loadTracks()
    }
"""
s = s[:start] + dialog + s[end:]

buffering_badge_old = """                            centerSpeedText?.visibility = View.VISIBLE
                            speedHandler.removeCallbacks(speedRunnable)
"""
buffering_badge_new = """                            // Do not show the network-rate badge in the centre during LibVLC playback.
                            centerSpeedText?.visibility = if (vlcEngine != null) View.GONE else View.VISIBLE
                            speedHandler.removeCallbacks(speedRunnable)
"""
if buffering_badge_old in s:
    s = s.replace(buffering_badge_old, buffering_badge_new, 1)
else:
    raise SystemExit("Centre network-speed badge patch anchor not found")

speed_guard_old = """        override fun run() {
            val centerVis = centerSpeedText?.visibility == View.VISIBLE
"""
speed_guard_new = """        override fun run() {
            val centerVis = centerSpeedText?.visibility == View.VISIBLE
"""
if speed_guard_old in s:
    s = s.replace(speed_guard_old, speed_guard_new, 1)
else:
    raise SystemExit("Network speed runnable anchor not found")


# Add a dedicated LibVLC buffering HUD. It is driven by LibVLC's real buffering state,
# not Media3's adapter state, so it disappears as soon as VLC resumes playback.
field_anchor = "    private var vlcEngine: com.cineplanetex.oktv.playback.CinePlanetLibVlcEngine? = null\n"
if "vlcBufferingSpinner" not in s:
    if field_anchor not in s: raise SystemExit("Could not find vlcEngine field for buffering HUD")
    s = s.replace(field_anchor, field_anchor +
        "    private var vlcBufferingSpinner: android.widget.ProgressBar? = null\n" +
        "    private var vlcBufferingHudRunnable: Runnable? = null\n", 1)

ui_anchor = """        nativePlayerContainer.addView(centerSpeedText, speedLp)



        // Center Floating OSD Pill"""
ui_new = """        // Match the buffering-rate label to the spinner's exact centre position.
        speedLp.gravity = android.view.Gravity.CENTER
        speedLp.topMargin = 0
        nativePlayerContainer.addView(centerSpeedText, speedLp)
        vlcBufferingSpinner = android.widget.ProgressBar(this).apply {
            isIndeterminate = true
            visibility = View.GONE
            indeterminateTintList = android.content.res.ColorStateList.valueOf(Color.parseColor("#00E5FF"))
        }
        nativePlayerContainer.addView(
            vlcBufferingSpinner,
            FrameLayout.LayoutParams(
                (42 * resources.displayMetrics.density).toInt(),
                (42 * resources.displayMetrics.density).toInt()
            ).apply { gravity = android.view.Gravity.CENTER }
        )

        // Center Floating OSD Pill"""
if "vlcBufferingSpinner = android.widget.ProgressBar(this)" not in s:
    if ui_anchor not in s: raise SystemExit("Could not find center speed UI insertion point")
    s = s.replace(ui_anchor, ui_new, 1)

handoff_anchor = """        netLog("DTS handoff to LibVLC through existing Media3 PlayerView pos=$pos direct=$useDirect")"""
if handoff_anchor not in s:
    handoff_anchor = """        netLog("DTS handoff to LibVLC with controls hidden pos=$pos direct=$useDirect")"""
if handoff_anchor not in s:
    handoff_anchor = """        netLog("DTS handoff to libVLC pos=$pos direct=$useDirect")"""
handoff_new = """        netLog("DTS handoff to LibVLC through existing Media3 PlayerView pos=$pos direct=$useDirect")
        // Reveal the video surface only after the existing PlayerView/controls own the adapter.
        eng.revealVideoWhenReady()
        vlcBufferingHudRunnable?.let { mainHandler.removeCallbacks(it) }
        val bufferingHud = object : Runnable {
            override fun run() {
                val active = vlcEngine
                if (active == null) {
                    vlcBufferingSpinner?.visibility = View.GONE
                    centerSpeedText?.visibility = View.GONE
                    speedHandler.removeCallbacks(speedRunnable)
                    vlcBufferingHudRunnable = null
                    return
                }
                val buffering = active.isBuffering()
                vlcBufferingSpinner?.visibility = if (buffering) View.VISIBLE else View.GONE
                centerSpeedText?.visibility = if (buffering) View.VISIBLE else View.GONE
                if (buffering) {
                    if (!speedHandler.hasCallbacks(speedRunnable)) {
                        lastRxBytes = android.net.TrafficStats.getUidRxBytes(android.os.Process.myUid())
                        lastProxyUpstreamBytes = proxyUpstreamBytes.get()
                        lastRxTime = System.currentTimeMillis()
                        speedHandler.postDelayed(speedRunnable, 1000L)
                    }
                } else {
                    speedHandler.removeCallbacks(speedRunnable)
                }
                mainHandler.postDelayed(this, 250L)
            }
        }
        vlcBufferingHudRunnable = bufferingHud
        mainHandler.post(bufferingHud)"""
handoff_new = """        netLog("DTS handoff to LibVLC through existing Media3 PlayerView pos=$pos direct=$useDirect")
        // Reveal the video surface only after the existing PlayerView/controls own the adapter.
        eng.revealVideoWhenReady()
        vlcBufferingHudRunnable?.let { mainHandler.removeCallbacks(it) }
        val bufferingHud = object : Runnable {
            override fun run() {
                val active = vlcEngine
                if (active == null) {
                    vlcBufferingSpinner?.visibility = View.GONE
                    centerSpeedText?.visibility = View.GONE
                    speedHandler.removeCallbacks(speedRunnable)
                    vlcBufferingHudRunnable = null
                    return
                }
                val buffering = active.isBuffering()
                vlcBufferingSpinner?.visibility = if (buffering) View.VISIBLE else View.GONE
                centerSpeedText?.visibility = if (buffering) View.VISIBLE else View.GONE
                if (buffering) {
                    if (!speedHandler.hasCallbacks(speedRunnable)) {
                        lastRxBytes = android.net.TrafficStats.getUidRxBytes(android.os.Process.myUid())
                        lastProxyUpstreamBytes = proxyUpstreamBytes.get()
                        lastRxTime = System.currentTimeMillis()
                        speedHandler.postDelayed(speedRunnable, 1000L)
                    }
                } else {
                    speedHandler.removeCallbacks(speedRunnable)
                }
                mainHandler.postDelayed(this, 250L)
            }
        }
        vlcBufferingHudRunnable = bufferingHud
        mainHandler.post(bufferingHud)
        Toast.makeText(this, "DTS 使用 VLC 播放", Toast.LENGTH_SHORT).show()"""
if "val bufferingHud = object : Runnable" not in s:
    if handoff_anchor not in s: raise SystemExit("Could not find LibVLC handoff HUD insertion point")
    s = s.replace(handoff_anchor, handoff_new, 1)

stop_anchor = """        val pos = eng.currentTimeMs()
        hideVlcControls()"""
stop_new = """        val pos = eng.currentTimeMs()
        vlcBufferingHudRunnable?.let { mainHandler.removeCallbacks(it) }
        vlcBufferingHudRunnable = null
        vlcBufferingSpinner?.visibility = View.GONE
        centerSpeedText?.visibility = View.GONE
        speedHandler.removeCallbacks(speedRunnable)
        hideVlcControls()"""
if "vlcBufferingHudRunnable = null" not in s:
    if stop_anchor not in s: raise SystemExit("Could not find LibVLC stop path for buffering HUD cleanup")
    s = s.replace(stop_anchor, stop_new, 1)


# The custom HUD auto-hide must follow the active VLC adapter as ExoPlayer is paused
# during DTS handoff. Otherwise the overlay stays until a key/back event.
s = s.replace(
    "        if (exoPlayer?.isPlaying == true):\n            mainHandler.postDelayed(hideHudRunnable, autoHideMs)",
    "        if (activeIsPlaying()):\n            mainHandler.postDelayed(hideHudRunnable, autoHideMs)"
)
# Kotlin source uses braces, not Python condition syntax.
s = s.replace(
    "        if (exoPlayer?.isPlaying == true) {\n            mainHandler.postDelayed(hideHudRunnable, autoHideMs)\n        }",
    "        if (activeIsPlaying()) {\n            mainHandler.postDelayed(hideHudRunnable, autoHideMs)\n        }"
)

# Keep the existing HUD auto-hide working after ExoPlayer has handed playback to VLC.
s = s.replace(
    """            if (exoPlayer?.isPlaying == true) {
                topHud.visibility = View.GONE""",
    """            if (activeIsPlaying() || vlcEngine != null) {
                topHud.visibility = View.GONE"""
)
s = s.replace(
    """        if (exoPlayer?.isPlaying == true) {
            mainHandler.postDelayed(hideHudRunnable, autoHideMs)
        }""",
    """        if (activeIsPlaying() || vlcEngine != null) {
            mainHandler.postDelayed(hideHudRunnable, autoHideMs)
        }"""
)


# Final guard: older replacement anchors above do not match every MainActivity variant.
# During DTS playback the native overlay must never send pause/fast-forward to the
# suspended ExoPlayer instance.
toggle_old = """    private fun toggleNativePlayPause() {
        val p = exoPlayer ?: return
"""
toggle_new = """    private fun toggleNativePlayPause() {
        val vlc = vlcEngine
        if (vlc != null) {
            if (vlc.isPlaying()) {
                vlc.pause()
                nativeStatusText.text = "已暂停 (按确认键继续)"
                flashCenterOsd("⏸ 已暂停", 2500L)
            } else {
                vlc.play()
                nativeStatusText.text = hardwareStatusText()
                flashCenterOsd("▶ 继续播放", 1200L)
            }
            showPlayerHudTemporarily(2500L)
            return
        }
        val p = exoPlayer ?: return
"""
if toggle_old in s:
    s = s.replace(toggle_old, toggle_new, 1)
elif toggle_new not in s:
    raise SystemExit("Could not patch native play/pause to use active LibVLC engine")

right_old = """                    exoPlayer?.let { p ->
                        val dur = if (p.duration > 0L) p.duration else Long.MAX_VALUE
                        val target = minOf(dur, p.currentPosition + 15000L)
                        p.seekTo(target)
                        val clockStr = if (p.duration > 0L) "${formatMsClock(target)} / ${formatMsClock(p.duration)}" else formatMsClock(target)
"""
right_new = """                    run {
                        val dur = activeDurationMs().takeIf { it > 0L } ?: Long.MAX_VALUE
                        val target = minOf(dur, activePositionMs() + 15000L)
                        seekActiveTo(target)
                        val clockStr = if (dur != Long.MAX_VALUE) "${formatMsClock(target)} / ${formatMsClock(dur)}" else formatMsClock(target)
"""
if right_old in s:
    s = s.replace(right_old, right_new, 1)
elif right_new not in s:
    raise SystemExit("Could not patch native fast-forward to use active LibVLC engine")


# Persist the actual LibVLC audio choice in the native VOD history record.
# Store the human-readable codec/channel label, never LibVLC's transient track ID.
history_anchor = "    private fun recordWatchHistory(key: String, url: String, title: String, headersJson: String?, pos: Long, dur: Long) {"
history_helper = """    private fun updateWatchHistoryAudioTrack(trackLabel: String) {
        val key = currentVideoKey
        if (key.isBlank() || trackLabel.isBlank()) return
        try {
            val prefs = getSharedPreferences("playback_history", MODE_PRIVATE)
            val arr = org.json.JSONArray(prefs.getString("items", "[]") ?: "[]")
            var updated = false
            for (i in 0 until arr.length()) {
                val obj = arr.optJSONObject(i) ?: continue
                if (obj.optString("key") == key) {
                    obj.put("audioTrack", trackLabel)
                    obj.put("audioTrackUpdatedAt", System.currentTimeMillis())
                    updated = true
                    break
                }
            }
            if (updated) prefs.edit().putString("items", arr.toString()).apply()
            netLog("HISTORY audio track saved key=$key track=$trackLabel updated=$updated")
        } catch (t: Throwable) {
            netLog("HISTORY audio track save failed: ${t.javaClass.simpleName}: ${t.message}")
        }
    }

"""
if "private fun updateWatchHistoryAudioTrack(" not in s:
    if history_anchor not in s: raise SystemExit("Could not find watch-history writer for audio-track persistence")
    s = s.replace(history_anchor, history_helper + history_anchor, 1)

# Preserve the previous track label when the same video is recorded again.
entry_anchor = """            val newArr = org.json.JSONArray()
            val entry = org.json.JSONObject().apply {
                put("key", key)
"""
entry_new = """            val newArr = org.json.JSONArray()
            var previousAudioTrack = ""
            for (i in 0 until arr.length()) {
                val old = arr.optJSONObject(i) ?: continue
                if (old.optString("key") == key) {
                    previousAudioTrack = old.optString("audioTrack")
                    break
                }
            }
            val entry = org.json.JSONObject().apply {
                put("key", key)
                if (previousAudioTrack.isNotBlank()) put("audioTrack", previousAudioTrack)
"""
if entry_anchor in s:
    s = s.replace(entry_anchor, entry_new, 1)
elif "var previousAudioTrack = \"\"" not in s:
    raise SystemExit("Could not preserve prior audio track when updating history")

# Save the selected codec/channel label as soon as the user chooses a VLC track.
selection_anchor = """                        val accepted = engine.selectAudioTrack(selected.first)
                        netLog("VLC_UI selected audio track id=${selected.first} name=${selected.second} accepted=$accepted")
                        if (accepted) {
"""
selection_new = """                        val accepted = engine.selectAudioTrack(selected.first)
                        netLog("VLC_UI selected audio track id=${selected.first} name=${selected.second} accepted=$accepted")
                        if (accepted) {
                            updateWatchHistoryAudioTrack(selected.second)
"""
if selection_anchor in s:
    s = s.replace(selection_anchor, selection_new, 1)
elif "updateWatchHistoryAudioTrack(selected.second)" not in s:
    raise SystemExit("Could not find LibVLC audio selection callback")

# ExoPlayer's audio-track picker is the path that initially selects DTS.
# Persist the selected Exo track here before onTracksChanged hands playback to LibVLC.
exo_anchor = """                labels.add(if (supported) desc else "$desc (不支持)")
                actions.add {
                    player.trackSelectionParameters = player.trackSelectionParameters
"""
exo_new = """                labels.add(if (supported) desc else "$desc (不支持)")
                actions.add {
                    if (trackType == C.TRACK_TYPE_AUDIO) {
                        val historyAudioLabel = desc.removeSuffix(selectedMark).trim()
                        updateWatchHistoryAudioTrack(historyAudioLabel)
                        netLog("HISTORY Exo audio track selected key=$currentVideoKey track=$historyAudioLabel")
                    }
                    player.trackSelectionParameters = player.trackSelectionParameters
"""
if exo_anchor in s:
    s = s.replace(exo_anchor, exo_new, 1)
elif "HISTORY Exo audio track selected key=" not in s:
    raise SystemExit("Could not locate ExoPlayer audio selection callback for history persistence")

# Add the stored audio label to the History cards in the WebView UI.
assets = root / "app/src/main/assets/index.html"
if assets.exists():
    html = assets.read_text(encoding="utf-8")
    old_line = '        const durText = dur > 0 ? ` / ${formatHistoryTime(dur)}` : "";'
    new_line = old_line + """
        const audioTrackText = String(item.audioTrack || "").trim();
        const audioTrackHtml = audioTrackText ? `<div style="font-size:12px;color:#fbbf24;margin-top:4px;">音轨 / Audio: ${audioTrackText.replace(/</g, "&lt;").replace(/>/g, "&gt;")}</div>` : "";"""
    if "const audioTrackHtml = audioTrackText" not in html:
        if old_line not in html: raise SystemExit("Could not find history card duration label insertion point")
        html = html.replace(old_line, new_line, 1)
    old_card = '${posText}${durText}</div>'
    new_card = '${posText}${durText}${audioTrackHtml}</div>'
    if new_card not in html:
        if old_card not in html: raise SystemExit("Could not find history card progress text")
        html = html.replace(old_card, new_card, 1)
    assets.write_text(html, encoding="utf-8")
else:
    raise SystemExit("Could not find app assets/index.html for history display update")


# Also persist the currently active DTS track when it becomes selected automatically.
# This covers streams whose default audio track is DTS and therefore never invoke
# the ExoPlayer track-picker callback.
handoff_anchor = """    private fun handoffForDts(p: ExoPlayer) {
        try {
"""
handoff_new = """    private fun handoffForDts(p: ExoPlayer) {
        try {
            if (isDtsSelected(p)) {
                var historyDtsLabel = ""
                for (group in p.currentTracks.groups) {
                    if (group.type != C.TRACK_TYPE_AUDIO) continue
                    for (i in 0 until group.length) {
                        if (!group.isTrackSelected(i)) continue
                        val fmt = group.getTrackFormat(i)
                        val mime = fmt.sampleMimeType ?: ""
                        if (!mime.startsWith("audio/vnd.dts")) continue
                        val codec = if (mime == "audio/vnd.dts.hd") "DTS-HD" else "DTS"
                        val layout = when (fmt.channelCount) {
                            1 -> "单声道"
                            2 -> "立体声"
                            6 -> "5.1"
                            8 -> "7.1"
                            else -> if (fmt.channelCount > 0) fmt.channelCount.toString() + "ch" else ""
                        }
                        val language = when ((fmt.language ?: "").lowercase()) {
                            "zh", "zho", "chi" -> "中文"
                            "en", "eng" -> "英语"
                            "ja", "jpn" -> "日语"
                            "ko", "kor" -> "韩语"
                            else -> ""
                        }
                        historyDtsLabel = listOf(language, codec, layout)
                            .filter { it.isNotBlank() }.joinToString(" · ")
                        break
                    }
                    if (historyDtsLabel.isNotBlank()) break
                }
                if (historyDtsLabel.isNotBlank()) {
                    updateWatchHistoryAudioTrack(historyDtsLabel)
                    netLog("HISTORY active DTS track saved: " + historyDtsLabel + " key=" + currentVideoKey)
                }
            }
"""
if "HISTORY active DTS track saved:" not in s:
    if handoff_anchor not in s: raise SystemExit("Could not locate DTS handoff for automatic history persistence")
    s = s.replace(handoff_anchor, handoff_new, 1)


engine = root / "app/src/main/java/com/cineplanetex/oktv/playback/CinePlanetLibVlcEngine.kt"
e = engine.read_text(encoding="utf-8")
field = "    @Volatile private var seekGraceUntilMs = 0L\n"
if "var onAudioTrackChanged:" not in e:
    if field not in e: raise SystemExit("Could not find LibVLC engine state fields")
    e = e.replace(field, field + "    @Volatile var onAudioTrackChanged: ((String) -> Unit)? = null\n", 1)
method_anchor = "    fun currentAudioTrackId(): Int = if (released) -1 else runCatching { mediaPlayer.audioTrack }.getOrDefault(-1)\n"
method = """    fun currentAudioTrackLabel(): String {
        if (released) return ""
        val id = currentAudioTrackId()
        if (id < 0) return ""
        return audioTrackOptions().firstOrNull { it.first == id }?.second.orEmpty()
    }
    private fun reportCurrentAudioTrack() {
        val label = currentAudioTrackLabel()
        if (label.isNotBlank()) onAudioTrackChanged?.invoke(label)
    }
"""
if "fun currentAudioTrackLabel()" not in e:
    if method_anchor not in e: raise SystemExit("Could not find LibVLC current track method")
    e = e.replace(method_anchor, method + method_anchor, 1)
select_anchor = """        android.util.Log.i("CinePlanetVLC", "VLC_AUDIO_SELECT id=$trackId before=$before accepted=$accepted after=$after")
        return accepted
"""
select_new = """        android.util.Log.i("CinePlanetVLC", "VLC_AUDIO_SELECT id=$trackId before=$before accepted=$accepted after=$after")
        if (accepted) reportCurrentAudioTrack()
        return accepted
"""
if select_anchor in e:
    e = e.replace(select_anchor, select_new, 1)
elif "if (accepted) reportCurrentAudioTrack()" not in e:
    raise SystemExit("Could not patch LibVLC explicit track selection callback")
engine.write_text(e, encoding="utf-8")

vlc_assign = "        vlcEngine = eng\n"
callback = """        vlcEngine = eng
        eng.onAudioTrackChanged = { label ->
            runOnUiThread {
                if (vlcEngine === eng && label.isNotBlank()) {
                    updateWatchHistoryAudioTrack(label)
                    netLog("HISTORY LibVLC -> Exo history key=$currentVideoKey track=$label")
                }
            }
        }
        val historyTrackPoll = object : Runnable {
            var attempts = 0
            override fun run() {
                if (vlcEngine !== eng || attempts >= 12) return
                attempts++
                val label = eng.currentAudioTrackLabel()
                if (label.isNotBlank()) {
                    updateWatchHistoryAudioTrack(label)
                    netLog("HISTORY LibVLC active track key=$currentVideoKey track=$label attempt=$attempts")
                } else {
                    mainHandler.postDelayed(this, 500L)
                }
            }
        }
        mainHandler.postDelayed(historyTrackPoll, 500L)
"""
if "HISTORY LibVLC -> Exo history" not in s:
    if vlc_assign not in s: raise SystemExit("Could not find LibVLC engine assignment in MainActivity")
    s = s.replace(vlc_assign, callback, 1)

start = s.find("    private fun updateWatchHistoryAudioTrack(trackLabel: String) {")
end = s.find("    private fun recordWatchHistory(", start)
if start < 0 or end < 0: raise SystemExit("Could not locate audio history updater")
upsert = """    private fun updateWatchHistoryAudioTrack(trackLabel: String) {
        val key = currentVideoKey
        if (key.isBlank() || trackLabel.isBlank() || currentPlayIsLive) return
        try {
            val prefs = getSharedPreferences("playback_history", MODE_PRIVATE)
            val arr = org.json.JSONArray(prefs.getString("items", "[]") ?: "[]")
            var updated = false
            for (i in 0 until arr.length()) {
                val obj = arr.optJSONObject(i) ?: continue
                if (obj.optString("key") == key) {
                    obj.put("audioTrack", trackLabel)
                    obj.put("audioTrackUpdatedAt", System.currentTimeMillis())
                    updated = true
                    break
                }
            }
            if (!updated && lastPlayUrl.isNotBlank()) {
                val entry = org.json.JSONObject().apply {
                    put("key", key)
                    put("title", key)
                    put("url", lastPlayUrl)
                    put("source", historySource)
                    put("site", historySite)
                    put("headers", lastPlayHeaders)
                    put("pos", activePositionMs())
                    put("dur", activeDurationMs())
                    put("ts", System.currentTimeMillis())
                    put("audioTrack", trackLabel)
                    put("audioTrackUpdatedAt", System.currentTimeMillis())
                }
                val rebuilt = org.json.JSONArray().put(entry)
                for (i in 0 until arr.length()) {
                    val obj = arr.optJSONObject(i) ?: continue
                    if (obj.optString("key") != key && rebuilt.length() < 50) rebuilt.put(obj)
                }
                prefs.edit().putString("items", rebuilt.toString()).apply()
                updated = true
            } else if (updated) {
                prefs.edit().putString("items", arr.toString()).apply()
            }
            netLog("HISTORY audio track upsert key=$key track=$trackLabel updated=$updated")
        } catch (t: Throwable) {
            netLog("HISTORY audio track save failed: " + t.javaClass.simpleName + ": " + t.message)
        }
    }

"""
s=s[:start]+upsert+s[end:]


# Use the ExoPlayer-selected DTS metadata as a fallback identity for the LibVLC
# session. LibVLC track IDs can be transient/unavailable immediately after Playing.
if "private var activeDtsHistoryLabel" not in s:
    anchor = "    private var preferExoAfterLeavingDts = false\n"
    if anchor not in s: raise SystemExit("Could not find DTS history fallback field anchor")
    s = s.replace(anchor, anchor + "    private var activeDtsHistoryLabel = \"\"\n", 1)
dts_save = """                if (historyDtsLabel.isNotBlank()) {
                    updateWatchHistoryAudioTrack(historyDtsLabel)
"""
dts_save_new = """                if (historyDtsLabel.isNotBlank()) {
                    activeDtsHistoryLabel = historyDtsLabel
                    updateWatchHistoryAudioTrack(historyDtsLabel)
"""
if dts_save in s:
    s = s.replace(dts_save, dts_save_new, 1)
elif "activeDtsHistoryLabel = historyDtsLabel" not in s:
    raise SystemExit("Could not add active DTS history label at handoff")

# Supply the selected Exo DTS label to the new LibVLC engine before its track
# discovery begins. This is the reliable fallback when LibVLC reports track id -1.
vlc_assign_anchor = """        vlcEngine = eng
        eng.onAudioTrackChanged = { label ->
"""
vlc_assign_new = """        vlcEngine = eng
        eng.fallbackAudioTrackLabel = activeDtsHistoryLabel
        eng.onAudioTrackChanged = { label ->
"""
if vlc_assign_anchor in s:
    s = s.replace(vlc_assign_anchor, vlc_assign_new, 1)
elif "eng.fallbackAudioTrackLabel = activeDtsHistoryLabel" not in s:
    raise SystemExit("Could not connect DTS fallback label to LibVLC engine")

engine = root / "app/src/main/java/com/cineplanetex/oktv/playback/CinePlanetLibVlcEngine.kt"
e = engine.read_text(encoding="utf-8")
if "var fallbackAudioTrackLabel:" not in e:
    field_anchor = "    @Volatile var onAudioTrackChanged: ((String) -> Unit)? = null\n"
    if field_anchor not in e: raise SystemExit("Could not find LibVLC audio callback field")
    e = e.replace(field_anchor, field_anchor + "    @Volatile var fallbackAudioTrackLabel: String = \"\"\n", 1)
old_label = """        return audioTrackOptions().firstOrNull { it.first == id }?.second.orEmpty()
"""
new_label = """        val actual = audioTrackOptions().firstOrNull { it.first == id }?.second.orEmpty()
        return if (actual.contains("DTS", ignoreCase = true)) actual
            else fallbackAudioTrackLabel.ifBlank { actual }
"""
if old_label in e:
    e = e.replace(old_label, new_label, 1)
elif "fallbackAudioTrackLabel.ifBlank { actual }" not in e:
    raise SystemExit("Could not add fallback to LibVLC current track label")
engine.write_text(e, encoding="utf-8")

# Persist synchronously and verify the value read back, so a later history refresh
# cannot race an asynchronous preference write.
s = s.replace(
    'prefs.edit().putString("items", rebuilt.toString()).apply()',
    'prefs.edit().putString("items", rebuilt.toString()).commit()',
    1
)
s = s.replace(
    'prefs.edit().putString("items", arr.toString()).apply()',
    'prefs.edit().putString("items", arr.toString()).commit()',
    1
)



# Store DTS selection in its own durable field. Generic Exo/LibVLC track callbacks
# can update audioTrack later; they must never erase the fact that DTS was active.
if "private fun saveDtsWatchHistoryTrack(" not in s:
    dts_helper = """    private fun saveDtsWatchHistoryTrack(trackLabel: String) {
        val key = currentVideoKey
        if (key.isBlank() || trackLabel.isBlank() || currentPlayIsLive) return
        try {
            val prefs = getSharedPreferences("playback_history", MODE_PRIVATE)
            val arr = org.json.JSONArray(prefs.getString("items", "[]") ?: "[]")
            var found = false
            for (i in 0 until arr.length()) {
                val obj = arr.optJSONObject(i) ?: continue
                if (obj.optString("key") == key) {
                    obj.put("dtsAudioTrack", trackLabel)
                    obj.put("audioTrack", trackLabel)
                    obj.put("audioTrackUpdatedAt", System.currentTimeMillis())
                    found = true
                    break
                }
            }
            if (!found && lastPlayUrl.isNotBlank()) {
                val entry = org.json.JSONObject().apply {
                    put("key", key)
                    put("title", key)
                    put("url", lastPlayUrl)
                    put("source", historySource)
                    put("site", historySite)
                    put("headers", lastPlayHeaders)
                    put("pos", activePositionMs())
                    put("dur", activeDurationMs())
                    put("ts", System.currentTimeMillis())
                    put("dtsAudioTrack", trackLabel)
                    put("audioTrack", trackLabel)
                    put("audioTrackUpdatedAt", System.currentTimeMillis())
                }
                val next = org.json.JSONArray().put(entry)
                for (i in 0 until arr.length()) {
                    val obj = arr.optJSONObject(i) ?: continue
                    if (obj.optString("key") != key && next.length() < 50) next.put(obj)
                }
                prefs.edit().putString("items", next.toString()).commit()
                netLog("HISTORY DTS record created key=$key track=$trackLabel")
                return
            }
            prefs.edit().putString("items", arr.toString()).commit()
            netLog("HISTORY DTS field saved key=$key track=$trackLabel found=$found")
        } catch (t: Throwable) {
            netLog("HISTORY DTS save failed: " + t.javaClass.simpleName + ": " + t.message)
        }
    }

"""
    anchor = "    private fun recordWatchHistory(key: String, url: String, title: String, headersJson: String?, pos: Long, dur: Long) {"
    if anchor not in s: raise SystemExit("DTS history helper insertion anchor missing")
    s = s.replace(anchor, dts_helper + anchor, 1)

# Preserve dtsAudioTrack when recordWatchHistory rebuilds an existing entry.
if 'put("dtsAudioTrack", previousDtsAudioTrack)' not in s:
    old = """            var previousAudioTrack = ""
            for (i in 0 until arr.length()) {
                val old = arr.optJSONObject(i) ?: continue
                if (old.optString("key") == key) {
                    previousAudioTrack = old.optString("audioTrack")
                    break
                }
            }
"""
    new = """            var previousAudioTrack = ""
            var previousDtsAudioTrack = ""
            for (i in 0 until arr.length()) {
                val old = arr.optJSONObject(i) ?: continue
                if (old.optString("key") == key) {
                    previousAudioTrack = old.optString("audioTrack")
                    previousDtsAudioTrack = old.optString("dtsAudioTrack")
                    break
                }
            }
"""
    if old in s:
        s = s.replace(old, new, 1)
        s = s.replace('if (previousAudioTrack.isNotBlank()) put("audioTrack", previousAudioTrack)',
                      'if (previousAudioTrack.isNotBlank()) put("audioTrack", previousAudioTrack)\n                if (previousDtsAudioTrack.isNotBlank()) put("dtsAudioTrack", previousDtsAudioTrack)', 1)
    else:
        raise SystemExit("Could not patch recordWatchHistory to preserve DTS field")

# Save the DTS-specific field at the exact moment selected DTS metadata is available.
needle = "                    activeDtsHistoryLabel = historyDtsLabel\n                    updateWatchHistoryAudioTrack(historyDtsLabel)"
if "saveDtsWatchHistoryTrack(historyDtsLabel)" not in s:
    if needle not in s: raise SystemExit("DTS handoff save point missing")
    s = s.replace(needle, needle + "\n                    saveDtsWatchHistoryTrack(historyDtsLabel)", 1)

# Save from the explicit Exo audio-picker action as well, before Exo restarts.
needle = """                        updateWatchHistoryAudioTrack(historyAudioLabel)
                        netLog("HISTORY Exo audio track selected key=$currentVideoKey track=$historyAudioLabel")
"""
replacement = """                        updateWatchHistoryAudioTrack(historyAudioLabel)
                        if ((fmt.sampleMimeType ?: "").startsWith("audio/vnd.dts")) {
                            activeDtsHistoryLabel = historyAudioLabel
                            saveDtsWatchHistoryTrack(historyAudioLabel)
                        }
                        netLog("HISTORY Exo audio track selected key=$currentVideoKey track=$historyAudioLabel")
"""
if "saveDtsWatchHistoryTrack(historyAudioLabel)" not in s:
    if needle not in s: raise SystemExit("Exo audio-picker save point missing")
    s = s.replace(needle, replacement, 1)

# History cards prefer the dedicated DTS field, even if another callback later
# changes the generic audioTrack field.
if "const dtsAudioTrackText = String(item.dtsAudioTrack ||" not in html:
    needle = '        const audioTrackText = String(item.audioTrack || "").trim();'
    replacement = '        const dtsAudioTrackText = String(item.dtsAudioTrack || "").trim();\n        const audioTrackText = dtsAudioTrackText || String(item.audioTrack || "").trim();'
    if needle not in html: raise SystemExit("History audio label display line missing")
    html = html.replace(needle, replacement, 1)
    assets.write_text(html, encoding="utf-8")

# Keep the app's custom FongMi/OKTV HUD as the only control layer.
# PlayerView.useController remains false; do not show a second Media3 controller.
s = s.replace('        Toast.makeText(this, "DTS 使用 VLC 播放", Toast.LENGTH_SHORT).show()\\n', '')
s = s.replace('        Toast.makeText(this, "DTS 使用 VLC 播放", Toast.LENGTH_SHORT).show()\n', '')

main.write_text(s, encoding="utf-8")
print("Routed native seek/remote/play controls to active engine, disabled VLC center spinner, and added delayed audio-track discovery.")


# Keep VOD resume/history position synchronized while LibVLC owns DTS playback.
# The existing save routine used only ExoPlayer.currentPosition, which is frozen
# at the handoff position after ExoPlayer is stopped.
if "private var lastVlcHistoryPositionSaveAtMs" not in s:
    marker = "    private var currentVideoKey: String = \"\""
    if marker not in s:
        raise SystemExit("History position field anchor not found")
    s = s.replace(marker, marker + "\n    private var lastVlcHistoryPositionSaveAtMs: Long = 0L", 1)

start = s.find("    private fun saveCurrentPlaybackPosition() {")
end = s.find("\n    private var isUserSeeking", start)
if start < 0 or end < 0:
    raise SystemExit("saveCurrentPlaybackPosition function anchors not found")
replacement = """    private fun saveCurrentPlaybackPosition() {
        val key = currentVideoKey
        if (key.isBlank() || currentPlayIsLive) return
        // During DTS handoff ExoPlayer is deliberately stopped. Read progress
        // from LibVLC instead of its stale pre-handoff position.
        val vlc = vlcEngine
        val pos = (vlc?.currentTimeMs() ?: exoPlayer?.currentPosition ?: 0L).coerceAtLeast(0L)
        val dur = (vlc?.durationMs() ?: exoPlayer?.duration ?: 0L).coerceAtLeast(0L)
        if (pos > 5000L && (dur <= 0L || pos < dur - 10000L)) {
            val prefs = getSharedPreferences("playback_pos", MODE_PRIVATE)
            prefs.edit().putLong(key, pos).commit()
            try {
                val hPrefs = getSharedPreferences("playback_history", MODE_PRIVATE)
                val arr = org.json.JSONArray(hPrefs.getString("items", "[]") ?: "[]")
                var found = false
                for (i in 0 until arr.length()) {
                    val obj = arr.optJSONObject(i) ?: continue
                    if (obj.optString("key") == key) {
                        obj.put("pos", pos)
                        if (dur > 0L) obj.put("dur", dur)
                        obj.put("ts", System.currentTimeMillis())
                        found = true
                        break
                    }
                }
                if (found) hPrefs.edit().putString("items", arr.toString()).commit()
                netLog("HISTORY position saved engine=" + (if (vlc != null) "LibVLC" else "ExoPlayer") + " key=$key pos=$pos dur=$dur found=$found")
            } catch (t: Throwable) {
                netLog("HISTORY position save failed: " + t.javaClass.simpleName + ": " + t.message)
            }
        } else if (dur > 0L && pos >= dur - 10000L) {
            getSharedPreferences("playback_pos", MODE_PRIVATE).edit().remove(key).commit()
        }
    }
"""
s = s[:start] + replacement + s[end:]

# The existing UI ticker runs every 500 ms; persist LibVLC progress every 1 second.
ticker_anchor = """                    val pos = activePositionMs()
                    if (dur > 0L && !isUserSeeking) {"""
ticker_replacement = """                    val pos = activePositionMs()
                    if (vlcEngine != null && android.os.SystemClock.uptimeMillis() - lastVlcHistoryPositionSaveAtMs >= 1000L) {
                        lastVlcHistoryPositionSaveAtMs = android.os.SystemClock.uptimeMillis()
                        saveCurrentPlaybackPosition()
                    }
                    if (dur > 0L && !isUserSeeking) {"""
if "lastVlcHistoryPositionSaveAtMs >= 5000L" not in s:
    if ticker_anchor not in s:
        raise SystemExit("Progress ticker history-save anchor not found")
    s = s.replace(ticker_anchor, ticker_replacement, 1)

print("Patched VOD history/resume progress to persist active LibVLC position and duration every 1 second")

# Write MainActivity after all history-progress modifications above.
main.write_text(s, encoding="utf-8")
