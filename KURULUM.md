# OGT (Overlay Game Translator) – Kurulum Rehberi

İki parçadan oluşur:

- **bilgisayar/**: Ekranı okuyup çeviren program. Tarayıcıda bir kontrol paneli açar.
- **android/**: Telefondaki uygulama. Oyunun üstünde yüzen bir balon gösterir. Balona dokununca yazılar yerinde Türkçeye çevrilir.

---

## 1. Bilgisayar tarafı (Windows)

1. **Programı indir:** https://github.com/Astrea-9/oyun-cevirmen/releases/latest
   adresinden **OGT-Windows.zip**'i indir ve bir klasöre çıkar. Python kurmana gerek yok.
2. **adb'yi indir:** https://developer.android.com/tools/releases/platform-tools
   Zip'in içindeki **platform-tools** klasörünü `OGT.exe`'nin yanına koy.
3. **OGT.exe**'ye çift tıkla. Tarayıcıda kontrol paneli açılır.
   Windows "Bilgisayarınız korundu" derse **Ek bilgi → Yine de çalıştır**'a bas. Program imzasız olduğu için bu uyarı çıkıyor.

> Kaynak koddan çalıştırmak istersen: Python kur, `bilgisayar/Baslat.bat`'a çift tıkla.

Panelde her şeyin durumu görünür. Üstteki üç adım yeşile döndüğünde her şey hazırdır.

### Telefon olmadan deneme

Panelde **"Resim yükle"** ile oyundan aldığın bir ekran görüntüsünü yükle. Yazıların nasıl çevrileceğini hemen görürsün.

### Çeviri motoru

Başta çeviri **kapalıdır**. Sadece sözlükteki kelimeler değişir, metin okumanın çalıştığını görmek için idealdir.

Gerçek çeviri için panelde bir motor seç ve **"Çeviriyi dene"**ye bas:

- **DeepL:** deepl.com → Hesap → API Anahtarları'ndan anahtarını yapıştır. Ücretsiz (":fx" ile biten) ve ücretli anahtarların ikisi de çalışır. Ekrandaki diğer yazılar DeepL'e bağlam olarak gönderilir, böylece "Options" gibi kısa yazılar menü anlamıyla çevrilir.
- **Yapay zekâ:** OpenAI uyumlu herhangi bir servis. API adresi, anahtar ve model adı gerekir.
- **LunaTranslator:** Bilgisayardaki Luna'nın Ağ Hizmeti'ni kullanır.

---

## 2. Android uygulamasını derleme

Hazır APK yok. Kaynak koddan derlemen gerekiyor. İki yol var:

### Yol A: GitHub ile (hazır)

Proje zaten GitHub'da: https://github.com/Astrea-9/oyun-cevirmen
Her yüklemede APK otomatik derlenir ve **Releases** sayfasına konur:

https://github.com/Astrea-9/oyun-cevirmen/releases/latest

Telefonunun tarayıcısında bu adresi aç (repo gizliyse önce GitHub'a giriş yap) ve **OGT.apk**'ya dokunarak indir.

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
2. Telefonda **OGT** uygulamasını aç:
   - **Bilgisayara bağlan**'a dokun (durum yeşil olmalı)
   - İzinleri ver
   - **Çeviri balonunu başlat**'a dokun
3. Oyunu aç ve balona dokun:
   - **Dokun:** ekrandaki yazılar çevrilir
   - **Tekrar dokun:** çeviriler kaybolur
   - **Sürükle:** balonu kenara taşı
   - **Basılı tut:** balonu kapat

### Canlı çeviri

Uygulamada **Çeviri modu → Canlı**'yı seç. Balon yeşil olur ve ekran değiştikçe çeviriler kendiliğinden güncellenir. Balona dokunmak canlı çeviriyi duraklatır ya da devam ettirir.

- **Kontrol sıklığı:** Hızlı, Normal ya da Tasarruf. Tasarruf, çeviri servisinin kotasını daha az harcar.
- **Kısa yanıp sönme:** Ekran her değiştiğinde çeviriler bir an kaybolup geri gelir. Bu normal.
- **Telefonun yükü:** Canlı modda telefon, ekranı donanım video akışıyla gönderir, bu yüzden oyunu yavaşlatmaz.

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
| "Canlı mod başlatılamadı" | Kablo takılı mı, panelde 1. adım yeşil mi? Ekranı korunan oyunlarda canlı mod da çalışmaz |
| Metin okuma hatası | Çok eski işlemcilerde (AVX desteği olmayanlar) metin okuma kütüphanesi çalışmayabilir |

## Wi-Fi ile kullanma (kablosuz)

Telefon ve bilgisayar aynı ağdaysa uygulamadaki adresi `ws://BILGISAYARIN_IP_ADRESI:8765/ws` yap.
Ekran görüntüsü yine adb ile alındığı için adb'nin de kablosuz bağlı olması gerekir:
Geliştirici seçenekleri → Kablosuz hata ayıklama.
