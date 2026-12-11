# Android Fiziksel Cihaz Test Prosedürü

Bu prosedür uygulamanın **gerçek bir Android telefonda** doğrulanması içindir. Jest testleri
kamera ve ağı taklit eder; JavaScript dışa aktarımı (`expo export`) kurulabilir bir APK değildir;
web ekran görüntüleri cihaz testinin **yerine geçmez**.

## 0. Doğrulama Aşamaları

Bu dört aşama birbirinden ayrıdır; biri diğerinin yerine geçmez.

| Aşama | Anlamı | Durum |
|-------|--------|-------|
| 1. Yapılandırma hazır | GitHub Actions iş akışı, `expo-dev-client`, Android paket kimliği, LAN/USB kurulum yönergeleri, cihaz test veritabanı aracı | ✅ Hazırlandı (`test/android-device-validation`) |
| 2. APK derlendi | GitHub Actions'ta gerçek bir APK çıktısı üretildi ve doğrulandı | Otomatik: geçerli sonuç, [Android APK build](https://github.com/kaanarda-dev/medilens-ai/actions/workflows/android-apk-build.yml) iş akışının son çalıştırmasıdır |
| 3. APK cihaza kuruldu | APK telefonda açıldı ve Metro'ya bağlandı | ⏳ Yapılmadı |
| 4. Donanım testleri geçti | §6 listesi bir cihazda uygulandı ve §7 şablonuyla kaydedildi | ⏳ Yapılmadı |

Bir özellik, §7'deki şablonla kaydedilmeden "cihazda doğrulandı" sayılmaz.

## 1. Ön Koşullar

- 64 bit ARM (`arm64-v8a`) Android 10+ telefon; hedef cihaz Xiaomi Redmi Note 13 Pro.
- Depoya erişimi olan bir GitHub hesabı (depo özeldir; APK yalnızca oturum açıkken indirilir).
- Bilgisayarda Node.js 22 ve `cd apps/mobile && npm ci` (Metro için).
- Docker Desktop çalışıyor; backend imajı **güncel kodla derlenmiş** (`docker compose build api`).
  Çalışan konteyner kodu imajdan alır: 2026-11-16 tarihli eski bir imajda asistan uç noktası
  yoktu (404) — her kod güncellemesinden sonra yeniden derleyin.
- **Yalnızca kurgusal test görüntüleri ve verileri.** Gerçek ilaç kutusu, reçete veya kişisel
  görüntü kullanılmaz; hiçbir görüntü halka açık bir ağdan gönderilmez.
- Barkod/ambalaj görüntülerini göstermek için ikinci bir ekran veya yazıcı.

## 2. Geliştirme Derlemesi (GitHub Actions, APK)

APK'yı [`android-apk-build.yml`](../.github/workflows/android-apk-build.yml) iş akışı GitHub'ın
Ubuntu makinesinde derler: `npm ci` → `expo prebuild` → Gradle `assembleDebug` → APK denetimi →
artifact yükleme. EAS, Google Play ve gizli anahtar kullanılmaz.

> **Bu bağımsız (standalone) bir uygulama değildir.** JavaScript APK'ya gömülmez; uygulama kodu
> bilgisayardaki **Metro** sunucusundan yüklenir. Metro çalışmıyorsa uygulama açılmaz.

Bu yüzden `EXPO_PUBLIC_API_BASE_URL` (LAN IP'si dahil) APK'ya yazılmaz; `apps/mobile/.env`
dosyasından okunur ve APK yeniden derlenmeden değiştirilebilir. Yalnızca JavaScript değiştiyse yeni
APK gerekmez; native bağımlılıklar veya `app.json` değiştiyse gerekir.

APK, Expo şablonunun **herkese açık debug anahtarıyla** imzalanır: yalnızca test içindir, dağıtılmaz.

### 2.1 Derlemeyi başlatma

- **Pull request:** `app.json`, `package.json`, `package-lock.json`, `assets/` veya iş akışı dosyası
  değişen PR'larda otomatik çalışır (fork'lardan gelen PR'lar derlenmez).
- **Elle:** Actions → *Android APK build* → **Run workflow**. GitHub bu düğmeyi ancak iş akışı
  dosyası `main` dalına girdikten sonra gösterir.

### 2.2 APK'yı indirme

1. GitHub'da **Actions → Android APK build** → son başarılı çalıştırmayı açın.
2. Sayfanın altındaki **Artifacts** bölümünden `medilens-dev-client-arm64-v8a-<commit>` dosyasını
   indirin. GitHub bunu **ZIP** olarak verir ve 14 gün sonra siler (sonrasında yeniden derleyin).
3. ZIP'i açın; içinde aynı adlı `.apk` vardır. Telefonda indirdiyseniz **Dosya Yöneticisi**'nde ZIP'e
   dokunup **Çıkart** deyin. Bilgisayarda indirdiyseniz yalnızca `.apk`'yı USB (dosya aktarımı) ile
   telefonun `Download` klasörüne kopyalayın.

GitHub CLI ile: `gh run download <run-id> --dir medilens-apk` (ZIP'i kendisi açar).

İsteğe bağlı bütünlük denetimi: `Get-FileHash .\<dosya>.apk` sonucu, çalıştırma özetindeki
**APK SHA-256** değeriyle aynı olmalıdır.

### 2.3 Redmi Note 13 Pro'ya kurma (HyperOS / MIUI)

Menü adları sürüme göre değişebilir; bulamazsanız Ayarlar'da "bilinmeyen uygulamalar" diye arayın.

1. **Dosya Yöneticisi**'nde `.apk`'ya dokunun. "Bu kaynaktan yüklemeye izin verilmiyor" uyarısında
   **Ayarlar**'a dokunup yalnızca bu uygulama için izin verin. Elle: Ayarlar → Gizlilik koruması →
   Özel izinler → **Bilinmeyen uygulamaları yükle** → Dosya Yöneticisi → **Bu kaynaktan izin ver**.
2. Geri dönüp **Yükle**'ye dokunun. Xiaomi güvenlik taraması veya Play Protect uyarısı çıkabilir;
   paket adının `com.kaanardadev.medilens` olduğunu kontrol edip devam edin.
3. Kurulumdan sonra aynı menüden izni **kapatın**.

USB ile kurulum (isteğe bağlı): `adb install -r <dosya>.apk`. Xiaomi bunun için Geliştirici
seçenekleri'nde **USB hata ayıklama**'ya ek olarak **USB ile yükle** ayarını ister.

"Uygulama yüklenmedi" hatasında: farklı anahtarla imzalanmış eski bir MediLens kopyası varsa kaldırın.

### 2.4 Metro'yu ve uygulamayı başlatma

Önce §3'teki bağlantı seçeneklerinden birini ve §4'teki test veritabanını hazırlayın. APK'nın
derlendiği commit'i kullanın ve paketlerin kilit dosyasıyla aynı olması için `npm ci` çalıştırın.

```powershell
cd apps/mobile
npm ci
npx expo start --dev-client --localhost   # Seçenek A (USB)
npx expo start --dev-client               # Seçenek B (Wi-Fi)
```

Telefonda **MediLens AI**'ı açın. Geliştirme istemcisi ekranında listelenen sunucuyu seçin; listede
yoksa adresi elle girin: Seçenek A `http://localhost:8081`, Seçenek B `http://<LAN-IP>:8081`. İlk
paketleme birkaç dakika sürebilir. `.env` değiştiyse Metro'yu durdurup `--clear` ile başlatın.

### 2.5 Doğrulanan APK yapılandırması

İş akışı, derlenen APK'yı `aapt2` ve `apksigner` ile denetler; aşağıdakilerden biri farklıysa
derleme **başarısız olur**:

| Denetim | Beklenen |
|---------|----------|
| Paket kimliği | `com.kaanardadev.medilens` |
| ABI | yalnızca `arm64-v8a` |
| Uygulama izinleri | `CAMERA`, `INTERNET`, `VIBRATE`, `SYSTEM_ALERT_WINDOW`, `READ/WRITE_EXTERNAL_STORAGE` (SDK ≤ 32) |
| Kütüphane izinleri | `ACCESS_NETWORK_STATE`; yalnızca debug derlemesinde Metro'ya erişim için `ACCESS_LOCAL_NETWORK` (Android 17+ telefonda izin sorulur) ve `CHANGE_WIFI_MULTICAST_STATE`; AndroidX'in uygulamaya özel `DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION` izni |
| Mikrofon | `RECORD_AUDIO` **yok** |
| Düz HTTP | Yalnızca debug manifestinde açık; ana manifestte yok |
| JavaScript paketi | APK'da **yok** (Metro gerekir) |

**Yerel derleme:** Bu makinede Android SDK yoktur ve `expo prebuild`, Türkçe karakter içeren
`…\Masaüstü\…` yolunda başarısız oldu. Gerekirse depoyu ASCII bir yola (ör. `C:\dev\MediLens`)
klonlayın. [`eas.json`](../apps/mobile/eas.json) ve [`.easignore`](../.easignore) depoda durur ancak
bu akışta kullanılmaz.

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

API yerel ağa açılmaz. Windows Güvenlik Duvarı Node.js için izin sorarsa **İptal** deyin; USB
bağlantısı için ağ izni gerekmez. Bitince: `adb reverse --remove-all`.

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
6. Metro'yu §2.4'teki gibi başlatın.

Yönlendiricide port yönlendirme açmayın ve API için tünel kullanmayın: API internete açılmamalıdır.

**Bitince (zorunlu):**

```powershell
Remove-NetFirewallRule -DisplayName "MediLens dev API (temporary)"
Remove-NetFirewallRule -DisplayName "MediLens dev Metro (temporary)"
Remove-Item Env:API_BIND_ADDRESS
docker compose up -d api   # tekrar yalnızca 127.0.0.1 (POSTGRES_DB için §4 Temizlik)
docker compose ps          # API ve PostgreSQL yalnızca 127.0.0.1'de görünmeli
```

Düz `http` istisnası yalnızca **debug/geliştirme derlemelerinde** vardır (Expo şablonunun debug
manifesti `usesCleartextTraffic=true`); release derlemeleri `http`'yi engeller ve bu ayar
değiştirilmedi. Pilot/production için yalnızca `https://` kullanılır.

### Bağlantı doğrulaması

Önce bilgisayarda, sonra **telefonun tarayıcısında** aynı adresi açın (Seçenek A:
`http://localhost:8000`, Seçenek B: `http://<LAN-IP>:8000`):

| Adres | Beklenen |
|-------|----------|
| `/api/v1/health` | `{"status":"ok", …}` (veritabanı gerekmez) |
| `/api/v1/ready` | `{"status":"ready","checks":{"database":"ok"}}`; veritabanı kapalıysa HTTP 503 |

Bilgisayarda (PowerShell): `curl.exe http://127.0.0.1:8000/api/v1/ready`. Seçenek B'de API yalnızca
LAN IP'sinde yayımlandığı için `127.0.0.1` yanıt **vermez**; LAN IP'sini kullanın. PostgreSQL'in kapalı
olduğunu da doğrulayın: `Test-NetConnection <LAN-IP> -Port 5432` → `TcpTestSucceeded : False`.

## 4. Kurgusal Test Veritabanı

Geliştirme veritabanı (`medilens`) **değişmez**. Araç:
[`backend/tests/tools/device_test_db.py`](../backend/tests/tools/device_test_db.py).

```powershell
docker compose up -d db
cd backend   # sanal ortam: .\.venv\Scripts\Activate.ps1
python -m tests.tools.device_test_db --database-url "postgresql+psycopg://medilens:change_me@127.0.0.1:5432/medilens_device_test"
cd ..
docker compose build api
# API'yi bu veritabanıyla başlatın (Seçenek B'de API_BIND_ADDRESS de aynı pencerede ayarlı olmalı):
$env:POSTGRES_DB = "medilens_device_test"
docker compose up -d api
```

`change_me`, `.env.example` içindeki yerel geliştirme değeridir; `.env` dosyanızda farklıysa onu
kullanın. `$env:` değişkenleri yalnızca o PowerShell penceresinde geçerlidir: test boyunca API'yi
**aynı pencereden** yönetin, yoksa API geliştirme veritabanına döner.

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

```powershell
Remove-Item Env:POSTGRES_DB
docker compose up -d api                      # geliştirme veritabanına dön
cd backend
python -m tests.tools.device_test_db --drop --database-url "postgresql+psycopg://medilens:change_me@127.0.0.1:5432/medilens_device_test"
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

39 testi A'dan G'ye sırayla uygulayın (G grubu servisleri durdurur, en sona bırakın). Her satır için
**PASS / FAIL / NOT TESTED** kaydedin (FAIL için not + ekran kaydı); sonuçları §7 şablonuna yazın.

### A. Kurulum ve başlangıç

| ID | Adımlar | Beklenen |
|----|---------|----------|
| A-01 | GitHub Actions APK'sını indirip kurun (§2.2–2.3) | Kurulum tamamlanır; "MediLens AI" simgesi görünür |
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
Kurulum:                   GitHub Actions debug APK (run ID: …)
Bağlantı:                  Seçenek A (USB adb reverse) / Seçenek B (LAN, Private profil)
Uygulama commit'i:         Backend commit'i:
Veritabanı:                medilens_device_test (kurgusal)

ID     Sonuç (PASS / FAIL / NOT TESTED)   Not
A-01
…
G-05

Açık sorunlar:
Temizlik yapıldı mı (güvenlik duvarı kuralları, API_BIND_ADDRESS, POSTGRES_DB, adb reverse, --drop,
bilinmeyen kaynak izni)?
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
