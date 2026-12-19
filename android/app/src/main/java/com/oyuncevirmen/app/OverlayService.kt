package com.oyuncevirmen.app

import android.animation.ValueAnimator
import android.annotation.SuppressLint
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.content.res.Configuration
import android.graphics.PixelFormat
import android.hardware.input.InputManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.provider.Settings
import android.view.Gravity
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.WindowManager
import android.widget.Toast
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import kotlin.math.hypot

/**
 * Oyunun üstünde duran yüzen düğmeyi ve çeviri katmanını yönetir.
 *
 * Dokunma akışı:
 *   1. Düğmeye dokunulur -> katman ve düğme gizlenir (ekran görüntüsüne girmesinler)
 *   2. Bilgisayardan tarama istenir
 *   3. Bilgisayar "ekranı aldım" deyince düğme yükleniyor olarak geri gelir
 *   4. Sonuç gelince çeviriler çizilir; tekrar dokununca kaybolur
 */
class OverlayService : Service(), ServerLink.Listener {

    companion object {
        private const val CHANNEL_ID = "ceviri_balonu"
        private const val NOTIFICATION_ID = 7
        private const val ACTION_STOP = "com.oyuncevirmen.app.STOP"

        var running = false
            private set

        fun start(context: Context) {
            ContextCompat.startForegroundService(context, Intent(context, OverlayService::class.java))
        }

        fun stop(context: Context) {
            context.stopService(Intent(context, OverlayService::class.java))
        }
    }

    private lateinit var wm: WindowManager
    private lateinit var prefs: Prefs
    private lateinit var layer: TranslationLayerView
    private lateinit var bubble: BubbleView
    private lateinit var layerParams: WindowManager.LayoutParams
    private lateinit var bubbleParams: WindowManager.LayoutParams

    private val handler = Handler(Looper.getMainLooper())
    private var waiting = false
    private var viewsAdded = false

    private val showBubbleAgain = Runnable { bubble.visibility = View.VISIBLE }
    private val scanTimeout = Runnable { failed("Bilgisayardan cevap gelmedi.") }
    private val autoHide = Runnable { clearTranslations() }
    private val resetError = Runnable { if (bubble.mode == BubbleView.Mode.ERROR) refreshIdle() }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        running = true
        prefs = Prefs(this)
        wm = getSystemService(WINDOW_SERVICE) as WindowManager

        startAsForeground()

        if (!Settings.canDrawOverlays(this)) {
            Toast.makeText(this, "Önce \"diğer uygulamaların üstünde göster\" iznini ver.", Toast.LENGTH_LONG).show()
            stopSelf()
            return
        }

        addLayer()
        addBubble()
        viewsAdded = true

        ServerLink.addListener(this)
        if (ServerLink.state == ServerLink.State.DISCONNECTED) {
            ServerLink.connect(prefs.serverUrl)
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            stopSelf()
            return START_NOT_STICKY
        }
        // Ayarlar değişmiş olabilir
        if (viewsAdded) layer.textScale = prefs.textScale
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        running = false
        handler.removeCallbacksAndMessages(null)
        ServerLink.removeListener(this)
        if (viewsAdded) {
            runCatching { wm.removeView(bubble) }
            runCatching { wm.removeView(layer) }
        }
        super.onDestroy()
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        if (!viewsAdded) return
        // Ekran döndü: eski koordinatlar artık geçersiz
        clearTranslations()
        handler.post { snapToEdge(animate = false) }
    }

    // ------------------------------------------------------------ pencereler

    private fun overlayType() = WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY

    private fun addLayer() {
        layer = TranslationLayerView(this).apply { textScale = prefs.textScale }
        layerParams = WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.MATCH_PARENT,
            overlayType(),
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or
                WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            // Android 12+: dokunmaların oyuna geçebilmesi için katman tam opak olamaz
            alpha = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                getSystemService(InputManager::class.java).maximumObscuringOpacityForTouch
            } else 1f
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
            } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
            }
        }
        wm.addView(layer, layerParams)
    }

    private fun bubbleSize() = (56 * resources.displayMetrics.density).toInt()
    private fun edgeMargin() = (6 * resources.displayMetrics.density).toInt()

    @SuppressLint("ClickableViewAccessibility")
    private fun addBubble() {
        bubble = BubbleView(this)
        val size = bubbleSize()
        val screen = realScreenSize(this)
        bubbleParams = WindowManager.LayoutParams(
            size, size, overlayType(),
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            x = if (prefs.bubbleX >= 0) prefs.bubbleX else screen.x - size - edgeMargin()
            y = if (prefs.bubbleY >= 0) prefs.bubbleY else screen.y / 3
        }
        wm.addView(bubble, bubbleParams)
        bubble.setOnTouchListener(BubbleTouch())
        handler.post { snapToEdge(animate = false) }
    }

    private inner class BubbleTouch : View.OnTouchListener {
        private val slop = ViewConfiguration.get(this@OverlayService).scaledTouchSlop
        private var downX = 0f
        private var downY = 0f
        private var startX = 0
        private var startY = 0
        private var moved = false
        private var longPressed = false
        private val longPress = Runnable {
            longPressed = true
            bubble.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
            Toast.makeText(this@OverlayService, "Çeviri balonu kapatıldı", Toast.LENGTH_SHORT).show()
            stopSelf()
        }

        override fun onTouch(v: View, e: MotionEvent): Boolean {
            when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    downX = e.rawX; downY = e.rawY
                    startX = bubbleParams.x; startY = bubbleParams.y
                    moved = false; longPressed = false
                    bubble.animate().scaleX(0.9f).scaleY(0.9f).setDuration(80).start()
                    handler.postDelayed(longPress, 700)
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = e.rawX - downX
                    val dy = e.rawY - downY
                    if (!moved && hypot(dx, dy) > slop) {
                        moved = true
                        handler.removeCallbacks(longPress)
                    }
                    if (moved) {
                        bubbleParams.x = startX + dx.toInt()
                        bubbleParams.y = startY + dy.toInt()
                        runCatching { wm.updateViewLayout(bubble, bubbleParams) }
                    }
                }
                MotionEvent.ACTION_UP -> {
                    handler.removeCallbacks(longPress)
                    bubble.animate().scaleX(1f).scaleY(1f).setDuration(80).start()
                    if (longPressed) return true
                    if (moved) snapToEdge(animate = true) else onBubbleTap()
                }
                MotionEvent.ACTION_CANCEL -> {
                    handler.removeCallbacks(longPress)
                    bubble.animate().scaleX(1f).scaleY(1f).setDuration(80).start()
                }
            }
            return true
        }
    }

    /** Düğmeyi en yakın kenara yaslar ve konumunu kaydeder. */
    private fun snapToEdge(animate: Boolean) {
        if (!viewsAdded) return
        val screen = realScreenSize(this)
        val size = bubbleSize()
        val margin = edgeMargin()
        val targetX = if (bubbleParams.x + size / 2 < screen.x / 2) margin else screen.x - size - margin
        bubbleParams.y = bubbleParams.y.coerceIn(margin, (screen.y - size - margin).coerceAtLeast(margin))

        fun moveTo(x: Int) {
            bubbleParams.x = x
            runCatching { wm.updateViewLayout(bubble, bubbleParams) }
        }

        if (animate) {
            ValueAnimator.ofInt(bubbleParams.x, targetX).apply {
                duration = 180
                addUpdateListener { moveTo(it.animatedValue as Int) }
                start()
            }
        } else {
            moveTo(targetX)
        }
        prefs.bubbleX = targetX
        prefs.bubbleY = bubbleParams.y
    }

    // ------------------------------------------------------------ çeviri akışı

    private fun onBubbleTap() {
        if (waiting) return
        if (layer.hasItems) {
            clearTranslations()
            return
        }
        if (ServerLink.state != ServerLink.State.CONNECTED) {
            Toast.makeText(this, "Bilgisayara bağlı değil. Bağlanmaya çalışıyorum...", Toast.LENGTH_SHORT).show()
            if (ServerLink.state == ServerLink.State.DISCONNECTED) ServerLink.connect(prefs.serverUrl)
            return
        }

        // Balonu gizle ki ekran görüntüsüne girmesin, bir kare bekleyip taramayı iste
        waiting = true
        layer.clear()
        bubble.mode = BubbleView.Mode.LOADING
        bubble.visibility = View.INVISIBLE
        handler.postDelayed({
            if (!ServerLink.requestScan()) {
                failed("İstek gönderilemedi, bağlantı kopmuş olabilir.")
                return@postDelayed
            }
            handler.postDelayed(showBubbleAgain, 4000)   // "captured" gelmezse bile geri gelsin
            handler.postDelayed(scanTimeout, 45000)
        }, 180)
    }

    private fun clearTranslations() {
        handler.removeCallbacks(autoHide)
        layer.clear()
        refreshIdle()
    }

    private fun refreshIdle() {
        bubble.mode = if (ServerLink.state == ServerLink.State.CONNECTED) BubbleView.Mode.IDLE else BubbleView.Mode.OFFLINE
    }

    private fun failed(message: String) {
        waiting = false
        handler.removeCallbacks(scanTimeout)
        handler.removeCallbacks(showBubbleAgain)
        bubble.visibility = View.VISIBLE
        bubble.mode = BubbleView.Mode.ERROR
        Toast.makeText(this, message, Toast.LENGTH_LONG).show()
        handler.removeCallbacks(resetError)
        handler.postDelayed(resetError, 2500)
    }

    override fun onStateChanged(state: ServerLink.State, message: String?) {
        if (!viewsAdded) return
        if (state != ServerLink.State.CONNECTED && waiting) {
            failed(message ?: "Bilgisayarla bağlantı koptu.")
        }
        if (!waiting && bubble.mode != BubbleView.Mode.SHOWING && bubble.mode != BubbleView.Mode.ERROR) {
            refreshIdle()
        }
        updateNotification()
    }

    override fun onCaptured() {
        handler.removeCallbacks(showBubbleAgain)
        bubble.visibility = View.VISIBLE
    }

    override fun onResult(result: ScanResult) {
        if (!waiting) return
        waiting = false
        handler.removeCallbacks(scanTimeout)
        handler.removeCallbacks(showBubbleAgain)
        bubble.visibility = View.VISIBLE

        if (result.items.isEmpty()) {
            refreshIdle()
            Toast.makeText(this, "Ekranda çevrilecek yazı bulunamadı.", Toast.LENGTH_SHORT).show()
            return
        }
        layer.textScale = prefs.textScale
        layer.show(result)
        bubble.mode = BubbleView.Mode.SHOWING
        result.warning?.let {
            Toast.makeText(this, "Çeviri yapılamadı, orijinal yazılar gösteriliyor: $it", Toast.LENGTH_LONG).show()
        }
        val sec = prefs.autoHideSec
        if (sec > 0) handler.postDelayed(autoHide, sec * 1000L)
    }

    override fun onError(message: String) {
        if (waiting) failed(message)
    }

    // ------------------------------------------------------------ bildirim

    private fun startAsForeground() {
        val nm = getSystemService(NotificationManager::class.java)
        if (nm.getNotificationChannel(CHANNEL_ID) == null) {
            nm.createNotificationChannel(
                NotificationChannel(CHANNEL_ID, "Çeviri balonu", NotificationManager.IMPORTANCE_LOW).apply {
                    description = "Çeviri balonu açıkken görünür."
                    setShowBadge(false)
                }
            )
        }
        val type = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE
        } else 0
        ServiceCompat.startForeground(this, NOTIFICATION_ID, buildNotification(), type)
    }

    private fun buildNotification(): android.app.Notification {
        val openApp = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )
        val stop = PendingIntent.getService(
            this, 1, Intent(this, OverlayService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )
        val text = when (ServerLink.state) {
            ServerLink.State.CONNECTED -> "Bilgisayara bağlı. Çevirmek için balona dokun."
            ServerLink.State.CONNECTING -> "Bilgisayara bağlanılıyor..."
            ServerLink.State.DISCONNECTED -> "Bilgisayara bağlı değil."
        }
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle("Çeviri balonu açık")
            .setContentText(text)
            .setContentIntent(openApp)
            .addAction(0, "Kapat", stop)
            .setOngoing(true)
            .setSilent(true)
            .build()
    }

    private fun updateNotification() {
        val nm = getSystemService(NotificationManager::class.java)
        runCatching { nm.notify(NOTIFICATION_ID, buildNotification()) }
    }
}
