import os
import re
from pathlib import Path

root = Path(os.environ["PROJECT_ROOT"])
source = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
text = source.read_text(encoding="utf-8")

start_marker = "        // pause() alone leaves ExoPlayer's audio renderer/AudioTrack allocated."
end_marker = "\n    private fun resumeExoAfterVlcFailure"
start = text.find(start_marker)
end = text.find(end_marker, start + 1)
if start < 0 or end < 0:
    raise SystemExit("Could not locate the original DTS handoff method; refusing to patch.")

replacement = """        // ExoPlayer.stop() is asynchronous. Wait for STATE_IDLE before VLC creates
        // its AudioTrack and video surface, avoiding overlap between the two engines.
        var handoffStarted = false
        var stopListener: Player.Listener? = null
        fun continueAfterStop() {
            if (handoffStarted) return
            handoffStarted = true
            stopListener?.let { p.removeListener(it) }
            netLog("DTS handoff: ExoPlayer reached IDLE; renderers released pos=$pos")
            continueLibVlcHandoff(p, pos, proxyLink)
        }
        stopListener = object : Player.Listener {
            override fun onPlaybackStateChanged(playbackState: Int) {
                if (playbackState == Player.STATE_IDLE) continueAfterStop()
            }
        }
        p.addListener(stopListener!!)
        p.pause()
        p.stop()
        if (p.playbackState == Player.STATE_IDLE) continueAfterStop()
    }

    private fun continueLibVlcHandoff(p: ExoPlayer, pos: Long, proxyLink: Boolean) {
        if (proxyLink && cloudSourceJson.isNotBlank() && lastCloudDirectUrl.isBlank()) {
            crumb("1a resolve cloud direct link")
            ioExecutor.execute {
                val direct = try { resolveCloudForSpiderInternal(cloudSourceFlag, cloudSourceJson) } catch (_: Throwable) { "" }
                runOnUiThread {
                    vlcStarting = false
                    try {
                        openLibVlcAt(pos, direct.isNotBlank())
                    } catch (t: Throwable) {
                        netLog("DTS VLC open failed: ${t.javaClass.simpleName}: ${t.message}")
                        resumeExoAfterVlcFailure(p, pos)
                    }
                }
            }
        } else {
            vlcStarting = false
            try {
                openLibVlcAt(pos, lastCloudDirectUrl.isNotBlank())
            } catch (t: Throwable) {
                netLog("DTS VLC open failed: ${t.javaClass.simpleName}: ${t.message}")
                resumeExoAfterVlcFailure(p, pos)
            }
        }
    }
"""
text = text[:start] + replacement + text[end:]

pattern = re.compile(
    r'                    // A DTS track chosen mid-playback.*?'
    r'                    }\n(?=                    Toast\.makeText\(this, "已选择:)',
    re.S,
)
text, count = pattern.subn(
    "                    // DTS handoff is handled by onTracksChanged. Do not restart ExoPlayer here:\n"
    "                    // restarting races renderer shutdown against LibVLC startup.\n",
    text,
    count=1,
)
if count != 1:
    raise SystemExit("Could not locate the DTS track restart block; refusing to patch.")


# Recover stale handoff state without permanently disabling embedded LibVLC.
# A previous interrupted attempt must not make all future DTS selections skip VLC.
# Recover stale handoff state without permanently disabling embedded LibVLC.
# Match the startup block by its stable code structure rather than localized toast text.
startup_pattern = re.compile(
    r'        try \{\s*\n'
    r'            val last = getSharedPreferences\("dts_debug", MODE_PRIVATE\)\.getString\("step", null\).*?'
    r'        \} catch \(_:\s*Throwable\) \{\}\n',
    re.S,
)
startup_new = """        try {
            val prefs = getSharedPreferences("dts_debug", MODE_PRIVATE)
            val last = prefs.getString("step", null)
            if (last != null) {
                netLog("DTS recovery: previous VLC handoff interrupted at $last; allowing retry")
            }
            // Clear legacy permanent lockout and stale in-progress marker.
            prefs.edit().remove("step").putBoolean("vlc_unsafe", false).apply()
        } catch (_: Throwable) {}
"""
text, startup_count = startup_pattern.subn(startup_new, text, count=1)
if startup_count != 1:
    raise SystemExit("Could not locate the DTS startup recovery block; refusing to patch.")

opened_old = """        eng.open(Uri.parse(relayUrl), pos, null, null)
        crumb("6 opened")
"""
opened_new = """        eng.open(Uri.parse(relayUrl), pos, null, null)
        crumb("6 opened")
        // LibVLC accepted the media and open request; clear the stale crash marker.
        clearCrumb()
"""
if opened_old not in text:
    raise SystemExit("Could not locate the LibVLC open marker; refusing to patch.")
text = text.replace(opened_old, opened_new, 1)



# Restore the reverse handoff path and keep audio choices available while ExoPlayer is idle.
handoff_old = """    private fun handoffForDts(p: ExoPlayer) {
        // Once VLC owns playback, ExoPlayer's track callbacks must not interpret
        // its stopped/empty track state as a request to switch back.
        if (vlcHandoffActive || vlcStarting) return
"""
handoff_new = """    private fun handoffForDts(p: ExoPlayer) {
        if (vlcStarting) return
        if (vlcHandoffActive) {
            // Ignore ExoPlayer's empty track list while stopped. A real selected
            // non-DTS track means the user has requested the return handoff.
            val selectedAudioExists = p.currentTracks.groups.any { g ->
                g.type == C.TRACK_TYPE_AUDIO && (0 until g.length).any { g.isTrackSelected(it) }
            }
            if (selectedAudioExists && !isDtsSelected(p)) stopLibVlcHandoff(p)
            return
        }
"""
if handoff_old not in text:
    raise SystemExit("Could not locate DTS handoff guard; refusing to patch.")
text = text.replace(handoff_old, handoff_new, 1)

field_old = """    private var vlcFallbackPlayer: ExoPlayer? = null
"""
field_new = """    private var vlcFallbackPlayer: ExoPlayer? = null
    // ExoPlayer clears currentTracks after stop(); retain the last real audio groups
    // so the user can still choose a non-DTS track while LibVLC owns playback.
    private var cachedAudioTrackGroups: List<androidx.media3.common.Tracks.Group> = emptyList()
"""
if field_old not in text:
    raise SystemExit("Could not locate VLC player state fields; refusing to patch.")
text = text.replace(field_old, field_new, 1)

listener_old = """                override fun onTracksChanged(tracks: androidx.media3.common.Tracks) {
                    handoffForDts(player)
"""
listener_new = """                override fun onTracksChanged(tracks: androidx.media3.common.Tracks) {
                    val audioGroups = tracks.groups.filter { it.type == C.TRACK_TYPE_AUDIO }
                    if (audioGroups.isNotEmpty()) cachedAudioTrackGroups = audioGroups
                    handoffForDts(player)
"""
if listener_old not in text:
    raise SystemExit("Could not locate onTracksChanged listener; refusing to patch.")
text = text.replace(listener_old, listener_new, 1)

groups_old = """        val groups = player.currentTracks.groups.filter { it.type == trackType }
"""
groups_new = """        val currentGroups = player.currentTracks.groups.filter { it.type == trackType }
        val groups = if (trackType == C.TRACK_TYPE_AUDIO && vlcHandoffActive && currentGroups.isEmpty()) {
            cachedAudioTrackGroups
        } else currentGroups
"""
if groups_old not in text:
    raise SystemExit("Could not locate track selector group lookup; refusing to patch.")
text = text.replace(groups_old, groups_new, 1)

auto_old = """                    .clearOverridesOfType(trackType)
                    .build()
                Toast.makeText(this, "已切换为自动", Toast.LENGTH_SHORT).show()
"""
auto_new = """                    .clearOverridesOfType(trackType)
                    .build()
                if (trackType == C.TRACK_TYPE_AUDIO && vlcHandoffActive) stopLibVlcHandoff(player)
                Toast.makeText(this, "已切换为自动", Toast.LENGTH_SHORT).show()
"""
if auto_old not in text:
    raise SystemExit("Could not locate automatic track selection action; refusing to patch.")
text = text.replace(auto_old, auto_new, 1)

override_old = """                        .setOverrideForType(androidx.media3.common.TrackSelectionOverride(group.mediaTrackGroup, i))
                        .build()
                    // DTS handoff is handled by onTracksChanged. Do not restart ExoPlayer here:
"""
override_new = """                        .setOverrideForType(androidx.media3.common.TrackSelectionOverride(group.mediaTrackGroup, i))
                        .build()
                    // Release VLC first when the user chooses an audio track. ExoPlayer
                    // will prepare at VLC's current position using the requested override.
                    if (trackType == C.TRACK_TYPE_AUDIO && vlcHandoffActive) stopLibVlcHandoff(player)
                    // DTS handoff is handled by onTracksChanged. Do not restart ExoPlayer here:
"""
if override_old not in text:
    raise SystemExit("Could not locate per-track selection action; refusing to patch.")
text = text.replace(override_old, override_new, 1)

relay_old = """        eng.release()
        clearCrumb()
        vlcEngine = null
"""
relay_new = """        eng.release()
        vlcRelay.stop()
        clearCrumb()
        vlcEngine = null
"""
if relay_old not in text:
    raise SystemExit("Could not locate LibVLC release block; refusing to patch.")
text = text.replace(relay_old, relay_new, 1)


source.write_text(text, encoding="utf-8")
print(f"Patched {source}")
