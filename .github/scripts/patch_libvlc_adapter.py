import re
import os
from pathlib import Path

root = Path(os.environ["PROJECT_ROOT"])
package_dir = root / "app/src/main/java/com/cineplanetex/oktv/playback"
package_dir.mkdir(parents=True, exist_ok=True)

engine_path = package_dir / "CinePlanetLibVlcEngine.kt"
engine = engine_path.read_text(encoding="utf-8")

fields_old = """    private var attachedLayout: VLCVideoLayout? = null
    private var released = false
"""
fields_new = """    private var attachedLayout: VLCVideoLayout? = null
    private var released = false
    @Volatile private var buffering = true
    @Volatile private var started = false
    @Volatile private var ended = false
    @Volatile private var pendingStartPositionMs = 0L
"""
if fields_old in engine:
    engine = engine.replace(fields_old, fields_new, 1)
elif "private var pendingStartPositionMs" not in engine:
    raise SystemExit("Could not locate LibVLC engine state fields")

open_old = """        // VLC may ignore setTime before the stream reaches Playing.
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
"""
open_new = """        // Keep one permanent event listener so the Media3 adapter can mirror real VLC state.
        pendingStartPositionMs = startPositionMs.coerceAtLeast(0L)
        buffering = true
        started = false
        ended = false
        mediaPlayer.setEventListener(object : MediaPlayer.EventListener {
            override fun onEvent(event: MediaPlayer.Event) {
                when (event.type) {
                    MediaPlayer.Event.Opening -> buffering = true
                    MediaPlayer.Event.Buffering -> {
                        // LibVLC also emits Buffering callbacks during playback.
                        // Do not leave the UI stuck in BUFFERING after the first Playing event.
                        val percent = event.buffering
                        buffering = !started && percent < 100f
                        android.util.Log.d("CinePlanetVLC", "VLC_BUFFERING percent=$percent started=$started loading=$buffering")
                    }
                    MediaPlayer.Event.Playing -> {
                        buffering = false
                        started = true
                        playbackRequested = true
                        ended = false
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
                        playbackRequested = false
                        ended = true
                    }
                    MediaPlayer.Event.Stopped, MediaPlayer.Event.EncounteredError -> {
                        buffering = false
                    }
                }
            }
        })
        mediaPlayer.play()
"""
if open_old in engine:
    engine = engine.replace(open_old, open_new, 1)
elif "MediaPlayer.Event.Vout" not in engine or "MediaPlayer.Event.Playing" not in engine:
    raise SystemExit("Could not locate the LibVLC video-output/start event listener")

method_pattern = r"    fun isPlaying\(\): Boolean = !released && [^\n]+\n"
method_match = re.search(method_pattern, engine)
if method_match:
    method_new = method_match.group(0) + """    fun hasStarted(): Boolean = !released && started
    fun hasEnded(): Boolean = !released && ended
"""
    engine = engine[:method_match.start()] + method_new + engine[method_match.end():]
elif "fun hasStarted()" not in engine or "fun hasEnded()" not in engine:
    raise SystemExit("Could not locate LibVLC isPlaying method for state getters")

engine_path.write_text(engine, encoding="utf-8")

adapter = r'''package com.cineplanetex.oktv.playback

import android.os.Handler
import android.os.Looper
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.Player
import androidx.media3.common.SimpleBasePlayer
import androidx.media3.common.util.UnstableApi
import com.google.common.util.concurrent.Futures
import com.google.common.util.concurrent.ListenableFuture

/**
 * Media3-facing control/state adapter for the existing LibVLC engine.
 *
 * The VLCVideoLayout remains the video output. This class exposes the same VLC session
 * as a Media3 Player so PlayerView and Media3-based controls can issue commands and
 * observe a single timeline instead of talking to a stopped ExoPlayer instance.
 */
@UnstableApi
class CinePlanetLibVlcPlayerAdapter(
    private val engine: CinePlanetLibVlcEngine,
    looper: Looper = Looper.getMainLooper()
) : SimpleBasePlayer(looper) {

    private val handler = Handler(looper)
    private val mediaItem = MediaItem.Builder()
        .setMediaId("cineplanet-libvlc-session")
        .build()

    @Volatile private var playWhenReady = true
    @Volatile private var prepared = true
    @Volatile private var releasedByPlayerView = false

    private val availableCommands = Player.Commands.Builder()
        .addAll(
            Player.COMMAND_PLAY_PAUSE,
            Player.COMMAND_PREPARE,
            Player.COMMAND_STOP,
            Player.COMMAND_SEEK_IN_CURRENT_MEDIA_ITEM,
            Player.COMMAND_SEEK_BACK,
            Player.COMMAND_SEEK_FORWARD,
            Player.COMMAND_GET_CURRENT_MEDIA_ITEM,
            Player.COMMAND_GET_TIMELINE,
            Player.COMMAND_GET_METADATA
        )
        .build()

    private val refreshState = object : Runnable {
        override fun run() {
            if (releasedByPlayerView) return
            invalidateState()
            handler.postDelayed(this, 250L)
        }
    }

    init {
        handler.post(refreshState)
    }

    override fun getState(): State {
        val durationMs = engine.durationMs()
        val playbackState = when {
            engine.hasEnded() -> Player.STATE_ENDED
            // VLC can emit transient Buffering events while the video continues rendering.
            // After the first Playing event, keep the existing player UI READY and suppress
            // the false-positive center spinner; initial startup still reports BUFFERING.
            engine.hasStarted() -> Player.STATE_READY
            else -> Player.STATE_BUFFERING
        }
        val item = MediaItemData.Builder("cineplanet-libvlc-session")
            .setMediaItem(mediaItem)
            .setIsSeekable(durationMs > 0L)
            .setDurationUs(if (durationMs > 0L) durationMs * 1000L else C.TIME_UNSET)
            .build()

        return State.Builder()
            .setAvailableCommands(availableCommands)
            .setPlayWhenReady(
                playWhenReady,
                Player.PLAY_WHEN_READY_CHANGE_REASON_USER_REQUEST
            )
            .setPlaybackState(if (prepared) playbackState else Player.STATE_IDLE)
            .setIsLoading(false)
            .setPlaylist(listOf(item))
            .setCurrentMediaItemIndex(0)
            .setContentPositionMs(engine.currentTimeMs())
            .setSeekBackIncrementMs(10_000L)
            .setSeekForwardIncrementMs(10_000L)
            .build()
    }

    override fun handleSetPlayWhenReady(playWhenReady: Boolean): ListenableFuture<*> {
        this.playWhenReady = playWhenReady
        if (playWhenReady) {
            prepared = true
            engine.play()
        } else {
            engine.pause()
        }
        return Futures.immediateVoidFuture()
    }

    override fun handlePrepare(): ListenableFuture<*> {
        prepared = true
        playWhenReady = true
        engine.play()
        return Futures.immediateVoidFuture()
    }

    override fun handleStop(): ListenableFuture<*> {
        playWhenReady = false
        prepared = false
        engine.pause()
        return Futures.immediateVoidFuture()
    }

    override fun handleSeek(
        mediaItemIndex: Int,
        positionMs: Long,
        seekCommand: Int
    ): ListenableFuture<*> {
        if (mediaItemIndex == 0) {
            val target = if (positionMs == C.TIME_UNSET) 0L else positionMs.coerceAtLeast(0L)
            // PlayerView's rewind and fast-forward buttons both arrive here. Mark the
            // seek transition before issuing setTime so the adapter refreshes at target.
            engine.noteSeekStarted(target)
            engine.seekTo(target)
            handler.post { invalidateState() }
            android.util.Log.i("CinePlanetVLC", "VLC_ADAPTER seek command=$seekCommand target=$target")
        }
        return Futures.immediateVoidFuture()
    }

    override fun handleRelease(): ListenableFuture<*> {
        releasedByPlayerView = true
        handler.removeCallbacks(refreshState)
        // MainActivity owns and releases the LibVLC engine; PlayerView must not release it.
        return Futures.immediateVoidFuture()
    }
}
'''
adapter_path = package_dir / "CinePlanetLibVlcPlayerAdapter.kt"
adapter_path.write_text(adapter, encoding="utf-8")
print(f"Created {adapter_path}")
print(f"Updated LibVLC state events in {engine_path}")
