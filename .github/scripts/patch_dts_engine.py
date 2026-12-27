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

source.write_text(text, encoding="utf-8")
print(f"Restored #634 Android AudioTrack digital passthrough setup in {source}")
