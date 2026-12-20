package com.oyuncevirmen.app

import android.graphics.Color
import android.os.Build
import android.os.Handler
import android.os.Looper
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONObject
import java.net.ConnectException
import java.net.SocketTimeoutException
import java.util.concurrent.TimeUnit

/** Bilgisayardan gelen çeviri sonucu. Koordinatlar width x height boyutundaki ekran görüntüsüne göredir. */
data class ScanResult(
    val width: Int,
    val height: Int,
    val items: List<Item>,
    val warning: String?,
    val live: Boolean
) {
    data class Item(
        val x: Int, val y: Int, val w: Int, val h: Int,
        val source: String, val text: String,
        val bg: Int, val fg: Int,
        val lines: Int = 1
    )

    companion object {
        fun parse(json: JSONObject): ScanResult {
            val arr = json.optJSONArray("items")
            val items = ArrayList<Item>()
            if (arr != null) {
                for (i in 0 until arr.length()) {
                    val o = arr.getJSONObject(i)
                    items.add(
                        Item(
                            x = o.getInt("x"), y = o.getInt("y"), w = o.getInt("w"), h = o.getInt("h"),
                            source = o.optString("source"), text = o.optString("text"),
                            bg = parseColor(o.optString("bg"), Color.BLACK),
                            fg = parseColor(o.optString("fg"), Color.WHITE),
                            lines = o.optInt("lines", 1)
                        )
                    )
                }
            }
            val warning = if (json.has("warning")) json.optString("warning") else null
            return ScanResult(json.optInt("width"), json.optInt("height"), items, warning, json.optBoolean("live"))
        }

        private fun parseColor(s: String, fallback: Int): Int =
            try { Color.parseColor(s) } catch (e: IllegalArgumentException) { fallback }
    }
}

/**
 * Bilgisayardaki programla olan tek bağlantı.
 * Bağlantı koparsa kendiliğinden yeniden bağlanmayı dener.
 * Tüm dinleyici çağrıları ana thread'de yapılır.
 */
object ServerLink {

    enum class State { DISCONNECTED, CONNECTING, CONNECTED }

    interface Listener {
        fun onStateChanged(state: State, message: String?) {}
        fun onCaptured() {}
        fun onResult(result: ScanResult) {}
        fun onError(message: String) {}
        /** Canlı mod: bilgisayar ekranı almadan önce çevirilerin bir an gizlenmesini istiyor. */
        fun onHide() {}
        /** Canlı modun bilgisayardaki durumu değişti. */
        fun onLiveState(on: Boolean, message: String?) {}
    }

    private val main = Handler(Looper.getMainLooper())
    private val client = OkHttpClient.Builder()
        .connectTimeout(5, TimeUnit.SECONDS)
        .readTimeout(0, TimeUnit.MILLISECONDS)
        .pingInterval(15, TimeUnit.SECONDS)
        .build()

    private val listeners = LinkedHashSet<Listener>()
    private var socket: WebSocket? = null
    private var url = ""
    private var wanted = false
    private var generation = 0

    var state = State.DISCONNECTED
        private set
    var message: String? = null
        private set

    private val reconnect = Runnable { if (wanted) open() }

    fun addListener(l: Listener) {
        listeners.add(l)
        l.onStateChanged(state, message)
    }

    fun removeListener(l: Listener) {
        listeners.remove(l)
    }

    fun connect(newUrl: String) {
        wanted = true
        url = newUrl.trim()
        open()
    }

    fun disconnect() {
        wanted = false
        main.removeCallbacks(reconnect)
        generation++
        socket?.close(1000, null)
        socket = null
        setState(State.DISCONNECTED, null)
    }

    /** Ekranın çevrilmesini ister. Bağlı değilse false döner. */
    fun requestScan(): Boolean {
        val s = socket ?: return false
        if (state != State.CONNECTED) return false
        return s.send("{\"cmd\":\"scan\"}")
    }

    fun setLive(on: Boolean, interval: Float): Boolean =
        send(JSONObject().put("cmd", "live").put("on", on).put("interval", interval.toDouble()).toString())

    fun sendHidden(): Boolean = send("{\"cmd\":\"hidden\"}")

    fun sendDrawn(): Boolean = send("{\"cmd\":\"drawn\"}")

    private fun send(text: String): Boolean {
        val s = socket ?: return false
        if (state != State.CONNECTED) return false
        return s.send(text)
    }

    private fun open() {
        main.removeCallbacks(reconnect)
        generation++
        val gen = generation
        socket?.cancel()
        socket = null

        val request = try {
            Request.Builder().url(url).build()
        } catch (e: IllegalArgumentException) {
            wanted = false
            setState(State.DISCONNECTED, "Adres geçersiz. ws://127.0.0.1:8765/ws gibi olmalı.")
            return
        }
        setState(State.CONNECTING, message)

        socket = client.newWebSocket(request, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                main.post {
                    if (gen != generation) return@post
                    setState(State.CONNECTED, null)
                    val hello = JSONObject()
                        .put("cmd", "hello")
                        .put("device", "${Build.MANUFACTURER} ${Build.MODEL}".trim())
                    webSocket.send(hello.toString())
                }
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                main.post { if (gen == generation) handle(text) }
            }

            override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                webSocket.close(1000, null)
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                main.post { if (gen == generation) lost("Bilgisayardaki program bağlantıyı kapattı.") }
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                main.post { if (gen == generation) lost(friendly(t)) }
            }
        })
    }

    private fun lost(why: String) {
        socket = null
        if (wanted) {
            setState(State.CONNECTING, why)
            main.postDelayed(reconnect, 2500)
        } else {
            setState(State.DISCONNECTED, why)
        }
    }

    private fun friendly(t: Throwable): String = when (t) {
        is ConnectException -> "Bilgisayara ulaşılamadı. Program açık ve kablo takılı mı?"
        is SocketTimeoutException -> "Bilgisayar cevap vermedi."
        else -> t.message ?: "Bağlantı hatası"
    }

    private fun handle(text: String) {
        val json = try { JSONObject(text) } catch (e: Exception) { return }
        when (json.optString("type")) {
            "captured" -> listeners.toList().forEach { it.onCaptured() }
            "result" -> {
                val result = try { ScanResult.parse(json) } catch (e: Exception) {
                    listeners.toList().forEach { it.onError("Gelen sonuç okunamadı.") }
                    return
                }
                listeners.toList().forEach { it.onResult(result) }
            }
            "hide" -> listeners.toList().forEach { it.onHide() }
            "live_state" -> {
                val on = json.optBoolean("on")
                val msg = if (json.has("message")) json.optString("message") else null
                listeners.toList().forEach { it.onLiveState(on, msg) }
            }
            "error" -> {
                val msg = json.optString("message", "Bilinmeyen hata")
                listeners.toList().forEach { it.onError(msg) }
            }
        }
    }

    private fun setState(s: State, msg: String?) {
        state = s
        message = msg
        listeners.toList().forEach { it.onStateChanged(s, msg) }
    }
}
