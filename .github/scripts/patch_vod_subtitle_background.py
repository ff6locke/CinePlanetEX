import os
from pathlib import Path

root = Path(os.environ.get("GRADLE_DIR") or os.environ["PROJECT_ROOT"])
main = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
s = main.read_text(encoding="utf-8")

anchor = """            setShowBuffering(PlayerView.SHOW_BUFFERING_WHEN_PLAYING)
            (videoSurfaceView as? android.view.SurfaceView)?.setZOrderMediaOverlay(true)"""
replacement = """            setShowBuffering(PlayerView.SHOW_BUFFERING_WHEN_PLAYING)
            // VOD only: remove the opaque box behind each subtitle line while
            // retaining white text with a black outline for readability.
            subtitleView?.apply {
                setApplyEmbeddedStyles(false)
                setStyle(
                    androidx.media3.ui.CaptionStyleCompat(
                        Color.WHITE,
                        Color.TRANSPARENT,
                        Color.TRANSPARENT,
                        androidx.media3.ui.CaptionStyleCompat.EDGE_TYPE_OUTLINE,
                        Color.BLACK,
                        android.graphics.Typeface.DEFAULT
                    )
                )
            }
            (videoSurfaceView as? android.view.SurfaceView)?.setZOrderMediaOverlay(true)"""

if "VOD only: remove the opaque box behind each subtitle line" in s:
    print("VOD subtitle transparent-background styling already present; no change needed.")
elif anchor not in s:
    print("VOD subtitle background patch skipped: current PlayerView setup uses a different structure.")
else:
    s = s.replace(anchor, replacement, 1)
    main.write_text(s, encoding="utf-8")
    print("Removed per-line VOD subtitle background; live subtitle styling is unchanged.")
