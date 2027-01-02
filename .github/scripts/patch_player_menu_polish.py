import os
from pathlib import Path

root = Path(os.environ["PROJECT_ROOT"])
main = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
engine = root / "app/src/main/java/com/cineplanetex/oktv/playback/CinePlanetLibVlcEngine.kt"

s = main.read_text(encoding="utf-8")
old = '''        topHud.addView(closeBtn)
        topHud.addView(infoCol, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))'''
new = '''        topHud.addView(closeBtn)
        val fullscreenBtn = TextView(this).apply {
            text = "⛶ 全屏"
            setTextColor(Color.parseColor("#00E5FF"))
            textSize = 14f
            setPadding(18, 9, 18, 9)
            setBackgroundColor(Color.parseColor("#2600E5FF"))
            isFocusable = true
            isFocusableInTouchMode = true
            contentDescription = "全屏"
            setOnClickListener { restoreFullscreenFromMini() }
        }
        topHud.addView(fullscreenBtn)
        topHud.addView(infoCol, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))'''
if old not in s:
    print("Player HUD polish skipped: current source already uses a different top HUD layout.")
    raise SystemExit(0)
s = s.replace(old, new, 1)

old = '''    private val hideHudRunnable = Runnable {
        if (::nativePlayerContainer.isInitialized && nativePlayerContainer.visibility == View.VISIBLE) {
            if (activeIsPlaying() || vlcEngine != null) {
                topHud.visibility = View.GONE
                bottomHud.visibility = View.GONE
                episodeStripHud.visibility = View.GONE
                topLeftSpeedText?.visibility = View.GONE
                if (centerSpeedText?.visibility != View.VISIBLE) {
                    speedHandler.removeCallbacks(speedRunnable)
                }
                playerView.hideController()
                setFullscreenCursorVisible(false)
                hideSystemUI()
            }
        }
    }'''
new = '''    private val hideHudRunnable = Runnable {
        if (::nativePlayerContainer.isInitialized && nativePlayerContainer.visibility == View.VISIBLE) {
            topHud.visibility = View.GONE
            bottomHud.visibility = View.GONE
            episodeStripHud.visibility = View.GONE
            topLeftSpeedText?.visibility = View.GONE
            if (centerSpeedText?.visibility != View.VISIBLE) {
                speedHandler.removeCallbacks(speedRunnable)
            }
            playerView.hideController()
            setFullscreenCursorVisible(false)
            hideSystemUI()
        }
    }'''
if old not in s:
    raise SystemExit("Could not find HUD auto-hide runnable")
s = s.replace(old, new, 1)
s = s.replace('private fun showPlayerHudTemporarily(autoHideMs: Long = 3500L, showEpisodes: Boolean = false)', 'private fun showPlayerHudTemporarily(autoHideMs: Long = 5000L, showEpisodes: Boolean = false)', 1)
old = '''        if (activeIsPlaying()) {
            mainHandler.postDelayed(hideHudRunnable, autoHideMs)
        }'''
if old not in s:
    raise SystemExit("Could not find HUD auto-hide scheduling block")
s = s.replace(old, '''        mainHandler.postDelayed(hideHudRunnable, autoHideMs)''', 1)
s = s.replace('''        hudTvFocusActive = true
        mainHandler.removeCallbacks(hideHudRunnable)
        val nextBtn = nextEpBtn''', '''        hudTvFocusActive = true
        mainHandler.removeCallbacks(hideHudRunnable)
        mainHandler.postDelayed(hideHudRunnable, 5000L)
        val nextBtn = nextEpBtn''', 1)
needle = '''        val isFullscreenActive = (::nativePlayerContainer.isInitialized && nativePlayerContainer.visibility == View.VISIBLE) ||
            (::webFullscreenContainer.isInitialized && webFullscreenContainer.visibility == View.VISIBLE)
        if (isFullscreenActive) {'''
replacement = '''        val isFullscreenActive = (::nativePlayerContainer.isInitialized && nativePlayerContainer.visibility == View.VISIBLE) ||
            (::webFullscreenContainer.isInitialized && webFullscreenContainer.visibility == View.VISIBLE)
        if (isFullscreenActive && event.action == KeyEvent.ACTION_DOWN &&
            ::topHud.isInitialized && topHud.visibility == View.VISIBLE) {
            mainHandler.removeCallbacks(hideHudRunnable)
            mainHandler.postDelayed(hideHudRunnable, 5000L)
        }
        if (isFullscreenActive) {'''
if needle not in s:
    raise SystemExit("Could not find fullscreen key dispatch block")
s = s.replace(needle, replacement, 1)
s = s.replace('mainHandler.postDelayed(hideHudRunnable, 7000L)', 'mainHandler.postDelayed(hideHudRunnable, 5000L)', 1)
main.write_text(s, encoding="utf-8")

v = engine.read_text(encoding="utf-8")
start = v.find('    private fun audioCodecLabel(codec: String): String {')
end = v.find('    fun currentAudioTrackLabel(): String {', start)
if start < 0 or end < 0:
    raise SystemExit("Could not locate LibVLC audio label helpers")
replacement = r'''    private fun audioCodecLabel(codec: String): String {
        val fourcc = codec.trim().lowercase()
        return when {
            fourcc.contains("dts-hd") || fourcc.contains("dts_hd") || fourcc.contains("dts master") -> "DTS-HD"
            fourcc.contains("dts") -> "DTS"
            fourcc.contains("e-ac3") || fourcc.contains("eac3") || fourcc.contains("enhanced ac-3") -> "DD+"
            fourcc.contains("aac") || fourcc == "mp4a" -> "AAC"
            fourcc.contains("ac-3") || fourcc.contains("a/52") || fourcc.startsWith("a52") -> "Dolby Digital"
            fourcc.contains("truehd") || fourcc.contains("true hd") -> "TrueHD"
            fourcc.startsWith("flac") -> "FLAC"
            fourcc.startsWith("alac") -> "ALAC"
            fourcc.startsWith("opus") -> "Opus"
            fourcc.startsWith("vorb") -> "Vorbis"
            fourcc.startsWith("lpcm") || fourcc.startsWith("sowt") -> "LPCM"
            fourcc.startsWith("mp3") || fourcc.startsWith("mpga") -> "MP3"
            else -> ""
        }
    }
    private fun reflectedString(target: Any?, vararg names: String): String {
        if (target == null) return ""
        for (name in names) {
            val value = runCatching {
                target.javaClass.fields.firstOrNull { it.name.equals(name, true) }?.get(target)?.toString()
                    ?: target.javaClass.methods.firstOrNull {
                        it.parameterTypes.isEmpty() && (it.name.equals("get${name.replaceFirstChar { c -> c.uppercase() }}", true) || it.name.equals(name, true))
                    }?.invoke(target)?.toString()
            }.getOrNull()?.trim().orEmpty()
            if (value.isNotBlank() && !value.equals("null", true)) return value
        }
        return ""
    }
    private fun audioLanguageLabel(metadata: Any?): String {
        val lc = reflectedString(metadata, "language", "lang").lowercase()
        return when {
            lc.startsWith("zh") || lc.startsWith("chi") || lc.startsWith("zho") -> "中文"
            lc.startsWith("en") || lc.startsWith("eng") -> "英语"
            lc.startsWith("ja") || lc.startsWith("jpn") -> "日语"
            lc.startsWith("ko") || lc.startsWith("kor") -> "韩语"
            lc.startsWith("fr") || lc.startsWith("fre") || lc.startsWith("fra") -> "法语"
            lc.startsWith("de") || lc.startsWith("ger") || lc.startsWith("deu") -> "德语"
            lc.startsWith("es") || lc.startsWith("spa") -> "西班牙语"
            lc.startsWith("th") || lc.startsWith("tha") -> "泰语"
            lc.isBlank() || lc == "und" -> "未知语言"
            else -> lc
        }
    }
    private fun channelCount(metadata: Any?): Int = runCatching {
        val field = metadata?.javaClass?.fields?.firstOrNull { it.name.equals("channels", true) }
        (field?.get(metadata) as? Number)?.toInt() ?: 0
    }.getOrDefault(0)
    private fun channelLabel(metadata: Any?, description: String, name: String, codec: String): String {
        val channels = channelCount(metadata)
        val source = (description + " " + name).lowercase()
        return when {
            channels >= 8 || source.contains("_71") || source.contains("7.1") -> "7.1"
            channels >= 6 || source.contains("_51") || source.contains("5.1") -> "5.1"
            channels == 2 || source.contains("_20") || source.contains("stereo") -> "立体声"
            channels == 1 || source.contains("_10") || source.contains("mono") -> "单声道"
            channels > 0 -> "${channels}ch"
            codec == "AAC" -> "立体声"
            else -> ""
        }
    }
    fun audioTrackOptions(): List<Pair<Int, String>> = if (released) emptyList() else runCatching {
        val metadataById = mediaPlayer.media?.let { media -> (0 until media.trackCount).mapNotNull { index -> runCatching { media.getTrack(index) }.getOrNull() }.associateBy { it.id } } ?: emptyMap()
        mediaPlayer.audioTracks?.mapIndexed { index, track ->
            val metadata = metadataById[track.id]
            val codecLabel = audioCodecLabel(metadata?.codec.orEmpty())
            val description = metadata?.description.orEmpty()
            val name = track.name.orEmpty()
            val language = audioLanguageLabel(metadata)
            val layout = channelLabel(metadata, description, name, codecLabel)
            val genericTitle = Regex("(?i)^\\s*(multi(\\s*in)?|default|track\\s*\\d*|audio\\s*\\d*|und|undefined|unknown|stereo|surround|mono|5\\.1|7\\.1|2\\.0|aac|ac3|eac3)\\s*$")
            val title = name.takeIf { it.isNotBlank() && !genericTitle.matches(it) && !it.contains("raw", true) && !it.startsWith("default_", true) }
            val base = listOf(language, codecLabel, layout).filter { it.isNotBlank() }.joinToString(" · ")
            val label = if (title != null) "$title · $base" else base.ifBlank { "未知语言 · 音轨 ${index + 1}" }
            android.util.Log.i("CinePlanetVLC", "VLC_AUDIO_META selectable_id=${track.id} metadata_id=${metadata?.id} label=$label codec=${metadata?.codec} description=$description")
            Pair(track.id, label)
        } ?: emptyList()
    }.getOrDefault(emptyList())
'''
v = v[:start] + replacement + v[end:]
engine.write_text(v, encoding="utf-8")
print("Added fullscreen button, five-second idle auto-hide, and Exo-style LibVLC audio labels.")
