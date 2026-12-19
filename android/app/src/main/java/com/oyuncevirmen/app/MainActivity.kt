package com.oyuncevirmen.app

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.View
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.oyuncevirmen.app.databinding.ActivityMainBinding

class MainActivity : AppCompatActivity(), ServerLink.Listener {

    private lateinit var b: ActivityMainBinding
    private lateinit var prefs: Prefs

    private val notifPermission = registerForActivityResult(ActivityResultContracts.RequestPermission()) {
        refreshPermissions()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        b = ActivityMainBinding.inflate(layoutInflater)
        setContentView(b.root)
        prefs = Prefs(this)

        // Android 15: içerik durum/gezinme çubuklarının altına girmesin
        ViewCompat.setOnApplyWindowInsetsListener(b.root) { v, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.ime())
            v.setPadding(bars.left, bars.top, bars.right, bars.bottom)
            insets
        }

        setupConnection()
        setupPermissions()
        setupStartButton()
        setupSettings()
        setupMode()
    }

    override fun onStart() {
        super.onStart()
        ServerLink.addListener(this)
    }

    override fun onStop() {
        ServerLink.removeListener(this)
        super.onStop()
    }

    override fun onResume() {
        super.onResume()
        refreshPermissions()
        refreshStartButton()
    }

    // ------------------------------------------------------------ bağlantı

    private fun setupConnection() {
        b.serverUrl.setText(prefs.serverUrl)
        b.serverUrl.setOnEditorActionListener { _, actionId, _ ->
            if (actionId == EditorInfo.IME_ACTION_DONE) {
                b.connectButton.performClick()
                true
            } else false
        }
        b.connectButton.setOnClickListener {
            hideKeyboard()
            if (ServerLink.state == ServerLink.State.DISCONNECTED) {
                val url = b.serverUrl.text?.toString()?.trim().orEmpty().ifEmpty { Prefs.DEFAULT_URL }
                b.serverUrl.setText(url)
                prefs.serverUrl = url
                ServerLink.connect(url)
            } else {
                ServerLink.disconnect()
            }
        }
    }

    override fun onStateChanged(state: ServerLink.State, message: String?) {
        val (color, title, detail, button) = when (state) {
            ServerLink.State.CONNECTED -> Quad(
                R.color.ok, "Bilgisayara bağlı",
                "Hazırsın. Çeviri balonunu başlatıp oyunu açabilirsin.",
                "Bağlantıyı kes"
            )
            ServerLink.State.CONNECTING -> Quad(
                R.color.warn, "Bağlanılıyor...",
                message ?: "Bilgisayardaki program açık ve kablo takılı olmalı.",
                "Vazgeç"
            )
            ServerLink.State.DISCONNECTED -> Quad(
                R.color.idle, "Bağlı değil",
                message ?: "Bilgisayarda OGT'yi başlat, telefonu kabloyla bağla ve aşağıdaki düğmeye dokun.",
                "Bilgisayara bağlan"
            )
        }
        b.statusDot.backgroundTintList = ColorStateList.valueOf(ContextCompat.getColor(this, color))
        b.statusText.text = title
        b.statusDetail.text = detail
        b.connectButton.text = button
        b.serverUrlLayout.isEnabled = state == ServerLink.State.DISCONNECTED
    }

    private data class Quad(val color: Int, val title: String, val detail: String, val button: String)

    // ------------------------------------------------------------ izinler

    private fun setupPermissions() {
        b.overlayButton.setOnClickListener { openOverlaySettings() }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            b.notifButton.setOnClickListener { notifPermission.launch(Manifest.permission.POST_NOTIFICATIONS) }
        } else {
            b.notifRow.visibility = View.GONE
        }
    }

    private fun openOverlaySettings() {
        val intent = Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName"))
        runCatching { startActivity(intent) }.onFailure {
            startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION))
        }
    }

    private fun hasNotifPermission() = Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU ||
        ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED

    private fun refreshPermissions() {
        val overlay = Settings.canDrawOverlays(this)
        b.overlayButton.isEnabled = !overlay
        b.overlayButton.text = if (overlay) "Verildi ✓" else "İzin ver"

        val notif = hasNotifPermission()
        b.notifButton.isEnabled = !notif
        b.notifButton.text = if (notif) "Verildi ✓" else "İzin ver"
    }

    // ------------------------------------------------------------ başlat / durdur

    private fun setupStartButton() {
        b.startButton.setOnClickListener {
            if (OverlayService.running) {
                OverlayService.stop(this)
                b.startButton.postDelayed({ refreshStartButton() }, 200)
                return@setOnClickListener
            }
            if (!Settings.canDrawOverlays(this)) {
                Toast.makeText(this, "Önce \"diğer uygulamaların üstünde göster\" iznini ver.", Toast.LENGTH_LONG).show()
                openOverlaySettings()
                return@setOnClickListener
            }
            if (ServerLink.state == ServerLink.State.DISCONNECTED) {
                ServerLink.connect(prefs.serverUrl)
            }
            OverlayService.start(this)
            Toast.makeText(this, "Balon hazır. Şimdi oyunu açabilirsin.", Toast.LENGTH_LONG).show()
            b.startButton.postDelayed({ refreshStartButton() }, 300)
        }
    }

    private fun refreshStartButton() {
        if (OverlayService.running) {
            b.startButton.text = "Çeviri balonunu kapat"
            b.startHint.text = "Balon açık. Oyuna geçip balona dokunabilirsin."
        } else {
            b.startButton.text = "Çeviri balonunu başlat"
            b.startHint.text = "Balon açılınca oyuna geç ve balona dokun."
        }
    }

    // ------------------------------------------------------------ ayarlar

    private fun setupSettings() {
        // Kaydırıcı yüzde olarak çalışır: 70 - 150
        val percent = (Math.round(prefs.textScale * 10f) * 10).coerceIn(70, 150)
        b.textScale.value = percent.toFloat()
        b.textScaleValue.text = "%$percent"
        b.textScale.addOnChangeListener { _, value, _ ->
            val p = Math.round(value)
            prefs.textScale = p / 100f
            b.textScaleValue.text = "%$p"
        }
        b.textScale.addOnSliderTouchListener(object : com.google.android.material.slider.Slider.OnSliderTouchListener {
            override fun onStartTrackingTouch(slider: com.google.android.material.slider.Slider) {}
            override fun onStopTrackingTouch(slider: com.google.android.material.slider.Slider) {
                notifyServiceSettingsChanged()
            }
        })

        val ids = mapOf(0 to R.id.hideOff, 5 to R.id.hide5, 10 to R.id.hide10, 20 to R.id.hide20)
        b.autoHideGroup.check(ids[prefs.autoHideSec] ?: R.id.hideOff)
        b.autoHideGroup.addOnButtonCheckedListener { _, checkedId, isChecked ->
            if (!isChecked) return@addOnButtonCheckedListener
            prefs.autoHideSec = ids.entries.firstOrNull { it.value == checkedId }?.key ?: 0
        }
    }

    private fun setupMode() {
        b.modeGroup.check(if (prefs.liveMode) R.id.modeLive else R.id.modeTap)
        val intervals = mapOf(R.id.intervalFast to 1.5f, R.id.intervalNormal to 2.5f, R.id.intervalSaver to 4f)
        val current = intervals.entries.minByOrNull { kotlin.math.abs(it.value - prefs.liveInterval) }?.key
        b.intervalGroup.check(current ?: R.id.intervalNormal)
        refreshModeTexts()

        b.modeGroup.addOnButtonCheckedListener { _, checkedId, isChecked ->
            if (!isChecked) return@addOnButtonCheckedListener
            prefs.liveMode = checkedId == R.id.modeLive
            refreshModeTexts()
            notifyServiceSettingsChanged()
        }
        b.intervalGroup.addOnButtonCheckedListener { _, checkedId, isChecked ->
            if (!isChecked) return@addOnButtonCheckedListener
            prefs.liveInterval = intervals[checkedId] ?: 2.5f
            refreshModeTexts()
            notifyServiceSettingsChanged()
        }
    }

    private fun refreshModeTexts() {
        val live = prefs.liveMode
        b.liveOptions.visibility = if (live) View.VISIBLE else View.GONE
        b.modeHint.text = if (live) {
            "Ekran değiştikçe çeviriler kendiliğinden güncellenir. Her güncellemede çeviriler bir an " +
                "kaybolup geri gelir. Ekran değişmezse hiçbir şey yapılmaz."
        } else {
            "Balona dokunduğunda ekran bir kez çevrilir. Telefonu en az yoran mod."
        }
        val sec = prefs.liveInterval
        b.intervalHint.text = when {
            sec <= 1.5f -> "En fazla 1,5 saniyede bir. Bilgisayarı daha çok çalıştırır."
            sec >= 4f -> "En fazla 4 saniyede bir. Çeviri servisinin kotasını daha az harcar."
            else -> "En fazla 2,5 saniyede bir. Çoğu oyun için uygun."
        }
    }

    /** Balon açıksa yeni ayarları hemen uygulasın. */
    private fun notifyServiceSettingsChanged() {
        if (OverlayService.running) OverlayService.start(this)
    }

    private fun hideKeyboard() {
        val imm = getSystemService(InputMethodManager::class.java)
        imm.hideSoftInputFromWindow(b.serverUrl.windowToken, 0)
        b.serverUrl.clearFocus()
    }
}
