import os
from pathlib import Path

root = Path(os.environ.get("GRADLE_DIR") or os.environ["PROJECT_ROOT"])
main = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
s = main.read_text(encoding="utf-8")

helper = r"""
@androidx.media3.common.util.UnstableApi
private class CineDvbSubtitleReader(
    private val subtitleInfos: List<androidx.media3.extractor.ts.TsPayloadReader.DvbSubtitleInfo>
) : androidx.media3.extractor.ts.ElementaryStreamReader {
    private val outputs = arrayOfNulls<androidx.media3.extractor.TrackOutput>(subtitleInfos.size)
    private var writingSample = false
    private var bytesToCheck = 2
    private var sampleBytesWritten = 0
    private var sampleTimeUs = androidx.media3.common.C.TIME_UNSET
    private var acceptedPackets = 0L
    private var rejectedPackets = 0L

    override fun seek() {
        writingSample = false
        sampleTimeUs = androidx.media3.common.C.TIME_UNSET
    }

    override fun createTracks(
        extractorOutput: androidx.media3.extractor.ExtractorOutput,
        idGenerator: androidx.media3.extractor.ts.TsPayloadReader.TrackIdGenerator
    ) {
        subtitleInfos.forEachIndexed { index, info ->
            idGenerator.generateNewId()
            outputs[index] = extractorOutput.track(idGenerator.trackId, androidx.media3.common.C.TRACK_TYPE_TEXT)
            outputs[index]?.format(
                androidx.media3.common.Format.Builder()
                    .setId(idGenerator.formatId)
                    .setContainerMimeType(androidx.media3.common.MimeTypes.VIDEO_MP2T)
                    .setSampleMimeType(androidx.media3.common.MimeTypes.APPLICATION_DVBSUBS)
                    .setInitializationData(listOf(info.initializationData))
                    .setLanguage(info.language)
                    .build()
            )
        }
    }

    // Compatibility: some IPTV HLS encoders omit PES data_alignment_indicator.
    // Accept the packet only after verifying DVB data_identifier=0x20 and stream_id=0x00.
    override fun packetStarted(pesTimeUs: Long, flags: Int) {
        writingSample = true
        sampleTimeUs = pesTimeUs
        sampleBytesWritten = 0
        bytesToCheck = 2
    }

    override fun packetFinished() {
        if (writingSample && sampleTimeUs != androidx.media3.common.C.TIME_UNSET) {
            outputs.forEach { output ->
                output?.sampleMetadata(
                    sampleTimeUs,
                    androidx.media3.common.C.BUFFER_FLAG_KEY_FRAME,
                    sampleBytesWritten,
                    0,
                    null
                )
            }
            acceptedPackets++
            writingSample = false
        }
    }

    override fun consume(data: androidx.media3.common.util.ParsableByteArray) {
        if (!writingSample) return
        if (bytesToCheck == 2 && !checkNextByte(data, 0x20)) return
        if (bytesToCheck == 1 && !checkNextByte(data, 0x00)) return
        val position = data.position
        val available = data.bytesLeft()
        outputs.forEach { output ->
            data.setPosition(position)
            output?.sampleData(data, available)
        }
        sampleBytesWritten += available
    }

    private fun checkNextByte(data: androidx.media3.common.util.ParsableByteArray, expected: Int): Boolean {
        if (data.bytesLeft() == 0) return false
        if (data.readUnsignedByte() != expected) {
            writingSample = false
            rejectedPackets++
        }
        bytesToCheck--
        return writingSample
    }
}

@androidx.media3.common.util.UnstableApi
private class CineDvbHlsExtractorFactory : androidx.media3.exoplayer.hls.HlsExtractorFactory {
    private val fallback = androidx.media3.exoplayer.hls.DefaultHlsExtractorFactory().apply {
        experimentalParseSubtitlesDuringExtraction(false)
    }

    override fun createExtractor(
        uri: android.net.Uri,
        format: androidx.media3.common.Format,
        muxedCaptionFormats: List<androidx.media3.common.Format>?,
        timestampAdjuster: androidx.media3.common.util.TimestampAdjuster,
        responseHeaders: Map<String, List<String>>,
        sniffingExtractorInput: androidx.media3.extractor.ExtractorInput,
        playerId: androidx.media3.exoplayer.analytics.PlayerId
    ): androidx.media3.exoplayer.hls.HlsMediaChunkExtractor {
        val byMime = androidx.media3.common.FileTypes.inferFileTypeFromMimeType(format.sampleMimeType)
        val byHeaders = androidx.media3.common.FileTypes.inferFileTypeFromResponseHeaders(responseHeaders)
        val byUri = androidx.media3.common.FileTypes.inferFileTypeFromUri(uri)
        if (byMime != androidx.media3.common.FileTypes.TS &&
            byHeaders != androidx.media3.common.FileTypes.TS &&
            byUri != androidx.media3.common.FileTypes.TS) {
            return fallback.createExtractor(uri, format, muxedCaptionFormats, timestampAdjuster, responseHeaders, sniffingExtractorInput, playerId)
        }

        val standardFactory = androidx.media3.extractor.ts.DefaultTsPayloadReaderFactory()
        val payloadFactory = object : androidx.media3.extractor.ts.TsPayloadReader.Factory {
            override fun createInitialPayloadReaders(): android.util.SparseArray<androidx.media3.extractor.ts.TsPayloadReader> =
                standardFactory.createInitialPayloadReaders()

            override fun createPayloadReader(
                streamType: Int,
                esInfo: androidx.media3.extractor.ts.TsPayloadReader.EsInfo
            ): androidx.media3.extractor.ts.TsPayloadReader? {
                return if (streamType == 0x59 && esInfo.dvbSubtitleInfos.isNotEmpty()) {
                    androidx.media3.extractor.ts.PesReader(CineDvbSubtitleReader(esInfo.dvbSubtitleInfos))
                } else {
                    standardFactory.createPayloadReader(streamType, esInfo)
                }
            }
        }
        val extractor = androidx.media3.extractor.ts.TsExtractor(
            androidx.media3.extractor.ts.TsExtractor.MODE_HLS,
            androidx.media3.extractor.ts.TsExtractor.FLAG_EMIT_RAW_SUBTITLE_DATA,
            androidx.media3.extractor.text.SubtitleParser.Factory.UNSUPPORTED,
            timestampAdjuster,
            payloadFactory,
            androidx.media3.extractor.ts.TsExtractor.DEFAULT_TIMESTAMP_SEARCH_BYTES
        )
        sniffingExtractorInput.resetPeekPosition()
        if (extractor.sniff(sniffingExtractorInput)) {
            sniffingExtractorInput.resetPeekPosition()
            return androidx.media3.exoplayer.hls.BundledHlsMediaChunkExtractor(extractor, format, timestampAdjuster)
        }
        sniffingExtractorInput.resetPeekPosition()
        return fallback.createExtractor(uri, format, muxedCaptionFormats, timestampAdjuster, responseHeaders, sniffingExtractorInput, playerId)
    }
}
"""

marker = "class MainActivity"
if "private class CineDvbSubtitleReader" not in s:
    idx = s.find(marker)
    if idx < 0:
        raise SystemExit("Could not locate MainActivity declaration for DVB compatibility reader")
    s = s[:idx] + helper + "\n" + s[idx:]

old = """                        val liveSourceFactory = androidx.media3.exoplayer.source.DefaultMediaSourceFactory(liveHttpFactory)
                            .experimentalParseSubtitlesDuringExtraction(false)
                        p.setMediaSource(liveSourceFactory.createMediaSource(item))"""
new = """                        val liveMediaSource = if (detectedMime == androidx.media3.common.MimeTypes.APPLICATION_M3U8) {
                            // HLS TS DVB compatibility: Media3's stock DvbSubtitleReader silently
                            // drops every PES packet when data_alignment_indicator is absent.
                            // Our reader accepts only packets with the DVB 0x20 0x00 payload prefix.
                            androidx.media3.exoplayer.hls.HlsMediaSource.Factory(liveHttpFactory)
                                .setExtractorFactory(CineDvbHlsExtractorFactory())
                                .experimentalParseSubtitlesDuringExtraction(false)
                                .createMediaSource(item)
                        } else {
                            androidx.media3.exoplayer.source.DefaultMediaSourceFactory(liveHttpFactory)
                                .experimentalParseSubtitlesDuringExtraction(false)
                                .createMediaSource(item)
                        }
                        p.setMediaSource(liveMediaSource)"""
if old in s:
    s = s.replace(old, new, 1)
elif "CineDvbHlsExtractorFactory()" not in s:
    raise SystemExit("Could not locate live MediaSourceFactory creation block")

main.write_text(s, encoding="utf-8")
print("Added HLS TS DVB reader compatibility path with strict DVB payload-header validation.")
