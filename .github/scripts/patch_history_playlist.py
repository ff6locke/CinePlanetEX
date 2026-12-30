import os
from pathlib import Path

root = Path(os.environ["PROJECT_ROOT"])
main = root / "app/src/main/java/com/cineplanetex/oktv/MainActivity.kt"
html = root / "app/src/main/assets/index.html"
s = main.read_text(encoding="utf-8")
h = html.read_text(encoding="utf-8")

old_entry = '''                put("headers", headersJson ?: "")
                put("pos", pos)
                put("dur", dur)
                put("ts", System.currentTimeMillis())'''
new_entry = '''                put("headers", headersJson ?: "")
                if (playlistItems.length() > 1) {
                    put("playlist", org.json.JSONArray(playlistItems.toString()))
                    put("playlistIndex", currentPlaylistIndex)
                    put("baseTitle", currentVodBaseTitle)
                } else {
                    val previous = (0 until arr.length()).asSequence()
                        .mapNotNull { arr.optJSONObject(it) }
                        .firstOrNull { it.optString("key") == key }
                    if (previous?.optJSONArray("playlist") != null) {
                        put("playlist", org.json.JSONArray(previous.optJSONArray("playlist").toString()))
                        put("playlistIndex", previous.optInt("playlistIndex", 0))
                        put("baseTitle", previous.optString("baseTitle", title))
                    }
                }
                put("pos", pos)
                put("dur", dur)
                put("ts", System.currentTimeMillis())'''
if old_entry not in s:
    raise SystemExit("Could not find history entry fields to persist episode playlist")
s = s.replace(old_entry, new_entry, 1)

log_anchor = '''            prefs.edit().putString("items", newArr.toString()).apply()
        } catch (_: Exception) {}'''
log_replacement = '''            prefs.edit().putString("items", newArr.toString()).apply()
            netLog("HISTORY playlist saved key=$key episodes=\${playlistItems.length()} index=$currentPlaylistIndex")
        } catch (_: Exception) {}'''
if log_anchor not in s:
    raise SystemExit("Could not find history write completion point")
s = s.replace(log_anchor, log_replacement, 1)

fallback_anchor = '''        if (typeof window.OktvNative !== "undefined") {
            if (typeof window.OktvNative.setNativePreviewBounds === "function") {'''
fallback_replacement = '''        if (Array.isArray(item.playlist) && item.playlist.length > 1 &&
            typeof window.OktvNative !== "undefined" &&
            typeof window.OktvNative.playNativePlaylist === "function") {
          try {
            window.OktvNative.logNative("HISTORY restore saved playlist episodes=" + item.playlist.length +
              " index=" + Number(item.playlistIndex || 0));
          } catch (_) {}
          window.OktvNative.playNativePlaylist(
            JSON.stringify(item.playlist),
            Math.max(0, Math.min(item.playlist.length - 1, Number(item.playlistIndex || 0))),
            item.baseTitle || String(item.title || "").split(" · ")[0],
            item.headers || ""
          );
          return;
        }
        if (typeof window.OktvNative !== "undefined") {
            if (typeof window.OktvNative.setNativePreviewBounds === "function") {'''
if fallback_anchor not in h:
    raise SystemExit("Could not find history single-URL fallback insertion point")
h = h.replace(fallback_anchor, fallback_replacement, 1)

# Prefer the VOD snapshot that contains this exact episode URL before matching by title.
old_match = '''          let matchedVod = VOD_DATA.find(v => v && (norm(v.title) === norm(rawTitle) || norm(v.title) === norm(baseTitle) || (Array.isArray(v.episodes) && v.episodes.some(ep => ep && ep.url === item.url))));'''
new_match = '''          const hasHistoryEpisode = (v) => Array.isArray(v?.episodes) &&
            v.episodes.some(ep => ep && String(ep.url || "") === String(item.url || ""));
          let matchedVod = VOD_DATA.find(v => hasHistoryEpisode(v)) ||
            VOD_DATA.find(v => v && (norm(v.title) === norm(rawTitle) || norm(v.title) === norm(baseTitle)));'''
if old_match not in h:
    raise SystemExit("Could not find VOD history matching expression")
h = h.replace(old_match, new_match, 1)

old_snapshot = '''              matchedVod = vodMap[rawTitle] || vodMap[baseTitle] || Object.values(vodMap).find(v => v && (norm(v.title) === norm(baseTitle) || (Array.isArray(v.episodes) && v.episodes.some(ep => ep && ep.url === item.url)))) || null;'''
new_snapshot = '''              const snapshots = Object.values(vodMap);
              matchedVod = snapshots.find(v => hasHistoryEpisode(v)) ||
                vodMap[rawTitle] || vodMap[baseTitle] ||
                snapshots.find(v => v && norm(v.title) === norm(baseTitle)) || null;'''
if old_snapshot not in h:
    raise SystemExit("Could not find saved VOD snapshot matching expression")
h = h.replace(old_snapshot, new_snapshot, 1)

main.write_text(s, encoding="utf-8")
html.write_text(h, encoding="utf-8")
print("Saved complete VOD episode playlists in watch history and restored them on history fallback.")
