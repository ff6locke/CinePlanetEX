import os
from pathlib import Path

root = Path(os.environ.get("GRADLE_DIR") or os.environ["PROJECT_ROOT"])
main = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
s = main.read_text(encoding="utf-8")

# Kotlin compiler rejects the block-body return-try form in the cloud QR bridge
# on the current toolchain. Use an expression body; preserve all branches.
old_qr_sig = """        fun startCloudQrLogin(provider: String): String {
            return try {"""
new_qr_sig = """        fun startCloudQrLogin(provider: String): String = try {"""
if old_qr_sig in s:
    s = s.replace(old_qr_sig, new_qr_sig, 1)
elif "fun startCloudQrLogin(provider: String): String = try {" not in s:
    raise SystemExit("Could not locate startCloudQrLogin return-try signature")
# The expression-bodied QR method no longer needs the extra function-closing brace.
old_qr_end = """            }
        }

        @JavascriptInterface
        fun pollCloudQrLogin"""
new_qr_end = """            }

        @JavascriptInterface
        fun pollCloudQrLogin"""
if old_qr_end in s:
    s = s.replace(old_qr_end, new_qr_end, 1)
elif "fun pollCloudQrLogin" not in s:
    raise SystemExit("Could not locate cloud QR method end")
# fetchText has a block body, so explicitly return the response Pair.
old_fetch_text = """                                liveHttpClient.newCall(request).execute().use { response ->
                                    Pair(response.request.url.toString(), response.body?.string().orEmpty())
                                }"""
new_fetch_text = """                                return liveHttpClient.newCall(request).execute().use { response ->
                                    Pair(response.request.url.toString(), response.body?.string().orEmpty())
                                }"""
if old_fetch_text in s:
    s = s.replace(old_fetch_text, new_fetch_text, 1)
elif new_fetch_text not in s:
    # The generated Kotlin indentation can vary between source revisions.
    # Match the call line itself and preserve its indentation.
    import re
    s, changed = re.subn(
        r"(?m)^(\\s*)liveHttpClient\\.newCall\\(request\\)\\.execute\\(\\)\\.use \\{ response ->$",
        r"\\1return liveHttpClient.newCall(request).execute().use { response ->",
        s,
        count=1
    )
    if changed != 1:
        raise SystemExit("Could not locate HLS fetchText response call")
def once(old, new, label):
    global s
    if old not in s:
        raise SystemExit(f"Could not locate {label}")
    s = s.replace(old, new, 1)

once("""    private val liveCtrlBtns = mutableListOf<TextView>()
""",
     """    private val liveCtrlBtns = mutableListOf<TextView>()
    private var liveSubtitleStatusTv: TextView? = null
    private var liveSourceProbeStatus: String = "直播源：等待检测"
""", "subtitle status field")

once("""    private val liveCtrlBtns = mutableListOf<TextView>()
""",
     """    private val liveCtrlBtns = mutableListOf<TextView>()
    private var liveTrackPopup: android.widget.PopupMenu? = null
    private var liveTrackPopupOpen = false
""", "live track popup state")


once("""        liveNetTv = net""",
     """        liveNetTv = net
        val subtitleStatus = TextView(this).apply {
            setTextColor(Color.WHITE)
            textSize = 13f
            setBackgroundColor(Color.parseColor("#AA000000"))
            setPadding(12, 7, 12, 7)
            visibility = View.GONE
        }
        c.addView(subtitleStatus, FrameLayout.LayoutParams(FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.TOP or Gravity.START).apply { setMargins(20, 20, 20, 0) })
        liveSubtitleStatusTv = subtitleStatus""", "subtitle status overlay")

once("""        val pv = PlayerView(this).apply {
            useController = false
            isFocusable = false
            isFocusableInTouchMode = false
        }""",
     """        val pv = PlayerView(this).apply {
            useController = false
            isFocusable = false
            isFocusableInTouchMode = false
            // Keep embedded live subtitles visible over the video surface.
            subtitleView?.visibility = View.VISIBLE
        }""", "live subtitle overlay visibility")

live_player_start = s.find("    private fun ensureLivePlayer(): ExoPlayer {")
if live_player_start < 0:
    raise SystemExit("Could not locate ensureLivePlayer()")
listener_start = s.find("p.addListener(object : Player.Listener {", live_player_start)
if listener_start < 0:
    raise SystemExit("Could not locate live player listener")
# Insert the cue callback at the end of this exact live-player listener.
listener_end = s.find("\n        })", listener_start)
if listener_end < 0:
    raise SystemExit("Could not locate end of live player listener")
listener_body = s[listener_start:listener_end]
error_handler_old = """            override fun onPlayerError(error: PlaybackException) {
                netLog("LIVEFS error ${error.errorCodeName}")
                val failed = liveErrorUrl
                if (failed.isNotEmpty()) {
                    liveErrorUrl = ""
                    webView.evaluateJavascript("window.__onNativeLiveFailed && window.__onNativeLiveFailed(${JSONObject.quote(failed)}, ${liveMenuList?.visibility == View.VISIBLE});", null)
                }
            }"""
error_handler_new = """            override fun onPlayerError(error: PlaybackException) {
                val causes = generateSequence<Throwable>(error) { it.cause }
                    .take(6)
                    .mapIndexed { index, cause -> "$index:${cause.javaClass.name}:${cause.message ?: ""}" }
                    .joinToString(" <- ")
                val stack = error.stackTrace.take(8)
                    .joinToString(" | ") { "${it.className}.${it.methodName}:${it.lineNumber}" }
                netLog("LIVEFS error ${error.errorCodeName} code=${error.errorCode} message=${error.message} causes=$causes stack=$stack")

                // A Media3 runtime-check failure may be caused by a subtitle/render track.
                // Keep the channel available instead of treating it as a dead stream URL.
                if (error.errorCode == PlaybackException.ERROR_CODE_FAILED_RUNTIME_CHECK) {
                    val failed = liveErrorUrl
                    liveErrorUrl = ""
                    netLog("LIVEFS keep-channel runtime-check url=${failed.take(120)}")
                    liveOsd?.text = "播放器内部错误，频道未标记失效"
                    liveOsd?.visibility = View.VISIBLE
                    return
                }

                val failed = liveErrorUrl
                if (failed.isNotEmpty()) {
                    liveErrorUrl = ""
                    webView.evaluateJavascript("window.__onNativeLiveFailed && window.__onNativeLiveFailed(${JSONObject.quote(failed)}, ${liveMenuList?.visibility == View.VISIBLE});", null)
                }
            }"""
if error_handler_old in listener_body:
    listener_body = listener_body.replace(error_handler_old, error_handler_new, 1)
    s = s.replace(error_handler_old, error_handler_new, 1)
    listener_start = s.find("p.addListener(object : Player.Listener {", live_player_start)
    listener_end = s.find("\n        })", listener_start)
    listener_body = s[listener_start:listener_end]
elif "LIVEFS keep-channel runtime-check" not in listener_body:
    raise SystemExit("Could not locate original live onPlayerError handler")
if "onCues(" not in listener_body:
    cue_callback = """            override fun onCues(cueGroup: androidx.media3.common.text.CueGroup) {
                val preview = cueGroup.cues.take(4).joinToString(" | ") { cue ->
                    val text = cue.text?.toString()?.replace("\\n", " ")?.take(70).orEmpty()
                    val bitmap = cue.bitmap
                    if (bitmap != null) {
                        "bitmap=${bitmap.width}x${bitmap.height}"
                    } else if (text.isNotBlank()) {
                        "text=$text"
                    } else {
                        "emptyCue"
                    }
                }
                runOnUiThread {
                    livePlayerView?.subtitleView?.setCues(cueGroup.cues)
                    if (cueGroup.cues.isNotEmpty()) {
                        liveSubtitleStatusTv?.text = "已收到字幕画面 ${cueGroup.cues.size} 个"
                        liveSubtitleStatusTv?.visibility = View.VISIBLE
                    } else if (liveSubtitleStatusTv?.visibility == View.VISIBLE) {
                        liveSubtitleStatusTv?.text = "已选字幕，等待字幕画面…\\n$liveSourceProbeStatus"
                    }
                }
                netLog("LIVE_CUES count=${cueGroup.cues.size} details=${preview.take(240)}")
            }

"""
    s = s[:listener_end] + "\n" + cue_callback.rstrip() + s[listener_end:]

listener_start = s.find("p.addListener(object : Player.Listener {", live_player_start)
listener_end = s.find("\n        })", listener_start)
listener_body = s[listener_start:listener_end]
if "LIVE_FORMAT" not in listener_body:
    track_callback = """            override fun onTracksChanged(tracks: androidx.media3.common.Tracks) {
                tracks.groups.forEach { group ->
                    if (group.type != C.TRACK_TYPE_TEXT) return@forEach
                    for (i in 0 until group.length) {
                        val f = group.getTrackFormat(i)
                        val initBytes = f.initializationData.sumOf { it.size }
                        val initHex = f.initializationData.joinToString("|") { bytes ->
                            bytes.joinToString("") { byte -> "%02X".format(byte.toInt() and 0xFF) }
                        }
                        netLog("LIVE_FORMAT text index=$i lang=${f.language} label=${f.label} id=${f.id} mime=${f.sampleMimeType} codecs=${f.codecs} initBytes=$initBytes initHex=$initHex supported=${group.isTrackSupported(i)} selected=${group.isTrackSelected(i)}")
                    }
                }
            }
"""
    s = s[:listener_end] + "\n" + track_callback.rstrip() + s[listener_end:]

# Decoder diagnostics are reported by onCues and the live player error listener.

once("""                val item = MediaItem.Builder()
                    .setUri(Uri.parse(url))
                    .apply { if (forceHls) setMimeType(androidx.media3.common.MimeTypes.APPLICATION_M3U8) }
                    .build()
                p.setMediaItem(item)
                p.prepare()
                p.playWhenReady = true""",
     """                // Keep the original channel headers for both probing and playback.
                val liveHeaders = linkedMapOf<String, String>()
                try {
                    val obj = JSONObject(headersJson?.takeIf { it.isNotBlank() } ?: "{}")
                    val keys = obj.keys()
                    while (keys.hasNext()) {
                        val key = keys.next()
                        val value = obj.optString(key)
                        if (value.isNotBlank()) liveHeaders[key] = value
                    }
                } catch (e: Exception) {
                    netLog("LIVE headers parse failed: ${e.message}")
                }
                if (!liveHeaders.containsKey("User-Agent")) liveHeaders["User-Agent"] = "okhttp/3.15"
                val liveHttpClient = okhttp3.OkHttpClient.Builder()
                    .followRedirects(true)
                    .followSslRedirects(true)
                    .connectTimeout(8, java.util.concurrent.TimeUnit.SECONDS)
                    .readTimeout(8, java.util.concurrent.TimeUnit.SECONDS)
                    .retryOnConnectionFailure(true)
                    .build()
                val liveHttpFactory = androidx.media3.datasource.okhttp.OkHttpDataSource.Factory(liveHttpClient)
                    .setUserAgent(liveHeaders["User-Agent"] ?: "okhttp/3.15")
                    .setDefaultRequestProperties(liveHeaders)

                // FongMi passes the source format into MediaItem. This bridge previously
                // discarded it and forced every extension-less live URL to HLS.
                // Probe the response so direct MPEG-TS streams use ProgressiveMediaSource,
                // while real HLS/DASH manifests keep their adaptive source type.
                Thread {
                    var detectedType = "unknown"
                    var detectedMime: String? = null
                    var probeDetails = "HTTP 探测未完成"
                    try {
                        val head = okhttp3.Request.Builder().url(url).head().apply {
                            liveHeaders.forEach { (key, value) -> header(key, value) }
                        }.build()
                        liveHttpClient.newCall(head).execute().use { response ->
                            val contentType = response.header("Content-Type")
                                ?.substringBefore(";")?.trim()?.lowercase().orEmpty()
                            probeDetails = "HEAD HTTP ${response.code} · ${contentType.ifEmpty { "无Content-Type" }}"
                            when {
                                contentType.contains("mpegurl") || contentType.contains("vnd.apple.mpegurl") -> {
                                    detectedType = "hls-content-type"
                                    detectedMime = androidx.media3.common.MimeTypes.APPLICATION_M3U8
                                }
                                contentType.contains("dash+xml") -> {
                                    detectedType = "dash-content-type"
                                    detectedMime = androidx.media3.common.MimeTypes.APPLICATION_MPD
                                }
                                contentType.contains("mp2t") || contentType.contains("mp2p") -> {
                                    detectedType = "mpeg-ts-content-type"
                                }
                            }
                        }
                    } catch (e: Exception) {
                        netLog("LIVE source HEAD probe: ${e.javaClass.simpleName} ${e.message ?: ""}")
                    }

                    // Inspect HLS playlist and a media segment, not only the top-level URL.
                    var hlsDetails = "非HLS"
                    if (detectedType.startsWith("hls-")) {
                        try {
                            fun fetchText(target: String): Pair<String, String> {
                                val request = okhttp3.Request.Builder().url(target)
                                    .apply { liveHeaders.forEach { (key, value) -> header(key, value) } }
                                    .get().build()
                                liveHttpClient.newCall(request).execute().use { response ->
                                    Pair(response.request.url.toString(), response.body?.string().orEmpty())
                                }
                            }
                            fun firstUri(text: String, master: Boolean): String? {
                                val lines = text.lines().map { it.trim() }
                                if (master) {
                                    val index = lines.indexOfFirst { it.startsWith("#EXT-X-STREAM-INF", true) }
                                    if (index >= 0) return lines.drop(index + 1).firstOrNull { it.isNotEmpty() && !it.startsWith("#") }
                                }
                                val index = lines.indexOfFirst { it.startsWith("#EXTINF", true) }
                                if (index >= 0) return lines.drop(index + 1).firstOrNull { it.isNotEmpty() && !it.startsWith("#") }
                                return lines.firstOrNull { it.isNotEmpty() && !it.startsWith("#") }
                            }
                            val (masterUrl, masterText) = fetchText(url)
                            val hasMaster = masterText.contains("#EXT-X-STREAM-INF", true)
                            val playlistRef = firstUri(masterText, hasMaster)
                            val mediaPair = if (playlistRef != null && hasMaster) {
                                fetchText(java.net.URI(masterUrl).resolve(playlistRef).toString())
                            } else Pair(masterUrl, masterText)
                            val mediaUrl = mediaPair.first
                            val mediaText = mediaPair.second
                            val mapLine = mediaText.lines().firstOrNull { it.trim().startsWith("#EXT-X-MAP", true) }
                            val subtitleLines = masterText.lines().filter { it.trim().startsWith("#EXT-X-MEDIA:", true) && it.contains("TYPE=SUBTITLES", true) }
                            val segmentRef = firstUri(mediaText, false)
                            var segmentInfo = "无媒体分段"
                            if (segmentRef != null) {
                                val segmentUrl = java.net.URI(mediaUrl).resolve(segmentRef).toString()
                                val headRequest = okhttp3.Request.Builder().url(segmentUrl).head()
                                    .apply { liveHeaders.forEach { (key, value) -> header(key, value) } }.build()
                                liveHttpClient.newCall(headRequest).execute().use { response ->
                                    segmentInfo = "SEG HTTP ${response.code} ${response.header("Content-Type") ?: "无Content-Type"}"
                                }
                                val rangeRequest = okhttp3.Request.Builder().url(segmentUrl).get()
                                    .header("Range", "bytes=0-511")
                                    .apply { liveHeaders.forEach { (key, value) -> header(key, value) } }.build()
                                liveHttpClient.newCall(rangeRequest).execute().use { response ->
                                    val data = response.body?.byteStream()?.use { input ->
                                        val buf = ByteArray(512)
                                        val n = input.read(buf)
                                        if (n > 0) buf.copyOf(n) else ByteArray(0)
                                    } ?: ByteArray(0)
                                    val ts = data.size > 376 && (data[0].toInt() and 255) == 0x47 &&
                                        (data[188].toInt() and 255) == 0x47 && (data[376].toInt() and 255) == 0x47
                                    val fmp4 = data.size > 8 && (String(data.copyOfRange(4, 8), Charsets.US_ASCII) == "ftyp" ||
                                        String(data.copyOfRange(4, 8), Charsets.US_ASCII) == "styp" ||
                                        String(data.copyOfRange(4, 8), Charsets.US_ASCII) == "moof")
                                    segmentInfo += if (ts) " · MPEG-TS sync" else if (fmp4) " · fMP4" else " · 格式未识别"
                                }
                            }
                            val subtitleInfo = if (subtitleLines.isEmpty()) "无独立SUBTITLES声明" else
                                "SUBTITLES=" + subtitleLines.joinToString(" | ").take(180)
                            hlsDetails = "HLS ${if (hasMaster) "主播放列表" else "媒体播放列表"} · ${if (mapLine != null) "有EXT-X-MAP" else "无EXT-X-MAP"} · $subtitleInfo · $segmentInfo"
                        } catch (e: Exception) {
                            hlsDetails = "HLS检查失败 ${e.javaClass.simpleName}: ${e.message ?: ""}".take(220)
                        }
                    }

                    if (detectedType == "unknown") {
                        try {
                            val range = okhttp3.Request.Builder().url(url).get()
                                .header("Range", "bytes=0-511")
                                .apply { liveHeaders.forEach { (key, value) -> header(key, value) } }
                                .build()
                            liveHttpClient.newCall(range).execute().use { response ->
                                probeDetails = "RANGE HTTP ${response.code} · ${response.header("Content-Type") ?: "无Content-Type"}"
                                val input = response.body?.byteStream()
                                val buffer = ByteArray(512)
                                val count = if (input != null) input.use { it.read(buffer) } else -1
                                val bytes = if (count > 0) buffer.copyOf(count) else ByteArray(0)
                                val prefix = String(bytes, Charsets.UTF_8).trimStart { it.code == 0xFEFF || it == ' ' || it.code == 13 || it.code == 10 }
                                val tsSync = bytes.size > 376 &&
                                    (bytes[0].toInt() and 0xFF) == 0x47 &&
                                    (bytes[188].toInt() and 0xFF) == 0x47 &&
                                    (bytes[376].toInt() and 0xFF) == 0x47
                                when {
                                    prefix.startsWith("#EXTM3U", ignoreCase = true) -> {
                                        detectedType = "hls-content-sniff"
                                        detectedMime = androidx.media3.common.MimeTypes.APPLICATION_M3U8
                                    }
                                    tsSync -> detectedType = "mpeg-ts-sync-byte"
                                    prefix.contains("<MPD", ignoreCase = true) -> {
                                        detectedType = "dash-content-sniff"
                                        detectedMime = androidx.media3.common.MimeTypes.APPLICATION_MPD
                                    }
                                }
                            }
                        } catch (e: Exception) {
                            netLog("LIVE source range probe: ${e.javaClass.simpleName} ${e.message ?: ""}")
                        }
                    }

                    if (detectedType == "unknown") {
                        val path = url.substringBefore("?").lowercase()
                        when {
                            path.endsWith(".mpd") -> {
                                detectedType = "dash-extension-fallback"
                                detectedMime = androidx.media3.common.MimeTypes.APPLICATION_MPD
                            }
                            path.endsWith(".m3u8") -> {
                                detectedType = "hls-extension-fallback"
                                detectedMime = androidx.media3.common.MimeTypes.APPLICATION_M3U8
                            }
                            else -> {
                                // Preserve the previous HLS fallback for opaque live URLs.
                                detectedType = "opaque-hls-fallback"
                                detectedMime = androidx.media3.common.MimeTypes.APPLICATION_M3U8
                            }
                        }
                    }

                    runOnUiThread {
                        netLog("LIVE source type=$detectedType mime=${detectedMime ?: "progressive"} probe=$probeDetails")
                        liveSourceProbeStatus = "直播源：$detectedType\\n$probeDetails\\n$hlsDetails"
                        liveSubtitleStatusTv?.text = liveSourceProbeStatus
                        liveSubtitleStatusTv?.visibility = View.VISIBLE
                        val itemBuilder = MediaItem.Builder().setUri(Uri.parse(url))
                        if (detectedMime != null) itemBuilder.setMimeType(detectedMime)
                        val item = itemBuilder.build()
                        // Use legacy DVB decoding with extraction-time parsing disabled.
                        val liveSourceFactory = androidx.media3.exoplayer.source.DefaultMediaSourceFactory(liveHttpFactory)
                            .experimentalParseSubtitlesDuringExtraction(false)
                        p.setMediaSource(liveSourceFactory.createMediaSource(item))
                        p.prepare()
                        p.playWhenReady = true
                    }
                }.start()""",
     "live source content-type detection")

old_actions = '''        val actions: List<Pair<String, () -> Unit>> = listOf(
            "上一台" to { liveStep(-1) },
            "播放" to { togglePlayPause() },
            "下一台" to { liveStep(1) },
            "轨道" to { showLiveTrackDialog() },
            "频道列表" to { showLiveControls(false); showLiveMenu(true) }
        )'''
new_actions = '''        val actions: List<Pair<String, () -> Unit>> = listOf(
            "上一台" to { liveStep(-1) },
            "播放" to { togglePlayPause() },
            "下一台" to { liveStep(1) },
            "画质" to { showLiveTrackDropdown(C.TRACK_TYPE_VIDEO, "画质") },
            "音轨" to { showLiveTrackDropdown(C.TRACK_TYPE_AUDIO, "音轨") },
            "字幕" to { showLiveTrackDropdown(C.TRACK_TYPE_TEXT, "字幕") },
            "频道列表" to { showLiveControls(false); showLiveMenu(true) }
        )'''
if old_actions not in s:
    raise SystemExit("Could not locate live control actions")
s = s.replace(old_actions, new_actions, 1)

start = s.find("    // Video quality, audio track and subtitles for the live player\n    private fun showLiveTrackDialog() {")
end = s.find("    private fun showLiveMenu(show: Boolean) {", start)
if start < 0 or end < 0:
    raise SystemExit("Could not locate live track dialog boundaries")

replacement = '''    private fun liveTrackLanguage(language: String?, label: String?, fallback: String): String {
        val tag = (language ?: "").trim().lowercase().replace('_', '-')
        val short = tag.substringBefore('-')
        val translated = when (short) {
            "zh", "zho", "chi" -> "中文"
            "yue" -> "粤语"
            "en", "eng" -> "英语"
            "ja", "jpn" -> "日语"
            "ko", "kor" -> "韩语"
            "th", "tha" -> "泰语"
            "vi", "vie" -> "越南语"
            "id", "ind" -> "印尼语"
            "ms", "may", "msa" -> "马来语"
            "fr", "fra", "fre" -> "法语"
            "de", "deu", "ger" -> "德语"
            "es", "spa" -> "西班牙语"
            "ru", "rus" -> "俄语"
            "ar", "ara" -> "阿拉伯语"
            else -> ""
        }
        if (translated.isNotEmpty()) return translated
        val cleanLabel = label?.trim().orEmpty()
        if (cleanLabel.isNotEmpty() && !cleanLabel.equals("und", ignoreCase = true)) return cleanLabel
        if (tag.isNotEmpty() && tag != "und") return tag
        return fallback
    }

    // Independent dropdown selectors for live video quality, audio and subtitles.
    private fun showLiveTrackDropdown(trackType: Int, title: String) {
        val p = livePlayer ?: return
        val anchor = liveCtrlBtns.firstOrNull { (it.text?.toString() ?: "") == title } ?: return
        val popup = android.widget.PopupMenu(this, anchor)
        val actions = mutableListOf<() -> Unit>()

        fun addOption(label: String, selected: Boolean = false, enabled: Boolean = true, action: () -> Unit) {
            val id = actions.size
            popup.menu.add(0, id, id, label).apply {
                isCheckable = true
                isChecked = selected
                isEnabled = enabled
            }
            actions.add(action)
        }

        val allCurrentGroups = p.currentTracks.groups.filter { it.type == trackType }
        // When a DVB subtitle stream is present, expose its multilingual DVB track
        // rather than the unrelated CEA-608 compatibility entry from the same transport stream.
        val currentGroups = if (trackType == C.TRACK_TYPE_TEXT) {
            val dvbGroups = allCurrentGroups.filter { group ->
                (0 until group.length).any { i ->
                    group.getTrackFormat(i).sampleMimeType == "application/dvbsubs"
                }
            }
            if (dvbGroups.isNotEmpty()) dvbGroups else allCurrentGroups
        } else {
            allCurrentGroups
        }
        val selectedTrackExists = currentGroups.any { group ->
            (0 until group.length).any { group.isTrackSelected(it) }
        }

        when (trackType) {
            C.TRACK_TYPE_VIDEO -> {
                addOption("自动", !selectedTrackExists) {
                    p.trackSelectionParameters = p.trackSelectionParameters.buildUpon()
                        .clearOverridesOfType(C.TRACK_TYPE_VIDEO)
                        .setTrackTypeDisabled(C.TRACK_TYPE_VIDEO, false)
                        .build()
                }
                currentGroups.forEach { group ->
                    for (i in 0 until group.length) {
                        val format = group.getTrackFormat(i)
                        val supported = group.isTrackSupported(i)
                        val label = if (format.height > 0) "${format.height}p" else "${format.width}x${format.height}"
                        addOption(label + if (supported) "" else "（不支持）", group.isTrackSelected(i), supported) {
                            p.trackSelectionParameters = p.trackSelectionParameters.buildUpon()
                                .setTrackTypeDisabled(C.TRACK_TYPE_VIDEO, false)
                                .setOverrideForType(androidx.media3.common.TrackSelectionOverride(group.mediaTrackGroup, i))
                                .build()
                        }
                    }
                }
            }
            C.TRACK_TYPE_AUDIO -> {
                addOption("自动", !selectedTrackExists) {
                    p.trackSelectionParameters = p.trackSelectionParameters.buildUpon()
                        .clearOverridesOfType(C.TRACK_TYPE_AUDIO)
                        .setTrackTypeDisabled(C.TRACK_TYPE_AUDIO, false)
                        .build()
                }
                currentGroups.forEach { group ->
                    for (i in 0 until group.length) {
                        val format = group.getTrackFormat(i)
                        if (!group.isTrackSupported(i)) continue
                        val language = liveTrackLanguage(format.language, format.label, "音轨 ${i + 1}")
                        val channels = if (format.channelCount > 0) " · ${format.channelCount}ch" else ""
                        val codec = format.codecs?.takeIf { it.isNotBlank() }?.let { " · $it" } ?: ""
                        val label = "$language$channels$codec"
                        val supported = group.isTrackSupported(i)
                        addOption(label + if (supported) "" else "（不支持）", group.isTrackSelected(i), supported) {
                            p.trackSelectionParameters = p.trackSelectionParameters.buildUpon()
                                .setTrackTypeDisabled(C.TRACK_TYPE_AUDIO, false)
                                .setOverrideForType(androidx.media3.common.TrackSelectionOverride(group.mediaTrackGroup, i))
                                .build()
                        }
                    }
                }
            }
            C.TRACK_TYPE_TEXT -> {
                val textSelected = selectedTrackExists && !p.trackSelectionParameters.disabledTrackTypes.contains(C.TRACK_TYPE_TEXT)
                addOption("关闭", !textSelected) {
                    p.trackSelectionParameters = p.trackSelectionParameters.buildUpon()
                        .clearOverridesOfType(C.TRACK_TYPE_TEXT)
                        .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, true)
                        .build()
                }
                addOption("自动", textSelected && currentGroups.none { p.trackSelectionParameters.overrides.containsKey(it.mediaTrackGroup) }) {
                    p.trackSelectionParameters = p.trackSelectionParameters.buildUpon()
                        .clearOverridesOfType(C.TRACK_TYPE_TEXT)
                        .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, false)
                        .build()
                }
                currentGroups.forEach { group ->
                    for (i in 0 until group.length) {
                        val format = group.getTrackFormat(i)
                        val label = liveTrackLanguage(format.language, format.label, "字幕 ${i + 1}")
                        val supported = group.isTrackSupported(i)
                        addOption(label + if (supported) "" else "（不支持）", group.isTrackSelected(i), supported) {
                            liveSubtitleStatusTv?.text = "已选择 ${label}，等待 DVB 字幕画面…\\n$liveSourceProbeStatus"
                            liveSubtitleStatusTv?.visibility = View.VISIBLE
                            p.trackSelectionParameters = p.trackSelectionParameters.buildUpon()
                                .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, false)
                                .setOverrideForType(androidx.media3.common.TrackSelectionOverride(group.mediaTrackGroup, i))
                                .build()
                        }
                    }
                }
            }
        }

        if (currentGroups.isEmpty()) {
            popup.menu.add("正在读取直播轨道…").isEnabled = false
        } else if (actions.isEmpty()) {
            popup.menu.add("暂无可选项目").isEnabled = false
        } else {
            popup.setOnMenuItemClickListener { item ->
                actions.getOrNull(item.itemId)?.invoke()
                true
            }
        }
        liveTrackPopup = popup
        liveTrackPopupOpen = true
        popup.setOnDismissListener {
            liveTrackPopupOpen = false
            if (liveTrackPopup === popup) liveTrackPopup = null
            anchor.requestFocus()
        }
        popup.show()
        if (currentGroups.isEmpty()) {
            val retryHandler = android.os.Handler(android.os.Looper.getMainLooper())
            var attempts = 0
            val retry = object : Runnable {
                override fun run() {
                    attempts++
                    if (!liveTrackPopupOpen || liveTrackPopup !== popup || livePlayer !== p) return
                    if (p.currentTracks.groups.any { it.type == trackType }) {
                        popup.dismiss()
                        showLiveTrackDropdown(trackType, title)
                    } else if (attempts < 4) {
                        retryHandler.postDelayed(this, 900L)
                    }
                }
            }
            retryHandler.postDelayed(retry, 900L)
        }
    }

'''
s = s[:start] + replacement + s[end:]

once("""    private fun handleLiveFsKey(code: Int): Boolean {
        val menuOpen = liveMenuList?.visibility == View.VISIBLE""",
     """    private fun handleLiveFsKey(code: Int): Boolean {
        if (liveTrackPopupOpen) return false
        val menuOpen = liveMenuList?.visibility == View.VISIBLE""",
     "live popup DPAD dispatch")

# The Media3 renderer API is marked UnstableApi in 1.11.2.
once("""    private fun ensureLivePlayer(): ExoPlayer {""",
     """    @OptIn(UnstableApi::class)
    private fun ensureLivePlayer(): ExoPlayer {""",
     "opt in to live renderer API")

# Configure the live ExoPlayer with Media3's legacy subtitle decoder.
# The media source below must use experimentalParseSubtitlesDuringExtraction(false)
# at the same time; both settings are required for DVB subtitle samples.
once("""        val p = ExoPlayer.Builder(this)
            .setMediaSourceFactory(androidx.media3.exoplayer.source.DefaultMediaSourceFactory(androidx.media3.datasource.DefaultDataSource.Factory(this)))
            .build()""",
     """        val liveRenderersFactory = object : androidx.media3.exoplayer.DefaultRenderersFactory(this) {
            override fun buildTextRenderers(
                context: Context,
                output: androidx.media3.exoplayer.text.TextOutput,
                outputLooper: android.os.Looper,
                extensionRendererMode: Int,
                out: java.util.ArrayList<androidx.media3.exoplayer.Renderer>
            ) {
                val textRenderer = androidx.media3.exoplayer.text.TextRenderer(output, outputLooper)
                textRenderer.experimentalSetLegacyDecodingEnabled(true)
                out.add(textRenderer)
            }
        }
        val p = ExoPlayer.Builder(this, liveRenderersFactory)
            .setMediaSourceFactory(androidx.media3.exoplayer.source.DefaultMediaSourceFactory(androidx.media3.datasource.DefaultDataSource.Factory(this))
                .experimentalParseSubtitlesDuringExtraction(false))
            .build()""",
     "live legacy DVB subtitle renderer")

# Keep extraction and rendering on the same legacy path for the live HTTP source.
s = s.replace(".experimentalParseSubtitlesDuringExtraction(true)",
              ".experimentalParseSubtitlesDuringExtraction(false)", 1)

main.write_text(s, encoding="utf-8")
print("Added independent live dropdowns for video quality, audio tracks and subtitles.")
