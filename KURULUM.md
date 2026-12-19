# Oyun Çevirmen – Kurulum Rehberi

İki parçadan oluşur:

- **bilgisayar/**: Ekranı okuyup çeviren program. Tarayıcıda bir kontrol paneli açar.
- **android/**: Telefondaki uygulama. Oyunun üstünde yüzen bir balon gösterir. Balona dokununca yazılar yerinde Türkçeye çevrilir.

---

## 1. Bilgisayar tarafı (Windows)

1. **Python** kur: https://www.python.org/downloads/
   Kurulumun ilk ekranında **"Add python.exe to PATH"** kutusunu işaretle.
2. **adb** indir: https://developer.android.com/tools/releases/platform-tools
   Zip'in içindeki **platform-tools** klasörünü `bilgisayar` klasörünün içine koy:
   ```
   bilgisayar/
     Baslat.bat
     app.py
     platform-tools/   <- buraya
   ```
3. **Baslat.bat** dosyasına çift tıkla.
   İlk açılışta gerekli paketleri kurar (birkaç dakika sürer). Sonra tarayıcıda kontrol paneli açılır.

Panelde her şeyin durumu görünür. Üstteki üç adım yeşile döndüğünde her şey hazırdır.

### Telefon olmadan deneme

Panelde **"Resim yükle"** ile oyundan aldığın bir ekran görüntüsünü yükle. Yazıların nasıl çevrileceğini hemen görürsün.

### Çeviri motoru

Başta çeviri **kapalıdır**. Sadece sözlükteki kelimeler değişir, metin okumanın çalıştığını görmek için idealdir.

Gerçek çeviri için panelde **Yapay zekâ**'yı seç. API adresini, anahtarını ve model adını gir, sonra **"Çeviriyi dene"**ye bas. OpenAI uyumlu herhangi bir servis çalışır.

---

## 2. Android uygulamasını derleme

Hazır APK yok. Kaynak koddan derlemen gerekiyor. İki yol var:

### Yol A: GitHub ile (bilgisayara hiçbir şey kurmadan)

1. github.com'da ücretsiz bir hesap aç ve yeni bir **repository** oluştur (Private seçebilirsin).
2. "uploading an existing file" bağlantısına tıkla. Bu klasörün **içindeki her şeyi** sürükleyip bırak: `android`, `bilgisayar`, `.github` ve bu dosya.
   (`.github` klasörü gizli görünebilir. Windows'ta Görünüm → Gizli öğeler'i aç.)
3. **Commit changes**'e bas.
4. Üstteki **Actions** sekmesine geç. "APK derle" birkaç dakika içinde biter (yeşil tik).
5. Çalışmaya tıkla, en alttaki **Artifacts** bölümünden **OyunCevirmen-apk**'yı indir. İçinden APK çıkar.

### Yol B: Android Studio ile

1. Android Studio'yu kur: https://developer.android.com/studio
2. **Open** ile `android` klasörünü aç. İlk açılışta gerekli her şeyi indirir.
3. Telefon kabloyla bağlıyken yeşil ▶ (Run) düğmesine bas. Uygulama telefona kurulur.

Android Studio, Gradle veya eklenti sürümünü güncellemeyi önerebilir. Kabul edebilirsin.

---

## 3. Telefonu hazırlama

1. **Geliştirici seçeneklerini aç:** Ayarlar → Telefon hakkında → **Yapım numarası**'na 7 kez dokun.
   (Samsung'da: Ayarlar → Telefon hakkında → Yazılım bilgileri → Yapım numarası.)
2. Ayarlar → Geliştirici seçenekleri → **USB hata ayıklama**'yı aç.
3. Telefonu kabloyla bilgisayara bağla. Telefonda çıkan **"USB hata ayıklamaya izin verilsin mi?"** sorusuna **"Her zaman izin ver"** ile onay ver.
4. APK'yı telefona kur. Bilinmeyen kaynaklardan kuruluma izin istenirse ver.

---

## 4. Kullanım

1. Bilgisayarda **Baslat.bat**'ı çalıştır.
2. Telefonda **Oyun Çevirmen**'i aç:
   - **Bilgisayara bağlan**'a dokun (durum yeşil olmalı)
   - İzinleri ver
   - **Çeviri balonunu başlat**'a dokun
3. Oyunu aç ve balona dokun:
   - **Dokun:** ekrandaki yazılar çevrilir
   - **Tekrar dokun:** çeviriler kaybolur
   - **Sürükle:** balonu kenara taşı
   - **Basılı tut:** balonu kapat

---

## Sorun giderme

| Durum | Ne yapmalı |
|---|---|
| Panelde "adb bulunamadı" | platform-tools klasörünü `bilgisayar` klasörünün içine koy |
| Panelde "İzin bekleniyor" | Telefonun ekranındaki USB hata ayıklama iznini onayla |
| Uygulama "Bağlanılıyor..."da kalıyor | Panel açık mı, 1. adım yeşil mi? Kabloyu çıkarıp tak |
| "Ekran tamamen siyah geldi" | Bu oyun ekran görüntüsü alınmasını engelliyor, bu yöntem o oyunda çalışmaz |
| Balon gri | Bilgisayara bağlı değil. Uygulamayı açıp bağlantıyı kontrol et |
| Çevirilerin altında orijinal yazı hafif seçiliyor | Android 12 ve üstünde normal. Dokunmaların oyuna geçebilmesi için çeviri katmanı tam opak olamıyor |
| Metin okuma hatası | Çok eski işlemcilerde (AVX desteği olmayanlar) metin okuma kütüphanesi çalışmayabilir |

## Wi-Fi ile kullanma (kablosuz)

Telefon ve bilgisayar aynı ağdaysa uygulamadaki adresi `ws://BILGISAYARIN_IP_ADRESI:8765/ws` yap.
Ekran görüntüsü yine adb ile alındığı için adb'nin de kablosuz bağlı olması gerekir:
Geliştirici seçenekleri → Kablosuz hata ayıklama.
