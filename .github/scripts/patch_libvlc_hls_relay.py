import os
from pathlib import Path

root = Path(os.environ["PROJECT_ROOT"])
target = root / "app/src/main/java/com/cineplanetex/oktv/playback/CinePlanetHeaderRelay.kt"

relay = r'''package com.cineplanetex.oktv.playback

import android.util.Base64
import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStream
import java.net.HttpURLConnection
import java.net.InetAddress
import java.net.ServerSocket
import java.net.URL

// Local HTTP relay for LibVLC. HLS playlist references are rewritten so every
// child playlist, segment, audio rendition and key is fetched through this relay
// with the same source headers as the master playlist.
class CinePlanetHeaderRelay(private val log: (String) -> Unit = {}) {
    @Volatile private var server: ServerSocket? = null
    @Volatile private var upstream: String = ""
    @Volatile private var upstreamHeaders: Map<String, String> = emptyMap()

    @Synchronized
    fun ensureStarted(): Int {
        server?.let { return it.localPort }
        val socket = ServerSocket(0, 32, InetAddress.getByName("127.0.0.1"))
        server = socket
        Thread {
            while (!socket.isClosed) {
                try {
                    val client = socket.accept()
                    Thread { handle(client) }.apply {
                        isDaemon = true
                        name = "cp-relay-client"
                        start()
                    }
                } catch (_: Exception) {
                    break
                }
            }
        }.apply {
            isDaemon = true
            name = "cp-relay"
            start()
        }
        return socket.localPort
    }

    private fun encodeUrl(url: String): String =
        Base64.encodeToString(url.toByteArray(Charsets.UTF_8), Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING)

    private fun decodeUrl(value: String): String =
        String(Base64.decode(value, Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING), Charsets.UTF_8)

    private fun proxyUrl(url: String, port: Int): String = "http://127.0.0.1:$port/stream/${encodeUrl(url)}"

    fun setSource(url: String, headers: Map<String, String>): String {
        upstream = url
        upstreamHeaders = LinkedHashMap(headers)
        val port = ensureStarted()
        log("source ${url.take(140)} headers=${headers.keys}")
        return proxyUrl(url, port)
    }

    @Synchronized
    fun stop() {
        try { server?.close() } catch (_: Exception) {}
        server = null
        upstream = ""
        upstreamHeaders = emptyMap()
    }

    private fun handle(client: java.net.Socket) {
        client.use { socket ->
            var responseStarted = false
            var connection: HttpURLConnection? = null
            try {
                val reader = BufferedReader(InputStreamReader(socket.getInputStream(), Charsets.ISO_8859_1))
                val requestLine = reader.readLine() ?: return
                val parts = requestLine.split(' ')
                val method = parts.getOrNull(0)?.uppercase() ?: "GET"
                val requestTarget = parts.getOrNull(1) ?: ""
                var range: String? = null
                while (true) {
                    val line = reader.readLine() ?: break
                    if (line.isEmpty()) break
                    if (line.startsWith("Range:", true)) range = line.substringAfter(':').trim()
                }

                val token = requestTarget.substringBefore('?').substringAfterLast('/')
                val target = try { decodeUrl(token) } catch (_: Exception) { "" }
                if (target.isBlank() || !(target.startsWith("http://", true) || target.startsWith("https://", true))) {
                    writeError(socket.getOutputStream(), 400, "Bad Request")
                    responseStarted = true
                    return
                }

                log("request method=$method range=${range ?: "none"} target=${target.take(120)}")
                val conn = (URL(target).openConnection() as HttpURLConnection)
                connection = conn
                conn.instanceFollowRedirects = true
                conn.connectTimeout = 15000
                conn.readTimeout = 120000
                conn.requestMethod = if (method == "HEAD") "HEAD" else "GET"

                val blocked = setOf("host", "connection", "proxy-connection", "content-length", "transfer-encoding", "accept-encoding", "range")
                for ((name, value) in upstreamHeaders) {
                    if (name.isNotBlank() && value.isNotBlank() && !blocked.contains(name.lowercase())) {
                        conn.setRequestProperty(name, value)
                    }
                }
                conn.setRequestProperty("Accept-Encoding", "identity")
                if (!range.isNullOrBlank()) conn.setRequestProperty("Range", range)

                val code = conn.responseCode
                val finalUrl = conn.url.toString()
                val contentType = conn.contentType.orEmpty()
                val isPlaylist = contentType.contains("mpegurl", true) ||
                    finalUrl.substringBefore('?').endsWith(".m3u8", true) ||
                    target.substringBefore('?').endsWith(".m3u8", true)

                if (isPlaylist && method != "HEAD" && code in 200..299) {
                    val body = conn.inputStream.use { it.readBytes() }
                    val text = String(body, Charsets.UTF_8)
                    val rewritten = rewritePlaylist(text, finalUrl, socket.localPort)
                    val bytes = rewritten.toByteArray(Charsets.UTF_8)
                    val out = socket.getOutputStream()
                    writeStatus(out, code, conn.responseMessage ?: "OK")
                    out.write("Content-Type: application/vnd.apple.mpegurl; charset=utf-8\r\n".toByteArray(Charsets.ISO_8859_1))
                    conn.getHeaderField("Cache-Control")?.let { out.write("Cache-Control: $it\r\n".toByteArray(Charsets.ISO_8859_1)) }
                    out.write("Content-Length: ${bytes.size}\r\nConnection: close\r\n\r\n".toByteArray(Charsets.ISO_8859_1))
                    responseStarted = true
                    out.write(bytes)
                    out.flush()
                    log("playlist rewritten bytes=${bytes.size} url=${finalUrl.take(120)}")
                } else {
                    val out = socket.getOutputStream()
                    writeStatus(out, code, conn.responseMessage ?: "")
                    for (name in listOf("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges", "Last-Modified", "ETag", "Cache-Control", "Expires", "Content-Disposition")) {
                        conn.getHeaderField(name)?.let { value ->
                            out.write("$name: $value\r\n".toByteArray(Charsets.ISO_8859_1))
                        }
                    }
                    out.write("Connection: close\r\n\r\n".toByteArray(Charsets.ISO_8859_1))
                    responseStarted = true
                    if (method != "HEAD") {
                        val input = if (code >= 400) conn.errorStream else conn.inputStream
                        input?.use { it.copyTo(out, 64 * 1024) }
                    }
                    out.flush()
                    log("upstream code=$code type=$contentType url=${finalUrl.take(120)}")
                }
            } catch (error: Exception) {
                log("relay error ${error.javaClass.simpleName}: ${error.message?.take(160)}")
                if (!responseStarted) {
                    try { writeError(socket.getOutputStream(), 502, "Bad Gateway") } catch (_: Exception) {}
                }
            } finally {
                try { connection?.disconnect() } catch (_: Exception) {}
            }
        }
    }

    private fun rewritePlaylist(source: String, baseUrl: String, port: Int): String {
        val uriAttribute = Regex("""(?i)URI=(["'])(.*?)\\1""")
        return source.lineSequence().joinToString("\n") { original ->
            var line = original
            line = uriAttribute.replace(line) { match ->
                val quote = match.groupValues[1]
                val child = match.groupValues[2]
                val resolved = resolveChild(baseUrl, child)
                if (resolved == child) match.value else "URI=$quote${proxyUrl(resolved, port)}$quote"
            }
            val trimmed = line.trim()
            if (trimmed.isNotEmpty() && !trimmed.startsWith("#")) {
                val resolved = resolveChild(baseUrl, trimmed)
                if (resolved == trimmed) line else line.replace(trimmed, proxyUrl(resolved, port))
            } else line
        }
    }

    private fun resolveChild(baseUrl: String, child: String): String {
        val value = child.trim()
        if (value.isBlank() || value.startsWith("data:", true) || value.startsWith("skd:", true) ||
            value.startsWith("urn:", true) || value.startsWith("http://127.0.0.1:", true) && value.contains("/stream/")) {
            return value
        }
        return try { URL(URL(baseUrl), value).toString() } catch (_: Exception) { value }
    }

    private fun writeStatus(out: OutputStream, code: Int, message: String) {
        val safeMessage = message.replace("\r", "").replace("\n", "")
        out.write("HTTP/1.1 $code $safeMessage\r\n".toByteArray(Charsets.ISO_8859_1))
    }

    private fun writeError(out: OutputStream, code: Int, message: String) {
        val body = message.toByteArray(Charsets.UTF_8)
        writeStatus(out, code, message)
        out.write("Content-Type: text/plain; charset=utf-8\r\nContent-Length: ${body.size}\r\nConnection: close\r\n\r\n".toByteArray(Charsets.ISO_8859_1))
        out.write(body)
        out.flush()
    }
}
'''

target.write_text(relay, encoding="utf-8")
print(f"Installed HLS-aware LibVLC relay: {target}")
