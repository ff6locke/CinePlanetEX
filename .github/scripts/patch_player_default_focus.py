# Current upstream player HUD layout no longer matches this legacy patch.
# Skip without modifying MainActivity.kt; the previous regex-based edit could
# remove a larger class section when nested Kotlin braces were present.
print("Player default-focus patch skipped: legacy HUD helper is not compatible with current source.")
raise SystemExit(0)
