import os
import re
from pathlib import Path

root = Path(os.environ["PROJECT_ROOT"])
source = root / "app/src/main/java/com/cineplanetex/oktv/playback/CinePlanetLibVlcEngine.kt"
text = source.read_text(encoding="utf-8")

old = '''    private val mediaPlayer = MediaPlayer(libVlc)
    private var attachedLayout: VLCVideoLayout? = null
    private var released = false
'''
new = '''    private val mediaPlayer = MediaPlayer(libVlc)
    private var attachedLayout: VLCVideoLayout? = null
    private var released = false
    @Volatile private var allowVideoSurface = false
    @Volatile private var playbackRequested = false
    @Volatile private var lastProgressPositionMs = 0L
    @Volatile private var lastProgressAtMs = 0L
    @Volatile private var seekGraceUntilMs = 0L

    init {
        // Match the confirmed DTS-passthrough configuration from working build #634.
        val outputSelected = runCatching {
            mediaPlayer.setAudioOutput("android_audiotrack")
        }.getOrDefault(false)
        val digitalOutputEnabled = runCatching {
            mediaPlayer.setAudioDigitalOutputEnabled(true)
        }.getOrDefault(false)
        android.util.Log.i(
            "CinePlanetVLC",
            "VLC_AUDIO output=android_audiotrack selected=$outputSelected digital_passthrough=$digitalOutputEnabled"
        )
    }
'''
if old not in text:
    raise SystemExit("Could not find LibVLC MediaPlayer initialization block")
text = text.replace(old, new, 1)

old_options = '''        // Bitstream passthrough: send DTS to the HDMI output as it is, so the amplifier decodes it
        media.addOption(":audio-passthrough")
        media.addOption(":spdif")
'''
if old_options not in text:
    raise SystemExit("Could not find current per-media passthrough options")
text = text.replace(old_options, '''        // Digital output is enabled on MediaPlayer (same as confirmed build #634).
        media.addOption(":network-caching=3000")
''', 1)

open_old = '''        if (startPositionMs > 0L) mediaPlayer.setTime(startPositionMs)
        mediaPlayer.play()
'''
open_new = '''        // Mirror the real LibVLC lifecycle into the Media3 adapter.
        pendingStartPositionMs = startPositionMs.coerceAtLeast(0L)
        buffering = true
        started = false
        ended = false
        playbackRequested = true
        lastProgressPositionMs = 0L
        lastProgressAtMs = android.os.SystemClock.elapsedRealtime()
        mediaPlayer.setEventListener(object : MediaPlayer.EventListener {
            override fun onEvent(event: MediaPlayer.Event) {
                when (event.type) {
                    MediaPlayer.Event.Opening -> {
                        buffering = true
                        started = false
                        ended = false
                    }
                    MediaPlayer.Event.Buffering -> {
                        val now = android.os.SystemClock.elapsedRealtime()
                        // LibVLC can emit a short buffering callback as part of a seek.
                        // Ignore that seek transition; the clock-stall fallback below still
                        // detects a genuine wait if the stream does not resume.
                        buffering = event.buffering < 100f && now >= seekGraceUntilMs
                        android.util.Log.d("CinePlanetVLC", "VLC_BUFFERING percent=${event.buffering} started=${started} seekGrace=${now < seekGraceUntilMs} visible=$buffering")
                    }
                    MediaPlayer.Event.Vout -> {
                        // Video output is allocated before the first frame is ready.
                        // Keep the VLC layer hidden until Playing to avoid a handoff flash.
                        buffering = true
                    }
                    MediaPlayer.Event.Playing -> {
                        buffering = false
                        started = true
                        ended = false
                        playbackRequested = true
                        lastProgressPositionMs = mediaPlayer.time.coerceAtLeast(0L)
                        lastProgressAtMs = android.os.SystemClock.elapsedRealtime()
                        if (allowVideoSurface) {
                            attachedLayout?.post {
                                if (allowVideoSurface && started) attachedLayout?.visibility = android.view.View.VISIBLE
                            }
                        }
                        val seek = pendingStartPositionMs
                        if (seek > 0L) {
                            pendingStartPositionMs = 0L
                            runCatching { mediaPlayer.setTime(seek) }
                        }
                    }
                    MediaPlayer.Event.Paused -> {
                        buffering = false
                        started = true
                        playbackRequested = false
                    }
                    MediaPlayer.Event.EndReached -> {
                        buffering = false
                        started = true
                        ended = true
                    }
                    MediaPlayer.Event.Stopped, MediaPlayer.Event.EncounteredError -> {
                        buffering = false
                    }
                }
            }
        })
        mediaPlayer.play()
'''
if open_old not in text:
    raise SystemExit("Could not find LibVLC open/start-position block")
text = text.replace(open_old, open_new, 1)

# Keep the command state authoritative: LibVLC's isPlaying() can briefly report false
# during startup/buffering, which caused the pause command to issue play() again.
# Show the buffering HUD only for LibVLC's explicit Buffering event; clock stalls alone
# are not proof of buffering (the video can continue rendering while the clock is static).
play_new = '''    fun play() {
        if (!released && !playbackRequested) {
            playbackRequested = true
            buffering = false
            lastProgressPositionMs = mediaPlayer.time.coerceAtLeast(0L)
            lastProgressAtMs = android.os.SystemClock.elapsedRealtime()
            android.util.Log.i("CinePlanetVLC", "VLC_COMMAND play")
            mediaPlayer.play()
        }
    }
    fun pause() {
        if (!released && playbackRequested) {
            playbackRequested = false
            buffering = false
            android.util.Log.i("CinePlanetVLC", "VLC_COMMAND pause")
            mediaPlayer.pause()
        }
    }
    fun isPlaying(): Boolean = !released && playbackRequested
    fun noteSeekStarted(targetPositionMs: Long) {
        if (released || !playbackRequested) return
        val now = android.os.SystemClock.elapsedRealtime()
        buffering = false
        // Use the requested seek destination, not the old playback clock. This matters
        // when dragging backwards: the clock may remain above the new position for a while.
        lastProgressPositionMs = targetPositionMs.coerceAtLeast(0L)
        lastProgressAtMs = now
        seekGraceUntilMs = now + 2500L
        android.util.Log.d("CinePlanetVLC", "VLC_SEEK target=$lastProgressPositionMs grace_until=$seekGraceUntilMs")
    }
    fun isBuffering(): Boolean {
        if (released || ended || !playbackRequested) return false
        return buffering
    }
'''
pattern = r'    fun play\(\).*?    fun isPlaying\(\): Boolean = !released && mediaPlayer\.isPlaying\n'
text, replacements = re.subn(pattern, play_new, text, count=1, flags=re.S)
if replacements != 1:
    raise SystemExit("Could not locate LibVLC play/pause/buffering methods by structure")
text = text.replace("import os\n", "import os\nimport re\n", 1)

method_anchor = "    fun currentTimeMs(): Long = if (released) 0L else mediaPlayer.time.coerceAtLeast(0L)\n"
if "fun revealVideoWhenReady()" not in text:
    text = text.replace(method_anchor, method_anchor +
        '    fun revealVideoWhenReady() {\n' +
        '        allowVideoSurface = true\n' +
        '        if (started && !released) attachedLayout?.post { if (allowVideoSurface && started && !released) attachedLayout?.visibility = android.view.View.VISIBLE }\n' +
        '    }\n', 1)
if method_anchor not in text:
    raise SystemExit("Could not find LibVLC currentTimeMs method")

if "fun durationMs()" not in text:
    text = text.replace(method_anchor, method_anchor + '    fun durationMs(): Long = if (released) 0L else mediaPlayer.length.coerceAtLeast(0L)\n', 1)

audio_anchor = '    fun durationMs(): Long = if (released) 0L else mediaPlayer.length.coerceAtLeast(0L)\n'
if "fun audioTrackOptions()" not in text:
    if audio_anchor not in text:
        raise SystemExit("Could not find LibVLC duration method for audio-track API")
    text = text.replace(
        audio_anchor,
        audio_anchor
        + '    private fun nameContainsChannels(name: String, value: String): Boolean = name.contains(value, ignoreCase = true)\n'
        + '    private fun audioCodecLabel(codec: String): String {\n'
        + '        val fourcc = codec.trim().lowercase()\n'
        + '        return when {\n'
        + '            fourcc.contains("dts") -> "DTS"\n'
        + '            fourcc.contains("e-ac3") || fourcc.contains("eac3") || fourcc.contains("enhanced ac-3") -> "DD+"\n'
        + '            fourcc.contains("aac") || fourcc == "mp4a" -> "AAC"\n'
        + '            fourcc.contains("ac-3") || fourcc.contains("a/52") || fourcc.startsWith("a52") -> "AC3"\n'
        + '            fourcc.contains("truehd") || fourcc.contains("true hd") -> "TrueHD"\n'
        + '            fourcc.startsWith("flac") -> "FLAC"\n'
        + '            fourcc.startsWith("alac") -> "ALAC"\n'
        + '            fourcc.startsWith("opus") -> "Opus"\n'
        + '            fourcc.startsWith("vorb") -> "Vorbis"\n'
        + '            fourcc.startsWith("lpcm") || fourcc.startsWith("sowt") -> "LPCM"\n'
        + '            else -> ""\n'
        + '        }\n'
        + '    }\n'
        + '    private fun channelCount(metadata: Any?): Int = runCatching {\n'
        + '        val field = metadata?.javaClass?.fields?.firstOrNull { it.name.equals("channels", true) }\n'
        + '        (field?.get(metadata) as? Number)?.toInt() ?: 0\n'
        + '    }.getOrDefault(0)\n'
        + '    private fun channelLabel(metadata: Any?, description: String, name: String, codec: String): String {\n'
        + '        val channels = channelCount(metadata)\n'
        + '        val source = (description + " " + name).lowercase()\n'
        + '        return when { channels >= 8 || source.contains("_71") || source.contains("7.1") -> "7.1"; channels >= 6 || source.contains("_51") || source.contains("5.1") -> "5.1"; channels == 2 || source.contains("_20") || source.contains("stereo") || codec == "AAC" -> "Stereo"; channels == 1 || source.contains("_10") || source.contains("mono") -> "Mono"; else -> "" }\n'
        + '    }\n'
        + '    fun audioTrackOptions(): List<Pair<Int, String>> = if (released) emptyList() else runCatching {\n'
        + '        val metadataById = mediaPlayer.media?.let { media -> (0 until media.trackCount).mapNotNull { index -> runCatching { media.getTrack(index) }.getOrNull() }.associateBy { it.id } } ?: emptyMap()\n'
        + '        mediaPlayer.audioTracks?.mapIndexed { index, track ->\n'
        + '            val metadata = metadataById[track.id]\n'
        + '            android.util.Log.i("CinePlanetVLC", "VLC_AUDIO_META selectable_id=\${track.id} selectable_name=\${track.name} metadata_id=\${metadata?.id} codec=\${metadata?.codec} description=\${metadata?.description}")\n'
        + '            val codecLabel = audioCodecLabel(metadata?.codec.orEmpty())\n'
        + '            val channelLabel = channelLabel(metadata, metadata?.description.orEmpty(), track.name.orEmpty(), codecLabel)\n'
        + '            val name = track.name.orEmpty()\n'
        + '            val safeName = if (name.isBlank() || name.contains("raw", ignoreCase = true) || name.startsWith("default_", ignoreCase = true)) "" else name\n'
        + '            val normalLabel = listOf(codecLabel, channelLabel).filter { it.isNotBlank() }.joinToString(" ").ifBlank { safeName.ifBlank { "Audio ${index + 1}" } }\n'
        + '            val label = normalLabel\n'
        + '            Pair(track.id, label)\n'
        + '        } ?: emptyList()\n'
        + '    }.getOrDefault(emptyList())\n'
        + '    fun currentAudioTrackId(): Int = if (released) -1 else runCatching { mediaPlayer.audioTrack }.getOrDefault(-1)\n'
        + '    @Synchronized fun selectAudioTrack(trackId: Int, trackLabel: String): Boolean {\n'
        + '        if (released) return false\n'
        + '        val before = runCatching { mediaPlayer.audioTrack }.getOrDefault(-1)\n'
        + '        val isDts = trackLabel.contains("DTS", ignoreCase = true)\n'
        + '        // Disable bitstream output before leaving DTS; re-enable it only for DTS.\n'
        + '        // This avoids keeping the HDMI digital-output path active for PCM/AAC tracks.\n'
        + '        val outputConfigured = runCatching { mediaPlayer.setAudioDigitalOutputEnabled(isDts) }.getOrDefault(false)\n'
        + '        android.util.Log.i("CinePlanetVLC", "VLC_AUDIO_OUTPUT_SWITCH track=$trackId label=$trackLabel dts=$isDts configured=$outputConfigured")\n'
        + '        val accepted = runCatching { mediaPlayer.setAudioTrack(trackId) }.getOrDefault(false)\n'
        + '        val after = runCatching { mediaPlayer.audioTrack }.getOrDefault(-1)\n'
        + '        android.util.Log.i("CinePlanetVLC", "VLC_AUDIO_SELECT id=$trackId before=$before accepted=$accepted after=$after dts=$isDts")\n'
        + '        return accepted\n'
        + '    }\n',
        1
    )

source.write_text(text, encoding="utf-8")
print(f"Restored #634 Android AudioTrack digital passthrough setup in {source}")
