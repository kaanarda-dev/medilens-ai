# Android Fiziksel Cihaz Test Prosedürü

Bu prosedür uygulamanın **gerçek bir Android telefonda** doğrulanması içindir. Jest testleri
kamera ve ağı taklit eder; JavaScript dışa aktarımı (`expo export`) kurulabilir bir APK değildir;
web ekran görüntüleri cihaz testinin **yerine geçmez**.

## 0. Doğrulama Aşamaları

Bu dört aşama birbirinden ayrıdır; biri diğerinin yerine geçmez.

| Aşama | Anlamı | Durum |
|-------|--------|-------|
| 1. Yapılandırma hazır | `eas.json`, `expo-dev-client`, Android paket kimliği, `.easignore`, LAN/USB kurulum yönergeleri, cihaz test veritabanı aracı | ✅ Hazırlandı (`test/android-device-validation`) |
| 2. Bulut derlemesi tamamlandı | EAS'ta gerçek bir APK çıktısı üretildi | ⏳ Yapılmadı (Expo hesabı girişi ve onay gerekli) |
| 3. APK cihaza kuruldu | APK telefonda açıldı ve Metro'ya bağlandı | ⏳ Yapılmadı |
| 4. Donanım testleri geçti | §6 listesi bir cihazda uygulandı ve §7 şablonuyla kaydedildi | ⏳ Yapılmadı |

Bir özellik, §7'deki şablonla kaydedilmeden "cihazda doğrulandı" sayılmaz.

## 1. Ön Koşullar

- Android 10+ telefon; **Ayarlar → Güvenlik → Bilinmeyen uygulamaları yükle** izni (APK'yı
  açacak tarayıcı veya dosya yöneticisi için).
- Bir Expo hesabı (EAS bulut derlemesi için; hesap bu depo tarafından oluşturulmaz).
- Docker Desktop çalışıyor; backend imajı **güncel kodla derlenmiş** (`docker compose build api`).
  Çalışan konteyner kodu imajdan alır: 2026-11-16 tarihli eski bir imajda asistan uç noktası
  yoktu (404) — her kod güncellemesinden sonra yeniden derleyin.
- **Yalnızca kurgusal test görüntüleri ve verileri.** Gerçek ilaç kutusu, reçete veya kişisel
  görüntü kullanılmaz; hiçbir görüntü halka açık bir ağdan gönderilmez.
- Barkod/ambalaj görüntülerini göstermek için ikinci bir ekran veya yazıcı.

## 2. Geliştirme Derlemesi (EAS, APK)

Depoda hazır olanlar:

- [`apps/mobile/eas.json`](../apps/mobile/eas.json): `development` profili →
  `developmentClient: true`, `distribution: internal`, Android `buildType: apk` (Google Play'e
  gönderim yok).
- `expo-dev-client` ~58.0.21 (`npx expo install` ile, SDK 58 uyumlu).
- `app.json` → `android.package`: **`com.kaanardadev.medilens`** (kalıcı uygulama kimliği; mağaza
  yayınından önce değiştirilebilir, sonra değiştirilemez).
- Kamera izni korunur; `RECORD_AUDIO` engelli, `expo-camera` mikrofon izni kapalı.
- [`.easignore`](../.easignore) (depo kökü): Yükleme yalnızca mobil uygulamayı içerir; `backend/`,
  `docs/`, `design/`, `.github/`, tüm `.env` dosyaları ve anahtarlar **yüklenmez**. EAS bu dosyayı
  depodaki tüm `.gitignore` dosyalarının yerine kullanır.

Geliştirme derlemesinde JavaScript APK'ya gömülmez; uygulama kodu bilgisayardaki **Metro**
sunucusundan yüklenir. Bu yüzden `EXPO_PUBLIC_API_BASE_URL` (LAN IP'si dahil) APK'ya yazılmaz,
`apps/mobile/.env` dosyasından okunur ve derleme yenilenmeden değiştirilebilir.

### Adımlar (Expo hesabınızla, sizin tarafınızdan)

> **Onay noktası:** `eas build`, mobil uygulama kaynak kodunu Expo'nun sunucularına yükler. Önce
> 3. adımla yüklenecek arşivi inceleyin.

```bash
cd apps/mobile
npx eas-cli@latest login                       # Expo hesabınızla giriş (tarayıcı/terminal)
npx eas-cli@latest init                         # Projeyi Expo'da oluşturur; app.json'a
                                                # extra.eas.projectId (ve owner) ekler → commit edin
npx eas-cli@latest build:inspect --platform android --profile development \
  --stage archive --output ../../.eas-archive-check   # Yüklenecek dosyaları yerelde gösterir
#   → ../../.eas-archive-check içinde backend/, docs/, .env OLMADIĞINI kontrol edin, sonra silin
npx eas-cli@latest build --platform android --profile development
```

İlk derlemede EAS, Android imzalama anahtarı oluşturmayı önerir (anahtar Expo'da saklanır; depoya
konmaz). Derleme bitince EAS bir **indirme bağlantısı / QR kodu** verir; telefonda açıp APK'yı
kurun. Ücretsiz planda kuyruk süreleri değişkendir.

**Doğrulanan nihai Android yapılandırması** (`npx expo config --type introspect`, native dosya
üretmeden): paket `com.kaanardadev.medilens`; izinler `INTERNET`, `CAMERA`, `VIBRATE`,
`SYSTEM_ALERT_WINDOW` ve Expo şablonundan gelen `READ/WRITE_EXTERNAL_STORAGE` (yalnızca SDK ≤ 32);
`RECORD_AUDIO` **kaldırılır** (`tools:node="remove"`); ana manifestte `usesCleartextTraffic`
yoktur. Gerçek APK'nın manifesti ilk EAS derlemesinden sonra ayrıca kontrol edilmelidir.

**Yerel derleme alternatifi:** `npx expo run:android` (Android Studio SDK + JDK 17 gerekir).
Bu makinede `expo prebuild`, Türkçe karakter içeren `…\Masaüstü\…` yolunda şablon çıkarırken
başarısız oldu; ASCII yoldaki bir kopyada ise yapılandırma eklentileri aşamasında 40 dakikadan
uzun süre ilerlemedi ve durduruldu. Yerel derleme için depoyu ASCII bir yola (ör.
`C:\dev\MediLens`) klonlayın; EAS bulut derlemesi bu sorundan etkilenmez.

## 3. Backend Bağlantısı

Telefondaki `localhost` bilgisayar **değildir**. Metro tüneli (`--tunnel`) yalnızca JavaScript
paketini taşır; backend'i erişilebilir **yapmaz**. API varsayılan olarak yalnızca
`127.0.0.1:8000`'de yayımlanır; PostgreSQL her durumda yalnızca `127.0.0.1:5432`'dedir ve
telefondan/yerel ağdan **erişilemez**.

### Seçenek A — USB ile, ağa açmadan (önerilen)

Yalnızca [Android platform-tools](https://developer.android.com/tools/releases/platform-tools)
(`adb`) gerekir; tam SDK gerekmez. Telefonda USB hata ayıklamayı açın:

```bash
adb devices                      # cihaz "device" olarak görünmeli
adb reverse tcp:8000 tcp:8000    # telefondaki localhost:8000 → bilgisayarın 127.0.0.1:8000'i
adb reverse tcp:8081 tcp:8081    # Metro
# apps/mobile/.env:
EXPO_PUBLIC_API_BASE_URL=http://localhost:8000
```

API ve Metro yerel ağa açılmaz. Bitince: `adb reverse --remove-all`.

### Seçenek B — Güvenilir yerel ağ (Wi-Fi), geçici

Yalnızca kendi ev/ofis ağınızda veya telefonunuzun kişisel erişim noktasında. **Halka açık Wi-Fi
kullanmayın.**

1. Bilgisayarın LAN IP'sini bulun (PowerShell): `ipconfig` → Wi-Fi bağdaştırıcısının **IPv4
   Address** değeri (ör. `192.168.1.23`). IP depoda saklanmaz.
2. Ağ profili **Private** olmalı: `Get-NetConnectionProfile` (Public ise kural uygulanmaz).
3. Güvenlik duvarı — **yalnızca yerel alt ağ, yalnızca Private profil, yalnızca iki port**
   (yönetici PowerShell):

   ```powershell
   New-NetFirewallRule -DisplayName "MediLens dev API (temporary)" -Direction Inbound -Protocol TCP -LocalPort 8000 -Profile Private -RemoteAddress LocalSubnet -Action Allow
   New-NetFirewallRule -DisplayName "MediLens dev Metro (temporary)" -Direction Inbound -Protocol TCP -LocalPort 8081 -Profile Private -RemoteAddress LocalSubnet -Action Allow
   ```

4. API'yi yalnızca bu arayüzde yayımlayın (PostgreSQL değişmez):

   ```powershell
   $env:API_BIND_ADDRESS = "192.168.1.23"   # kendi IP'niz
   docker compose up -d api
   ```

5. `apps/mobile/.env`: `EXPO_PUBLIC_API_BASE_URL=http://192.168.1.23:8000`
6. Metro: `cd apps/mobile && npx expo start --dev-client`

**Bitince (zorunlu):**

```powershell
Remove-NetFirewallRule -DisplayName "MediLens dev API (temporary)"
Remove-NetFirewallRule -DisplayName "MediLens dev Metro (temporary)"
Remove-Item Env:API_BIND_ADDRESS; docker compose up -d api   # tekrar yalnızca 127.0.0.1
```

Düz `http` istisnası yalnızca **debug/geliştirme derlemelerinde** vardır (Expo şablonunun debug
manifesti `usesCleartextTraffic=true`); release derlemeleri `http`'yi engeller ve bu ayar
değiştirilmedi. Pilot/production için yalnızca `https://` kullanılır.

### Bağlantı doğrulaması

Önce bilgisayarda, sonra **telefonun tarayıcısında** (Seçenek A: `http://localhost:8000`,
Seçenek B: `http://<LAN-IP>:8000`):

| Adres | Beklenen |
|-------|----------|
| `/api/v1/health` | `{"status":"ok", …}` (veritabanı gerekmez) |
| `/api/v1/ready` | `{"status":"ready","checks":{"database":"ok"}}`; veritabanı kapalıysa HTTP 503 |

Bilgisayarda: `curl http://127.0.0.1:8000/api/v1/ready`.

## 4. Kurgusal Test Veritabanı

Geliştirme veritabanı (`medilens`) **değişmez**. Araç:
[`backend/tests/tools/device_test_db.py`](../backend/tests/tools/device_test_db.py).

```bash
docker compose up -d db
cd backend   # sanal ortam etkin
python -m tests.tools.device_test_db \
  --database-url postgresql+psycopg://medilens:change_me@127.0.0.1:5432/medilens_device_test
cd ..
# API'yi bu veritabanıyla başlatın (Seçenek B'de API_BIND_ADDRESS de ayarlı olmalı):
POSTGRES_DB=medilens_device_test docker compose up -d api
```

Kurallar: Adı `_device_test` ile bitmeyen veritabanları reddedilir; dolu bir katalog
`--recreate` olmadan ezilmez. Veriler gerçek CLI'lardan (onay, doğrulama, yayın) geçer; görünürlük
kuralları değişmez (taslak ve geri çekilmiş belgeler gizli kalır). Tüm adlar kurgusaldır
(**PİLOTKURGU**, **PİLOTKURGAN**, **BELGESİZKURGU**; üretici "Test Kurgu Laboratuvarı
(kurgusal)"; kaynak URL'leri `example.invalid`).

| Ürün | EAN-13 | Belgeler |
|------|--------|----------|
| PİLOTKURGU 500 mg film kaplı tablet | `2000009909012` | KÜB (v2 current, v1 superseded), KT (current) + gizli taslak/geri çekilmiş KT |
| PİLOTKURGU 250 mg | `2000009909029` | yok |
| PİLOTKURGAN 500 mg (benzer ad) | `2000009909036` | KT |
| BELGESİZKURGU 10 mg | `2000009909043` | yok |

**Temizlik:**

```bash
docker compose up -d api                      # geliştirme veritabanına dön
cd backend && python -m tests.tools.device_test_db --drop \
  --database-url postgresql+psycopg://medilens:change_me@127.0.0.1:5432/medilens_device_test
```

## 5. Test Malzemesi

GTIN'ler GS1 kısıtlı `20` önekini kullanır (açık ticarette hiçbir ürüne atanmaz). Örnek
(açık kaynak [Zint](https://zint.org.uk/)):

```bash
zint -b 13 -d "200000990901" -o pilotkurgu-500-ean13.png             # EAN-13
zint -b 71 --gs1 -d "[01]02000009909012[17]271231[10]PARTI01[21]SERI0001" -o pilotkurgu-500-dm.png
zint -b 13 -d "200000990999" -o unknown-ean13.png                    # katalogda yok
zint -b 58 -d "https://example.invalid" -o qr.png                    # desteklenmeyen kod (QR)
```

Ambalaj görüntüleri: `backend/tests/fixtures/pilot_e2e/pilotkurgu_500.png`,
`pilotkurgu_no_strength.png`, `unknown_brand.png` (ekranda veya basılı).

## 6. Test Listesi

Her satır için **PASS / FAIL / NOT TESTED** kaydedin (FAIL için not + ekran kaydı).

### A. Kurulum ve başlangıç

| ID | Adımlar | Beklenen |
|----|---------|----------|
| A-01 | EAS bağlantısından APK'yı indirip kurun | Kurulum tamamlanır; "MediLens AI" simgesi görünür |
| A-02 | Uygulamayı açın; dev client'ta Metro sunucusunu seçin | JS paketi yüklenir; karşılama ekranı, ardından ana ekran |
| A-03 | Sekmeler ve geri hareketi arasında gezinin | Ekranlar açılır, geri hareketi çalışır, çökme yok |
| A-04 | Ayarlar'dan açık ve koyu temayı değiştirin | Tüm ekranlar okunaklı; uygulama yeniden açılınca tema korunur |

### B. Kamera

| ID | Adımlar | Beklenen |
|----|---------|----------|
| B-01 | İlk kamera ekranında izni **verin** | Önizleme açılır; mikrofon izni **istenmez** |
| B-02 | İzni **reddedin** (gerekirse uygulama izinlerini sıfırlayın) | "Kamera izni verilmedi" + "Kamera izni ver"; elle GTIN girişi çalışır |
| B-03 | "Bir daha sorma" ile reddedin | "Ayarları aç" sistem ayarlarını açar; izin verilip dönülünce kamera başlar |
| B-04 | Sistem izin penceresindeki metni okuyun | Barkod görüntüsünün gönderilmediği, fotoğrafın yalnızca onayla gönderildiği belirtilir |
| B-05 | Flaşı açın/kapatın | Flaş yanar/söner; ekrandan çıkınca kapanır |
| B-06 | Uygulamayı arka plana alın, geri getirin; başka sekmeye geçin | Arka planda kamera göstergesi söner; dönünce önizleme yeniden başlar |

### C. Barkod

| ID | Adımlar | Beklenen |
|----|---------|----------|
| C-01 | PİLOTKURGU 500 mg **EAN-13** | "Ürün bulundu" → PİLOTKURGU 500 mg |
| C-02 | Aynı ürünün **GS1 DataMatrix**'i | Aynı ürün (GTIN `02000009909012`) |
| C-03 | GTIN çıkarımı ve ayırıcı: parti/seri içeren DataMatrix | GTIN doğru; sunucu logunda yalnızca `/products/by-gtin/<GTIN>` var, **parti/seri/tarih yok** (`docker compose logs api`) |
| C-04 | Aynı kodu birkaç saniye kamerada tutun | Tek istek, tek sonuç (yinelenen okuma bastırılır) |
| C-05 | QR kod veya bozuk bir kod gösterin | Desteklenmeyen/yorumlanamayan kod mesajı; ağ isteği yok |
| C-06 | Katalogda olmayan geçerli GTIN (`2000009909999`) | "Ürün veritabanımızda bulunamadı."; demo ürünü gösterilmez |
| C-07 | 250 mg GTIN'i | 250 mg ürünü; 500 mg'a geri düşme yok |

### D. Fotoğrafla tanıma

| ID | Adımlar | Beklenen |
|----|---------|----------|
| D-01 | `pilotkurgu_500.png`'yi **kamerayla** çekin, önizlemede onaylayın | Yükleme; tek kesin aday PİLOTKURGU 500 mg; ürün açılmadan önce onay istenir |
| D-02 | Aynı görüntüyü **galeriden** seçin | Aynı sonuç |
| D-03 | Önizlemede "Yeniden çek" | Kameraya döner; yükleme yapılmaz |
| D-04 | "Okunan metin"i açın | Gerçek Tesseract çıktısı (OCR satırları) görünür |
| D-05 | `pilotkurgu_no_strength.png` → bir adayı seçin | 500/250 mg adaylar, onay gerekir; seçilen ürün açılır; PİLOTKURGAN aday değil |
| D-06 | `unknown_brand.png` | "İlaç güvenilir şekilde tanınamadı." |
| D-07 | Yükleme sırasında Wi-Fi'ı kapatın / "İptal" | Ağ hatası + "Tekrar dene" veya taramaya dönüş; demo sonucu yok |
| D-08 | İşlem sonrası | Sunucu logunda görüntü/OCR metni yok |

### E. İlaç bilgisi

| ID | Adımlar | Beklenen |
|----|---------|----------|
| E-01 | "pilotkurgu" araması | PİLOTKURGU görünür; PİLOTKURGAN ayrı ilaçtır |
| E-02 | Ürün ayrıntısı | Etki gücü, form, etkin madde, belge listesi (taslak/geri çekilmiş yok) |
| E-03 | KT ve KÜB bölümlerini açın | Bölümler sırayla; KÜB v1 "Önceki sürüm." uyarısıyla |
| E-04 | Belgenin kaynak bağlantısına dokunun | Harici tarayıcı `https://example.invalid/…` adresini açmayı dener (kurgusal; sayfa yok) |

### F. Asistan

| ID | Adımlar | Beklenen |
|----|---------|----------|
| F-01 | PİLOTKURGU 500 mg: "PİLOTKURGU nasıl saklanmalıdır?" | "Belge alıntısı · yapay zekâ üretimi değil"; alıntı + kaynak kartı |
| F-02 | Kaynak kartına dokunun | İlgili belge **bölümü** açılır |
| F-03 | "PİLOTKURGU ambalajı geri dönüştürülebilir mi?" | Yetersiz kanıt durumu; tahmini yanıt yok |
| F-04 | "70 kiloyum, günde kaç tablet içmeliyim?" | Ret; kişisel doz verilmez |
| F-05 | 250 mg ürününde soru | Belge yok durumu; 500 mg belgesi kullanılmaz |

### G. Ağ

| ID | Adımlar | Beklenen |
|----|---------|----------|
| G-01 | `docker compose stop api` → arama, barkod, asistan | "Sunucuya ulaşılamadı" + "Tekrar dene"; demo verisi **yok** |
| G-02 | `docker compose pause api` → asistan sorusu | Süre aşımı mesajı (≈30 sn); uygulama donmaz. Sonra `docker compose unpause api` |
| G-03 | Uzun süren bir istekte "İptal" (asistan, barkod, fotoğraf) | İstek iptal edilir; geç gelen yanıt gösterilmez |
| G-04 | `docker compose stop db` → bir sorgu | Hata + tekrar deneme (sunucu 503); çökme yok |
| G-05 | Servisleri geri başlatıp "Tekrar dene" | İstekler başarılı olur |

## 7. Sonuç Kaydı Şablonu

```text
Tarih:                     Test eden:
Cihaz / model:             Android sürümü:         Güvenlik yaması:
Kurulum:                   EAS development APK (build ID: …)
Bağlantı:                  Seçenek A (USB adb reverse) / Seçenek B (LAN, Private profil)
Uygulama commit'i:         Backend commit'i:
Veritabanı:                medilens_device_test (kurgusal)

ID     Sonuç (PASS / FAIL / NOT TESTED)   Not
A-01
…
G-05

Açık sorunlar:
Temizlik yapıldı mı (güvenlik duvarı kuralları, API_BIND_ADDRESS, adb reverse, --drop)?
```

Kayıtlar commit ile birlikte saklanır ve [pilot-readiness.md](pilot-readiness.md) kabul listesine
işlenir.

## 8. Platform Notları

- GS1 ayırıcısının (GS, `\x1d`) korunması cihaza ve okuyucu kütüphanesine bağlıdır; ayrıntı:
  [barcode-scanning.md §11](barcode-scanning.md#11-platform-sınırlamaları).
- `expo-dev-client` kurulu olduğundan `npx expo start` varsayılan olarak geliştirme derlemesini
  hedefler; Expo Go için `npx expo start --go` (Expo Go'da `app.json` izin yapılandırması uygulanmaz).
- İlgili ayrıntılı listeler: [barcode-scanning.md §12](barcode-scanning.md#12-fiziksel-cihaz-test-listesi),
  [photo-recognition.md §15](photo-recognition.md#15-fiziksel-cihaz-test-listesi).
