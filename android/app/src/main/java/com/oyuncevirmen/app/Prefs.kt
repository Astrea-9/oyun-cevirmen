package com.oyuncevirmen.app

import android.content.Context
import android.graphics.Point
import android.os.Build
import android.view.WindowManager

class Prefs(context: Context) {
    private val sp = context.getSharedPreferences("ayarlar", Context.MODE_PRIVATE)

    var serverUrl: String
        get() = sp.getString("server_url", DEFAULT_URL) ?: DEFAULT_URL
        set(v) = sp.edit().putString("server_url", v).apply()

    /** Çeviri yazılarının boyut çarpanı (0.7 - 1.5). */
    var textScale: Float
        get() = sp.getFloat("text_scale", 1f)
        set(v) = sp.edit().putFloat("text_scale", v).apply()

    /** Çeviriler kaç saniye sonra kendiliğinden kaybolsun; 0 = kapalı. */
    var autoHideSec: Int
        get() = sp.getInt("auto_hide", 0)
        set(v) = sp.edit().putInt("auto_hide", v).apply()

    /** true: canlı çeviri, false: dokununca çevir. */
    var liveMode: Boolean
        get() = sp.getBoolean("live_mode", false)
        set(v) = sp.edit().putBoolean("live_mode", v).apply()

    /** Canlı modda iki tarama arasındaki en kısa süre (saniye). */
    var liveInterval: Float
        get() = sp.getFloat("live_interval", 2.5f)
        set(v) = sp.edit().putFloat("live_interval", v).apply()

    var bubbleX: Int
        get() = sp.getInt("bubble_x", -1)
        set(v) = sp.edit().putInt("bubble_x", v).apply()

    var bubbleY: Int
        get() = sp.getInt("bubble_y", -1)
        set(v) = sp.edit().putInt("bubble_y", v).apply()

    companion object {
        const val DEFAULT_URL = "ws://127.0.0.1:8765/ws"
    }
}

/** Durum ve gezinme çubukları dahil, ekranın gerçek piksel boyutu (o anki yönüyle). */
fun realScreenSize(context: Context): Point {
    val wm = context.getSystemService(Context.WINDOW_SERVICE) as WindowManager
    return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
        val b = wm.maximumWindowMetrics.bounds
        Point(b.width(), b.height())
    } else {
        val p = Point()
        @Suppress("DEPRECATION")
        wm.defaultDisplay.getRealSize(p)
        p
    }
}
