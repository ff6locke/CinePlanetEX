import os
from pathlib import Path

root = Path(os.environ.get("GRADLE_DIR") or os.environ["PROJECT_ROOT"])
main = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
s = main.read_text(encoding="utf-8")
def once(old, new, label):
    global s
    if old not in s:
        raise SystemExit(f"Could not locate {label}")
    s = s.replace(old, new, 1)

once("""    private val liveCtrlBtns = mutableListOf<TextView>()
""",
     """    private val liveCtrlBtns = mutableListOf<TextView>()
    private var liveTrackPopup: android.widget.PopupMenu? = null
    private var liveTrackPopupOpen = false
""", "live track popup state")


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

replacement = '''    // Independent dropdown selectors for live video quality, audio and subtitles.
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

        val currentGroups = p.currentTracks.groups.filter { it.type == trackType }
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
                        val language = (format.language ?: "").takeIf { it.isNotBlank() && it != "und" } ?: "未知语言"
                        val channels = if (format.channelCount > 0) " · ${format.channelCount}ch" else ""
                        val label = "$language$channels"
                        addOption(label, group.isTrackSelected(i)) {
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
                        if (!group.isTrackSupported(i)) continue
                        val language = (format.language ?: "").takeIf { it.isNotBlank() && it != "und" } ?: "未知语言"
                        val label = language + (format.label?.let { " · $it" } ?: "")
                        addOption(label, group.isTrackSelected(i)) {
                            p.trackSelectionParameters = p.trackSelectionParameters.buildUpon()
                                .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, false)
                                .setOverrideForType(androidx.media3.common.TrackSelectionOverride(group.mediaTrackGroup, i))
                                .build()
                        }
                    }
                }
            }
        }

        if (actions.isEmpty()) {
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
    }

'''
s = s[:start] + replacement + s[end:]

once("""    private fun handleLiveFsKey(code: Int): Boolean {
        val menuOpen = liveMenuList?.visibility == View.VISIBLE""",
     """    private fun handleLiveFsKey(code: Int): Boolean {
        if (liveTrackPopupOpen) return false
        val menuOpen = liveMenuList?.visibility == View.VISIBLE""",
     "live popup DPAD dispatch")

main.write_text(s, encoding="utf-8")
print("Added independent live dropdowns for video quality, audio tracks and subtitles.")
