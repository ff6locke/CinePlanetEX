import os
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
open_new = '''        // VLC may ignore setTime before the stream reaches Playing.
        // Apply the saved position only after the media has actually started.
        if (startPositionMs > 0L) {
            mediaPlayer.setEventListener(object : MediaPlayer.EventListener {
                override fun onEvent(event: MediaPlayer.Event) {
                    if (event.type == MediaPlayer.Event.Playing) {
                        runCatching { mediaPlayer.setTime(startPositionMs) }
                        mediaPlayer.setEventListener(null)
                    }
                }
            })
        }
        mediaPlayer.play()
'''
if open_old not in text:
    raise SystemExit("Could not find LibVLC open/start-position block")
text = text.replace(open_old, open_new, 1)

method_anchor = "    fun currentTimeMs(): Long = if (released) 0L else mediaPlayer.time.coerceAtLeast(0L)\n"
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
        + '            fourcc.startsWith("dts") -> "DTS"\n'
        + '            fourcc == "mp4a" || fourcc.startsWith("aac") -> "AAC"\n'
        + '            fourcc == "ac-3" || fourcc == "a52 " -> "AC3"\n'
        + '            fourcc == "eac3" -> "DD+"\n'
        + '            fourcc.startsWith("true") -> "TrueHD"\n'
        + '            fourcc.startsWith("flac") -> "FLAC"\n'
        + '            fourcc.startsWith("alac") -> "ALAC"\n'
        + '            fourcc.startsWith("opus") -> "Opus"\n'
        + '            fourcc.startsWith("vorb") -> "Vorbis"\n'
        + '            fourcc.startsWith("lpcm") || fourcc.startsWith("sowt") -> "LPCM"\n'
        + '            else -> ""\n'
        + '        }\n'
        + '    }\n'
        + '    fun audioTrackOptions(): List<Pair<Int, String>> = if (released) emptyList() else runCatching {\n'
        + '        val metadataById = mediaPlayer.media?.let { media -> (0 until media.trackCount).mapNotNull { index -> runCatching { media.getTrack(index) }.getOrNull() }.associateBy { it.id } } ?: emptyMap()\n'
        + '        mediaPlayer.audioTracks?.mapIndexed { index, track ->\n'
        + '            val metadata = metadataById[track.id]\n'
        + '            android.util.Log.i("CinePlanetVLC", "VLC_AUDIO_META selectable_id=\${track.id} selectable_name=\${track.name} metadata_id=\${metadata?.id} codec=\${metadata?.codec} description=\${metadata?.description}")\n'
        + '            val codecLabel = audioCodecLabel(metadata?.codec.orEmpty())\n'
        + '            val channelLabel = when { nameContainsChannels(track.name.orEmpty(), "7.1") -> "7.1"; nameContainsChannels(track.name.orEmpty(), "5.1") -> "5.1"; nameContainsChannels(track.name.orEmpty(), "stereo") -> "Stereo"; nameContainsChannels(track.name.orEmpty(), "mono") -> "Mono"; else -> "" }\n'
        + '            val name = track.name.orEmpty()\n'
        + '            val safeName = if (name.isBlank() || name.contains("raw", ignoreCase = true) || name.startsWith("default_", ignoreCase = true)) "" else name\n'
        + '            val normalLabel = listOf(codecLabel, channelLabel).filter { it.isNotBlank() }.joinToString(" ").ifBlank { safeName.ifBlank { "Audio ${index + 1}" } }\n'
        + '            val diagnostic = "Track ID/音轨编号=${track.id}, Codec/编码格式=${metadata?.codec ?: "?"}, Description/音轨说明=${metadata?.description ?: "?"}"\n'
        + '            val label = "$normalLabel [$diagnostic]"\n'
        + '            Pair(track.id, label)\n'
        + '        } ?: emptyList()\n'
        + '    }.getOrDefault(emptyList())\n'
        + '    fun currentAudioTrackId(): Int = if (released) -1 else runCatching { mediaPlayer.audioTrack }.getOrDefault(-1)\n'
        + '    fun selectAudioTrack(trackId: Int): Boolean {\n'
        + '        if (released) return false\n'
        + '        val before = currentAudioTrackId()\n'
        + '        val accepted = runCatching { mediaPlayer.setAudioTrack(trackId) }.getOrDefault(false)\n'
        + '        val after = currentAudioTrackId()\n'
        + '        android.util.Log.i("CinePlanetVLC", "VLC_AUDIO_SELECT id=$trackId before=$before accepted=$accepted after=$after")\n'
        + '        return accepted\n'
        + '    }\n',
        1
    )

source.write_text(text, encoding="utf-8")
print(f"Restored #634 Android AudioTrack digital passthrough setup in {source}")
