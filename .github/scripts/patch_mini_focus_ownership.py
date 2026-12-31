import os
from pathlib import Path

root = Path(os.environ.get("GRADLE_DIR") or os.environ["PROJECT_ROOT"])
p = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
s = p.read_text(encoding="utf-8")

old = """        nativePlayerContainer.descendantFocusability = ViewGroup.FOCUS_BLOCK_DESCENDANTS
        nativePlayerContainer.isFocusable = true
        nativePlayerContainer.clearFocus()
        webView.isFocusable = true"""
new = """        nativePlayerContainer.descendantFocusability = ViewGroup.FOCUS_BLOCK_DESCENDANTS
        // The mini-player is an overlay only; it must never be a D-pad focus target.
        nativePlayerContainer.clearFocus()
        nativePlayerContainer.isFocusable = false
        nativePlayerContainer.isFocusableInTouchMode = false
        webView.isFocusable = true"""
if old not in s:
    if new not in s:
        raise SystemExit("Could not locate mini-preview focus ownership block")
else:
    s = s.replace(old, new, 1)

# Re-enable native focus only when the user explicitly enters full-screen playback.
restore_anchor = """        nativePlayerContainer.isFocusable = true
        nativePlayerContainer.isFocusableInTouchMode = true
        nativePlayerContainer.requestFocus()"""
if restore_anchor not in s:
    raise SystemExit("Could not locate fullscreen focus restoration block")

p.write_text(s, encoding="utf-8")
print("Mini-player overlay removed from native D-pad focus chain; WebView owns page navigation.")
