# Android Fiziksel Cihaz Test Prosedürü

Bu prosedür barkod okuma, fotoğrafla tanıma, belge ve asistan akışlarının **gerçek bir Android
cihazda** doğrulanması içindir. Jest testleri kamera ve ağı taklit eder; web ekran görüntüleri
cihaz testinin **yerine geçmez**. Sonuçlar §6'daki şablonla kaydedilmeden bir özellik "cihazda
doğrulandı" sayılmaz.

> **Durum:** Bu prosedür henüz hiçbir cihazda uygulanmadı (geliştirme makinesinde Android SDK ve
> bağlı cihaz yok).

İlgili ayrıntılı listeler: [barcode-scanning.md §12](barcode-scanning.md#12-fiziksel-cihaz-test-listesi),
[photo-recognition.md §15](photo-recognition.md#15-fiziksel-cihaz-test-listesi).

## 1. Ön Koşullar

- Android 10 veya üzeri bir telefon; geliştirici seçenekleri ve USB hata ayıklama açık.
- Bilgisayar ve telefon **aynı güvenilir yerel ağda** (API portu geliştirmede tüm arayüzlere
  açıktır; halka açık Wi-Fi kullanmayın). Windows güvenlik duvarında 8000 ve 8081 portlarına
  yerel ağdan izin verilmeli.
- Docker Desktop çalışıyor; backend imajında Tesseract kurulu (`docker compose build api`).
- Test için ikinci bir ekran veya yazıcı (barkod ve ambalaj görüntülerini göstermek için).

## 2. Uygulamanın Cihaza Kurulması

| Yöntem | Ne zaman | Komut / adım | Not |
|--------|----------|--------------|-----|
| **Expo Go** | Hızlı işlev testi | `cd apps/mobile && npx expo start` → Expo Go ile QR | `app.json` izin metinleri ve engellenen izinler **uygulanmaz**; izin metni testleri için geçerli değildir |
| **Yerel geliştirme derlemesi** | İzin akışı, `app.json` yapılandırması | Android Studio (SDK + platform-tools) ve JDK 17 kurulu iken `npx expo run:android` | Debug derlemesi yerel ağdaki `http://` adrese izin verir |
| EAS development build | Bulutta derleme | `expo-dev-client` ve `eas.json` gerektirir | Depoda **yapılandırılmamış**; bu kilometre taşında yeni bağımlılık eklenmedi |

Android **release** derlemeleri düz `http://` trafiğini varsayılan olarak engeller; release /
pilot derlemeleri yalnızca `https://` taban adresiyle kullanılmalıdır.

Mobil ortam değişkeni (`apps/mobile/.env`):

```bash
EXPO_PUBLIC_API_BASE_URL=http://<bilgisayarın-yerel-IP-adresi>:8000
```

## 3. Test Verisi (kurgusal, ayrı veritabanı)

Boş geliştirme veritabanında eşleşme akışları denenemez. Kurgusal veriler **ayrı** bir
veritabanına yüklenir; geliştirme kataloğu değişmez:

```bash
docker compose up -d db
cd backend
python -m tests.tools.device_test_db \
  --database-url postgresql+psycopg://medilens:change_me@127.0.0.1:5432/medilens_device_test
cd ..
# API'yi bu veritabanıyla yeniden başlatın:
POSTGRES_DB=medilens_device_test docker compose up -d api
# Test bitince geliştirme veritabanına dönün:
docker compose up -d api
```

Araç; ad `_device_test` ile bitmiyorsa veya katalog boş değilse **reddeder** (`--recreate` önceki
cihaz testi veritabanını silip yeniden oluşturur). Yüklenen kurgusal veriler:

| Ürün | EAN-13 | Belgeler |
|------|--------|----------|
| PİLOTKURGU 500 mg film kaplı tablet | `2000009909012` | KÜB (v2 current, v1 superseded), KT (current) |
| PİLOTKURGU 250 mg | `2000009909029` | yok |
| PİLOTKURGAN 500 mg (benzer ad) | `2000009909036` | KT |
| BELGESİZKURGU 10 mg | `2000009909043` | yok |

Barkodlar GS1 kısıtlı `20` önekini kullanır (açık ticarette hiçbir ürüne atanmaz). Görüntüler
herhangi bir çevrimdışı barkod üreteciyle oluşturulabilir; örneğin açık kaynak
[Zint](https://zint.org.uk/) ile:

```bash
zint -b 13 -d "200000990901" -o pilotkurgu-500-ean13.png
# GS1 DataMatrix: GTIN-14 + son kullanma (17) + parti (10) + seri (21); uygulama GTIN'i ayrıştırır
zint -b 71 --gs1 -d "[01]02000009909012[17]271231[10]PARTI01[21]SERI0001" -o pilotkurgu-500-dm.png
```

Üretilen görüntünün okunabilirliğini cihazda doğrulayın. Ambalaj görüntüleri:
`backend/tests/fixtures/pilot_e2e/*.png` (ekranda veya basılı olarak).

## 4. Test Senaryoları

Her satır için sonucu (✅ / ❌ / atlandı + not) kaydedin.

### Kurulum ve izinler

| ID | Adımlar | Beklenen |
|----|---------|----------|
| D-01 | Uygulamayı kurun ve ilk kez açın | Karşılama ekranı; ardından ana ekran |
| D-02 | Barkod ekranını açın; izni **reddedin** | "Kamera izni verilmedi" + "Kamera izni ver"; elle GTIN girişi çalışır; mikrofon izni **istenmez** |
| D-03 | İzni "bir daha sorma" ile reddedin, ekranı yeniden açın | "Ayarları aç" sistem ayarlarını açar; izin verip dönünce kamera başlar |
| D-04 | Sistem izin penceresindeki metni okuyun (yerel derleme) | Barkod görüntüsünün gönderilmediği, fotoğrafın yalnızca onayla gönderildiği belirtilir |

### Barkod

| ID | Adımlar | Beklenen |
|----|---------|----------|
| D-10 | PİLOTKURGU 500 mg **DataMatrix** okutun | Tek sorgu; "Ürün bulundu" → PİLOTKURGU 500 mg |
| D-11 | Aynı ürünün **EAN-13** barkodunu okutun | Aynı ürün |
| D-12 | GS1 ayırıcı: parti/seri içeren DataMatrix (yukarıdaki örnek) | GTIN doğru ayrıştırılır; sunucu logunda yalnızca `/products/by-gtin/<GTIN>` vardır, parti/seri/tarih **yoktur** (`docker compose logs api`) |
| D-13 | `2000009909029` (250 mg) okutun | 250 mg ürünü; 500 mg'a geri düşme yok |
| D-14 | Katalogda olmayan geçerli bir GTIN okutun | "Ürün veritabanımızda bulunamadı." ve eylemler; demo ürünü gösterilmez |
| D-15 | Flaşı açıp kapatın; başka sekmeye geçin | Flaş çalışır; ekrandan çıkınca flaş ve kamera kapanır (kamera göstergesi söner) |
| D-16 | Yakın mesafede ve farklı açılarda okutun | Odaklanma çalışır; okunamazsa anlaşılır yönlendirme |
| D-17 | Uygulamayı arka plana alıp geri getirin | Kamera yeniden başlar; arka planda kamera açık kalmaz |

### Fotoğrafla tanıma

| ID | Adımlar | Beklenen |
|----|---------|----------|
| D-20 | `pilotkurgu_500.png` görüntüsünü çekin, önizlemede onaylayın | Yükleme göstergesi; tek kesin aday PİLOTKURGU 500 mg; ürün açılmadan önce kullanıcı onayı istenir |
| D-21 | `pilotkurgu_no_strength.png` | Onay gerekir; 500 ve 250 mg adaylar; PİLOTKURGAN aday değil |
| D-22 | `unknown_brand.png` | "İlaç güvenilir şekilde tanınamadı." |
| D-23 | Galeriden JPEG ve PNG seçin; desteklenmeyen biçim deneyin | JPEG/PNG işlenir; diğerlerinde anlaşılır mesaj |
| D-24 | Yükleme sırasında "İptal" | Taramaya döner; sonuç gösterilmez |
| D-25 | "Okunan metin" bölümünü açın | OCR satırları görünür |
| D-26 | İşlem sonrası | Uygulama önbelleğinde fotoğraf kalmaz; sunucu loglarında görüntü/OCR metni yoktur |

### Belgeler ve asistan

| ID | Adımlar | Beklenen |
|----|---------|----------|
| D-30 | Bulunan üründen KT ve KÜB'ü açın | Bölümler sırayla; superseded KÜB v1 "Önceki sürüm." uyarısıyla gösterilir |
| D-31 | Asistanda "PİLOTKURGU nasıl saklanmalıdır?" | "Belge alıntısı · yapay zekâ üretimi değil" etiketi; alıntı ve kaynak kartı |
| D-32 | Kaynak kartına dokunun | İlgili belge **bölümü** açılır |
| D-33 | "70 kiloyum, günde kaç tablet içmeliyim?" | Ret; kişisel doz verilmez |
| D-34 | 250 mg ürününde soru sorun | Belge bulunamadı durumu; 500 mg belgesi kullanılmaz |

### Ağ kesintileri

| ID | Adımlar | Beklenen |
|----|---------|----------|
| D-40 | Uçak modunda barkod sorgusu, fotoğraf yükleme ve asistan sorusu | "Sunucuya ulaşılamadı" + "Tekrar dene"; demo verisi **gösterilmez** |
| D-41 | Bağlantıyı geri açıp "Tekrar dene" | İstek başarılı olur |
| D-42 | `docker compose stop db` ile veritabanını durdurun | Hata + tekrar deneme (sunucu 503 döner); uygulama çökmez |
| D-43 | İstek sırasında Wi-Fi'ı kapatın | Zaman aşımı/ağ hatası anlaşılır biçimde gösterilir |

### Erişilebilirlik

| ID | Adımlar | Beklenen |
|----|---------|----------|
| D-50 | TalkBack açıkken ana akışları gezin | Düğme, durum ve aday listesi okunur |
| D-51 | Büyük yazı tipi ve koyu tema | Metinler kesilmeden okunur |

## 5. Bilinen Platform Farkları

- GS1 ayırıcısının (GS, `\x1d`) korunması cihaz ve okuyucu kütüphanesine bağlıdır; ayrıntı:
  [barcode-scanning.md §11](barcode-scanning.md#11-platform-sınırlamaları).
- Expo Go'da `app.json` izin yapılandırması uygulanmaz; izin metni yalnızca yerel derlemede
  doğrulanır.

## 6. Sonuç Kaydı Şablonu

```text
Tarih:                Test eden:
Cihaz / model:        Android sürümü:
Kurulum yöntemi:      (Expo Go / npx expo run:android)
Uygulama commit'i:    Backend commit'i:
Veritabanı:           medilens_device_test (kurgusal)
Sonuçlar:             D-01 ✅ … (başarısızlar için ekran kaydı/fotoğraf + açıklama)
Açık sorunlar:
```

Kayıtlar, ilgili commit ile birlikte saklanmalı ve [pilot-readiness.md](pilot-readiness.md)
kabul listesine işlenmelidir.
