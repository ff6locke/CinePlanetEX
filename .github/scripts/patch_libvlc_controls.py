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
                    .setTitle("Audio track")
                    .setSingleChoiceItems(labels.toTypedArray(), currentIndex) { dialog, which ->
                        val selected = tracks[which]
                        val accepted = engine.selectAudioTrack(selected.first)
                        netLog("VLC_UI selected audio track id=${selected.first} name=${selected.second} accepted=$accepted")
                        if (accepted) {
                            Toast.makeText(this, "Audio track selected", Toast.LENGTH_SHORT).show()
                            dialog.dismiss()
                        } else {
                            Toast.makeText(this, "LibVLC could not switch this audio track", Toast.LENGTH_LONG).show()
                        }
                    }
                    .setNegativeButton("Cancel", null)
                    .show()
            } else if (android.os.SystemClock.uptimeMillis() < deadline) {
                mainHandler.postDelayed({ loadTracks() }, 350L)
            } else {
                netLog("VLC_UI audio tracks unavailable after 6s; started=${engine.hasStarted()} duration=${engine.durationMs()}")
                Toast.makeText(this, "LibVLC audio tracks are not ready yet", Toast.LENGTH_SHORT).show()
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
            // LibVLC playback must never display the centre network-rate badge.
            if (vlcEngine != null) centerSpeedText?.visibility = View.GONE
            val centerVis = centerSpeedText?.visibility == View.VISIBLE
"""
if speed_guard_old in s:
    s = s.replace(speed_guard_old, speed_guard_new, 1)
else:
    raise SystemExit("Network speed runnable anchor not found")

main.write_text(s, encoding="utf-8")
print("Routed native seek/remote/play controls to active engine, disabled VLC center spinner, and added delayed audio-track discovery.")
