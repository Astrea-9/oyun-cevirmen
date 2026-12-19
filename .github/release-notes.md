## OGT — Overlay Game Translator

Android oyunlarındaki yazıları, ekrandaki yerlerinde Türkçeye çevirir. Telefon ekran görüntüsünü bilgisayara gönderir, bilgisayar yazıları okuyup çevirir, telefon da çevirileri orijinal yazıların üstüne çizer.

> **Erken deneme sürümü.** Bilgisayar programı Windows'ta test edildi. Android uygulaması henüz gerçek bir telefonda denenmedi.

### Yenilikler

- **Canlı çeviri modu:** Ekran değiştikçe çeviriler kendiliğinden güncellenir, ekran değişmezse hiçbir şey yapılmaz. Telefon, ekranı donanım video akışıyla gönderir, oyunu yavaşlatmaz.

### Dosyalar

| Dosya | Ne için |
|---|---|
| **OGT.apk** | Telefon uygulaması (Android 8.0+). Telefonun tarayıcısından indirip kur. |
| **OGT-Windows.zip** | Bilgisayar programı (Windows 10/11, 64 bit). Python gerekmez. |

### Hızlı kurulum

1. **OGT-Windows.zip**'i indir ve bir klasöre çıkar.
2. [Android Platform Tools](https://developer.android.com/tools/releases/platform-tools)'u indir. İçindeki `platform-tools` klasörünü `OGT.exe`'nin yanına koy.
3. `OGT.exe`'yi çalıştır. Tarayıcıda kontrol paneli açılır.
4. Panelde bir çeviri motoru seç (DeepL, yapay zekâ ya da LunaTranslator) ve **Çeviriyi dene**'ye bas.
5. Telefonda USB hata ayıklamayı aç, kabloyla bağla, **OGT.apk**'yı kur.
6. Uygulamada **Bilgisayara bağlan** → **Çeviri balonunu başlat**. Oyuna geç ve balona dokun.

Windows "Bilgisayarınız korundu" uyarısı verirse **Ek bilgi → Yine de çalıştır**'a bas. Program imzasız olduğu için bu uyarı çıkıyor.

Ayrıntılı rehber ve sorun giderme: [KURULUM.md](https://github.com/Astrea-9/oyun-cevirmen/blob/main/KURULUM.md)

### Bilinen sınırlar

- Ekran görüntüsünü engelleyen oyunlarda çalışmaz (görüntü siyah gelir).
- Metin okuma şimdilik İngilizce ve Çince yazılar için.
- Android 12 ve üstünde çevirilerin altında orijinal yazı hafifçe görünebilir.
- Canlı mod gerçek zamanlı değildir. Çeviriler 1–3 saniye içinde gelir ve her güncellemede bir an yanıp söner.
