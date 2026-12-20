# OGT — Overlay Game Translator

Android oyunlarındaki yazıları, ekrandaki yerlerinde Türkçeye çeviren bir araç. Telefon ekranın görüntüsünü bilgisayara gönderir. Bilgisayar yazıları okuyup çevirir, telefon da her çeviriyi orijinal yazının tam üstüne çizer.

Örneğin sağ üst köşedeki **Options** düğmesinin üstünde, aynı yerde **Ayarlar** yazar.

[![Derle ve yayınla](https://github.com/Astrea-9/oyun-cevirmen/actions/workflows/apk.yml/badge.svg)](https://github.com/Astrea-9/oyun-cevirmen/actions/workflows/apk.yml)

> **Durum: erken deneme sürümü.** Bilgisayar programı test görüntüleriyle ve GitHub üzerinde gerçek bir Windows makinesinde test edildi. Android uygulaması hatasız derleniyor ama henüz gerçek bir telefonda denenmedi.

---

## Nasıl çalışır

```
 Telefon (OGT uygulaması)                      Bilgisayar (OGT programı)
 ─────────────────────────                     ──────────────────────────
 1. Yüzen balona dokunursun
 2. Balon kendini gizler,          ── USB ──►  3. adb ile telefonun ekran
    "çevir" isteği gider                          görüntüsünü alır
                                               4. Yazıları ve konumlarını bulur (OCR)
                                               5. Yazıları çevirir
 7. Her çeviriyi orijinal yazının  ◄── USB ──  6. Çevirileri konum ve renk
    yerine, aynı renk tonunda çizer               bilgisiyle geri gönderir
```

İki çeviri modu vardır:

- **Dokununca:** Balona her dokunduğunda ekran bir kez çevrilir.
- **Canlı:** Bilgisayar ekranı sürekli izler. Ekran değişince (yeni diyalog, açılan menü) yeni yazıları kendiliğinden çevirir, ekran değişmezse hiçbir şey yapmaz. Telefon ekranı **donanım video akışıyla** gönderir. Bu iş telefonun işlemcisini değil, video için ayrılmış çipini kullanır.

Ağır işleri (metin okuma ve çeviri) bilgisayar yapar. Telefon sadece ekran görüntüsü verir ve sonucu çizer, böylece oyunun performansı etkilenmez.

OGT oyunun dosyalarına ya da belleğine dokunmaz, sadece ekran görüntüsü kullanır. Bu yüzden online oyunlarda da kullanılabilir. Yine de her oyunun kullanım koşullarını kendin kontrol etmelisin.

## Özellikler

**Telefon uygulaması**
- Sürüklenebilir yüzen balon. Kenara yapışır, konumu hatırlanır.
- **Dokununca modu:** Dokun, ekran çevrilir. Tekrar dokun, çeviriler kaybolur.
- **Canlı mod:** Çeviriler ekran değiştikçe kendiliğinden güncellenir. Balona dokunmak duraklatır ya da devam ettirir. Kontrol sıklığı ayarlanabilir: Hızlı 1,5 sn, Normal 2,5 sn, Tasarruf 4 sn.
- Basılı tut: balon kapanır.
- Çeviriler orijinal yazının yerine, o bölgenin arka plan rengiyle çizilir.
- Balonun rengi durumu gösterir: mor hazır, yeşil canlı çeviri açık, dönen halka çeviriyor, gri bağlı değil, kırmızı hata var.
- Ayarlanabilir yazı boyutu ve otomatik gizleme (5/10/20 saniye).
- Bağlantı kopunca kendiliğinden yeniden bağlanır.

**Bilgisayar programı**
- Tarayıcıda açılan kontrol paneli.
- Adım adım kurulum göstergesi: telefon bağlı mı, uygulama bağlı mı, metin okuma hazır mı.
- Telefon kabloyla takılınca bağlantıyı (`adb reverse`) kendisi kurar.
- Çeviri motorunu tek tıkla seçme ve "Çeviriyi dene" ile anında kontrol etme.
- **Sözlük:** Belirli yazıları her zaman senin istediğin şekilde çevirir (ör. Options → Ayarlar).
- **Önbellek:** Bir kez çevrilen yazı bir daha çeviri servisine gönderilmez. Hem hız kazanılır hem de kota korunur.
- Telefon olmadan deneme: Bir ekran görüntüsü yükleyip sonucun önizlemesini görebilirsin.
- Sadece sayıdan oluşan yazıları ("1200/4500" gibi) atlar.
- **Satır birleştirme:** Alt alta duran ve aynı hizadaki satırlar tek cümle olarak çevrilir. Menü ve envanter listeleri birleşmez. Ayarlardan kapatılabilir.
- **Diyalog hafızası:** Son diyalog cümleleri çeviriye bağlam olarak gider (varsayılan 6, ayarlanabilir). "Hey" gibi yazılar konuşmanın gidişatına göre çevrilir. DeepL'de bağlam kotadan düşmez.
- **Çeviri düzenleyici:** Kayıtlı çevirileri ara, düzelt, sil ya da sözlüğe taşı.

## Çeviri motorları

| Motor | Açıklama |
|---|---|
| **DeepL** | Ücretsiz (`:fx`) ve ücretli API anahtarlarının ikisiyle de çalışır. Ekrandaki diğer yazılar bağlam olarak gönderilir, böylece kısa menü yazıları doğru anlamla çevrilir. |
| **Yapay zekâ** | OpenAI uyumlu herhangi bir sohbet API'si. Ekrandaki tüm yazılar tek istekte, birlikte çevrilir. |
| **LunaTranslator** | Bilgisayarda çalışan LunaTranslator'ın Ağ Hizmeti üzerinden çeviri yapar. |
| **Kapalı** | Sadece sözlük kullanılır. Metin okumanın çalıştığını görmek için uygundur. |

## İndir

**[Son sürüm → Releases](https://github.com/Astrea-9/oyun-cevirmen/releases/latest)**

- **OGT.apk:** Telefon uygulaması
- **OGT-Windows.zip:** Bilgisayar programı. Python kurmaya gerek yoktur.

Kurulumun tamamı için **[KURULUM.md](KURULUM.md)** dosyasına bak.

## Gereksinimler

- **Telefon:** Android 8.0 veya üstü, USB hata ayıklaması açık.
- **Bilgisayar:** Windows 10/11 (64 bit).
- **adb (Android Platform Tools):** Lisansı nedeniyle pakete eklenmedi. Ayrıca indirilip programın yanına konmalıdır.
- **USB kablo:** Kablosuz hata ayıklama ile Wi-Fi üzerinden de çalışabilir.
- Seçtiğin çeviri motorunun API anahtarı (DeepL veya yapay zekâ servisi).

## Bilinen sınırlar

- **Ekranı korunan oyunlar:** Bazı oyunlar ekran görüntüsü alınmasını engeller. Bu oyunlarda görüntü siyah gelir ve OGT çalışmaz. Panel bu durumu ayrıca bildirir.
- **Dil desteği:** Metin okuma modeli şimdilik İngilizce ve Çince yazılar için. Japonca ve Korece oyunlar henüz desteklenmiyor.
- **Çeviri katmanının saydamlığı:** Android 12 ve üstünde, dokunmaların oyuna geçebilmesi için çeviri katmanı tam opak olamıyor. Çevirilerin altında orijinal yazı hafifçe seçilebilir.
- **Hareketli yazılar:** Hareket eden yazılar (ör. karakterlerin üstündeki isimler) kamera dönünce kayar. En iyi sonuç menü, envanter ve diyalog gibi sabit ekranlarda alınır.
- **Gecikme:** Bir tarama, bilgisayarın hızına göre birkaç saniye sürebilir. Canlı mod da gerçek zamanlı değildir: yeni yazının çevirisi 1–3 saniye sonra gelir.
- **Canlı modda kısa yanıp sönme:** Ekran her değiştiğinde çeviriler bir an (yaklaşık 0,1–0,2 sn) kaybolup geri gelir. Bilgisayarın kendi Türkçe yazımızı tekrar okumaması için bu gerekli.
- **Canlı mod ve sürekli hareket eden sahneler:** Arka planı sürekli hareket eden 3D sahnelerde ekran hep "değişmiş" sayılır. Bu durumda canlı mod, seçilen sıklıkta sürekli tarama yapar. Böyle oyunlarda dokununca modu daha uygundur.
- **Eski işlemciler:** AVX desteği olmayan çok eski işlemcilerde metin okuma kütüphanesi çalışmayabilir.
- **API anahtarlarının saklanması:** Anahtarlar, programın yanındaki `config.json` dosyasında düz metin olarak saklanır. Kontrol paneli yalnızca o bilgisayardan açılabilir.

## Proje yapısı

```
android/      Telefon uygulaması (Kotlin)
bilgisayar/   Bilgisayar programı (Python): metin okuma, çeviri, kontrol paneli
  core.py       Ekran alma, OCR, çeviri motorları, önizleme
  app.py        Sunucu ve panel API'si (telefon ws://127.0.0.1:8765/ws adresine bağlanır)
  web/          Kontrol paneli arayüzü
.github/      Otomatik derleme: her yüklemede APK ve Windows paketi Releases'a konur
KURULUM.md    Adım adım kurulum rehberi
```

## Kaynak koddan çalıştırma

- **Bilgisayar programı:** Python 3.10+ kurulu olmalı. `bilgisayar/Baslat.bat`'a çift tıklamak yeterli, ilk çalıştırmada gerekli paketleri kurar.
- **Android uygulaması:** `android` klasörünü Android Studio ile aç.
- **Otomatik derleme:** `main` dalına yapılan her yüklemede GitHub Actions iki paketi de derler ve Releases sayfasındaki dosyaları günceller. Windows paketi, yayınlanmadan önce metin okumanın çalıştığını doğrulayan bir testten geçer.

## Teşekkür

Canlı mod, telefon ekranını almak için [scrcpy](https://github.com/Genymobile/scrcpy)'nin sunucu bileşenini kullanır (Apache 2.0 lisansı, Windows paketinde `scrcpy-LICENSE.txt`). Telefona kalıcı bir şey kurulmaz.

Fikir, PC'deki görsel roman çeviri aracı [LunaTranslator](https://github.com/HIllya51/LunaTranslator)'dan esinlendi. OGT, LunaTranslator'la bağlantılı değildir. LunaTranslator'ı yalnızca isteğe bağlı bir çeviri motoru olarak kullanabilir.
