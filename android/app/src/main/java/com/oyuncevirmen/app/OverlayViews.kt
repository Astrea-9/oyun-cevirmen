package com.oyuncevirmen.app

import android.animation.ValueAnimator
import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Typeface
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import android.view.View
import android.view.animation.LinearInterpolator

/**
 * Tam ekran, dokunmaları geçiren katman.
 * Her çeviriyi orijinal yazının yerine, o bölgenin arka plan rengiyle çizer.
 */
@SuppressLint("ViewConstructor")
class TranslationLayerView(context: Context) : View(context) {

    private var result: ScanResult? = null
    var textScale = 1f

    private val density = resources.displayMetrics.density
    private val bgPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val textPaint = TextPaint(Paint.ANTI_ALIAS_FLAG).apply {
        typeface = Typeface.create(Typeface.DEFAULT, Typeface.BOLD)
        textAlign = Paint.Align.CENTER
    }
    private val loc = IntArray(2)
    private val rect = RectF()

    val hasItems: Boolean get() = result?.items?.isNotEmpty() == true

    fun show(r: ScanResult) {
        result = r
        invalidate()
    }

    fun clear() {
        result = null
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        val r = result ?: return
        if (r.width <= 0 || r.height <= 0) return

        // Ekran görüntüsü koordinatlarını bu pencerenin koordinatlarına çevir
        val screen = realScreenSize(context)
        getLocationOnScreen(loc)
        val sx = screen.x.toFloat() / r.width
        val sy = screen.y.toFloat() / r.height
        val minSize = 8f * density
        val pad = 3f * density
        val radius = 4f * density

        for (item in r.items) {
            val left = item.x * sx - loc[0]
            val top = item.y * sy - loc[1]
            val w = item.w * sx
            val h = item.h * sy

            if (item.lines > 1) {
                drawParagraph(canvas, item, left, top, w, h, pad, radius, minSize)
                continue
            }

            // Önce yazıyı kutuya sığacak boyuta getir, sonra kullanıcının çarpanını uygula
            var size = h * 0.78f
            textPaint.textSize = size
            while (size > minSize && textPaint.measureText(item.text) > w) {
                size *= 0.92f
                textPaint.textSize = size
            }
            textPaint.textSize = (size * textScale).coerceAtLeast(minSize)

            val tw = textPaint.measureText(item.text)
            val cx = left + w / 2
            val extraH = (textPaint.textSize - h * 0.78f).coerceAtLeast(0f) / 2
            rect.set(
                minOf(left, cx - tw / 2 - pad),
                top - pad / 2 - extraH,
                maxOf(left + w, cx + tw / 2 + pad),
                top + h + pad / 2 + extraH
            )
            bgPaint.color = item.bg
            canvas.drawRoundRect(rect, radius, radius, bgPaint)

            textPaint.color = item.fg
            val fm = textPaint.fontMetrics
            val baseline = top + h / 2 - (fm.ascent + fm.descent) / 2
            canvas.drawText(item.text, cx, baseline, textPaint)
        }
    }
}

/** Birleştirilmiş çok satırlı paragrafı kutuya sığacak şekilde sarıp çizer. */
private fun TranslationLayerView.drawParagraph(
    canvas: Canvas, item: ScanResult.Item,
    left: Float, top: Float, w: Float, h: Float,
    pad: Float, radius: Float, minSize: Float
) {
    val paint = TextPaint(Paint.ANTI_ALIAS_FLAG).apply {
        typeface = Typeface.create(Typeface.DEFAULT, Typeface.BOLD)
        color = item.fg
    }
    val width = (w - 2 * pad).toInt().coerceAtLeast(10)
    var size = (h / item.lines) * 0.78f
    var layout: StaticLayout
    while (true) {
        paint.textSize = size
        layout = StaticLayout.Builder.obtain(item.text, 0, item.text.length, paint, width)
            .setAlignment(Layout.Alignment.ALIGN_CENTER)
            .build()
        if (layout.height <= h || size <= minSize) break
        size *= 0.93f
    }
    val boxH = maxOf(h, layout.height.toFloat() + pad)
    val boxTop = top - (boxH - h) / 2
    val bg = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = item.bg }
    canvas.drawRoundRect(left - pad / 2, boxTop, left + w + pad / 2, boxTop + boxH, radius, radius, bg)
    canvas.save()
    canvas.translate(left + pad, boxTop + (boxH - layout.height) / 2)
    layout.draw(canvas)
    canvas.restore()
}

/** Yüzen yuvarlak düğme. Durumuna göre rengi ve simgesi değişir. */
@SuppressLint("ViewConstructor")
class BubbleView(context: Context) : View(context) {

    enum class Mode { IDLE, LOADING, SHOWING, ERROR, OFFLINE, LIVE, PAUSED }

    var mode = Mode.IDLE
        set(value) {
            field = value
            if (value == Mode.LOADING) spinner.start() else spinner.cancel()
            invalidate()
        }

    private val density = resources.displayMetrics.density
    private val brand = Color.parseColor("#5B5BD6")
    private val circle = Paint(Paint.ANTI_ALIAS_FLAG)
    private val shadow = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.argb(60, 0, 0, 0) }
    private val stroke = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.WHITE
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
        strokeWidth = 3f * density
    }
    private val label = TextPaint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.WHITE
        textAlign = Paint.Align.CENTER
        typeface = Typeface.create(Typeface.DEFAULT, Typeface.BOLD)
        textSize = 17f * density
    }
    private val arc = RectF()
    private var angle = 0f
    private val spinner = ValueAnimator.ofFloat(0f, 360f).apply {
        duration = 900
        repeatCount = ValueAnimator.INFINITE
        interpolator = LinearInterpolator()
        addUpdateListener {
            angle = it.animatedValue as Float
            invalidate()
        }
    }

    override fun onDraw(canvas: Canvas) {
        val cx = width / 2f
        val cy = height / 2f
        val r = minOf(width, height) / 2f - 4f * density

        canvas.drawCircle(cx, cy + 2f * density, r, shadow)
        circle.color = when (mode) {
            Mode.ERROR -> Color.parseColor("#D9363E")
            Mode.OFFLINE -> Color.parseColor("#8A8FA6")
            Mode.SHOWING -> Color.parseColor("#3F3FB0")
            Mode.LIVE -> Color.parseColor("#18A058")
            else -> brand
        }
        canvas.drawCircle(cx, cy, r, circle)

        when (mode) {
            Mode.LOADING -> {
                val ar = r * 0.5f
                arc.set(cx - ar, cy - ar, cx + ar, cy + ar)
                canvas.drawArc(arc, angle, 270f, false, stroke)
            }
            Mode.SHOWING -> {
                val d = r * 0.32f
                canvas.drawLine(cx - d, cy - d, cx + d, cy + d, stroke)
                canvas.drawLine(cx + d, cy - d, cx - d, cy + d, stroke)
            }
            Mode.ERROR -> drawLabel(canvas, "!", cx, cy)
            Mode.PAUSED -> {
                // Duraklatıldı: iki dikey çizgi
                val d = r * 0.18f
                val hh = r * 0.32f
                canvas.drawLine(cx - d, cy - hh, cx - d, cy + hh, stroke)
                canvas.drawLine(cx + d, cy - hh, cx + d, cy + hh, stroke)
            }
            Mode.LIVE -> {
                drawLabel(canvas, "TR", cx, cy)
                // Canlı olduğunu gösteren küçük nokta
                canvas.drawCircle(cx + r * 0.62f, cy - r * 0.62f, r * 0.16f, label)
            }
            else -> drawLabel(canvas, "TR", cx, cy)
        }
    }

    private fun drawLabel(canvas: Canvas, text: String, cx: Float, cy: Float) {
        val fm = label.fontMetrics
        canvas.drawText(text, cx, cy - (fm.ascent + fm.descent) / 2, label)
    }

    override fun onDetachedFromWindow() {
        spinner.cancel()
        super.onDetachedFromWindow()
    }
}
