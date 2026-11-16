# MediLens AI — Barkod ve GS1 Karekod Okuma (Kilometre Taşı 5)

Bu belge, mobil uygulamadaki **gerçek kamera ile barkod okuma** özelliğini açıklar: desteklenen
kod türleri, GS1 ayrıştırma kuralları, kamera izinleri, API sorgu akışı, demo modu, gizlilik
kuralları, hata durumları, testler ve platform sınırlamaları.

> **Önemli:** Barkod veya karekod okumak ürünün **orijinal olduğunu doğrulamaz**. Uygulama
> Türkiye İlaç Takip Sistemi'ne (İTS) bağlanmaz. Ekran yalnızca iki şeyi gösterir:
> **(1)** kod çözüldü, **(2)** ürün MediLens veri tabanında (veya demo kataloğunda) bulundu /
> bulunamadı. Resmî orijinallik doğrulaması uygulanmamıştır.

## 1. Kapsam ve Bileşenler

| Dosya | Görev |
|-------|-------|
| `apps/mobile/src/app/barcode.tsx` | Barkod Tarayıcı ekranı (Claude Design "07 · Barkod Tarayıcı"); `CameraView` önizlemesi tasarımdaki tarama çerçevesinin içindedir |
| `src/features/barcode/gs1.ts` | GS1 ayrıştırıcı: EAN-13, GS1 DataMatrix eleman dizileri, GTIN çıkarma, hata nedenleri |
| `src/features/barcode/scannerMachine.ts` | Saf (UI'sız) durum makinesi ve durum türetme |
| `src/features/barcode/useBarcodeScanner.ts` | İzin, tarama kilidi, iptal edilebilir sorgu, odak/arka plan yönetimi |
| `src/features/barcode/lookup.ts` | Kamera, elle giriş ve demo eyleminin **ortak** GTIN → ürün sorgusu |
| `src/components/ScanResultSheet.tsx` | Sonuç alt sayfası (bulundu / bulunamadı / geçersiz kod / ağ hatası) |

Kamera paketi: `expo-camera` (Expo SDK 58 ile uyumlu sürüm, `npx expo install expo-camera`).
Arka uçta değişiklik yoktur; mevcut `GET /api/v1/products/by-gtin/{gtin}` uç noktası kullanılır.

## 2. Desteklenen Kod Türleri

| Tür | expo-camera adı | Davranış |
|-----|-----------------|----------|
| GS1 DataMatrix (Karekod) | `datamatrix` | GS1 eleman dizisi ayrıştırılır; yalnızca AI (01) GTIN kullanılır |
| EAN-13 | `ean13` | 13 hane + kontrol hanesi doğrulanır; başına `0` eklenerek GTIN-14 yapılır |

Başka türler (QR, Code 128, UPC-E, ITF-14 …) **etkinleştirilmemiştir**: Türkiye'deki ilaç
kutularında ürün numarası GS1 DataMatrix ve EAN-13 ile taşınır; ek türler yanlış pozitif okuma
riskini ve işlemci yükünü artırır. UPC-A kodları iOS'ta EAN-13 olarak (başında `0` ile)
raporlanır ve aynı yoldan işlenir.

## 3. GS1 Ayrıştırma Davranışı

### 3.1 Desteklenen uygulama tanımlayıcıları (AI)

| AI | Anlam | Uzunluk | Kullanımı |
|----|-------|---------|-----------|
| (01) | GTIN | Sabit, 14 hane | Kontrol hanesi doğrulanır; **sorguda kullanılan tek alan** |
| (17) | Son kullanma tarihi | Sabit, 6 hane (YYAAGG) | Yapı doğrulanır (ay 01–12, gün 00–31; `00` = ay sonu); saklanmaz |
| (10) | Seri/parti (lot) numarası | Değişken, en çok 20 karakter (GS1 CSET 82) | Yapı doğrulanır; saklanmaz |
| (21) | Seri numarası | Değişken, en çok 20 karakter (GS1 CSET 82) | Yapı doğrulanır; saklanmaz |

Diğer AI'lar (ör. (11) üretim tarihi, (714) gibi ulusal numaralar) **atlanır**: GS1 Genel
Spesifikasyonlarındaki "önceden tanımlı uzunluk" tablosuna (ilk iki haneye göre: 00, 01–04,
11–20, 31–36, 41) göre sabit uzunlukta, aksi hâlde bir sonraki ayırıcıya kadar değişken
uzunlukta kabul edilir. Değerleri tutulmaz; yalnızca varlıkları test amacıyla raporlanır.

### 3.2 Ayırıcılar ve tarayıcı çıktısı

- **FNC1 / grup ayırıcı:** Değişken uzunluklu bir alandan sonra gelen FNC1, tarayıcılar
  tarafından ASCII **GS (U+001D)** karakteri olarak iletilir. ML Kit (Android) ve AVFoundation
  (iOS) bu temsili kullanır.
- **Baştaki FNC1** (GS1 sembolü işareti) GS olarak gelirse yok sayılır.
- **AIM sembol tanımlayıcısı** önekleri kabul edilir: `]d2` (GS1 DataMatrix), `]C1`, `]Q3`.
  `]d1` gibi GS1 olmayan önekler "desteklenmiyor" olarak raporlanır.
- Sabit uzunluklu bir alandan sonra gereksiz bir GS ve verinin sonundaki GS tolere edilir.
- Android'de `expo-camera`, ML Kit'in **ham değerini** (`raw`) de iletir; GS karakterlerini
  koruduğu için varsa o kullanılır, yoksa `data` kullanılır.
- Parantezli insan-okunur biçim (`(01)…(17)…`) kameradan gelmediği için desteklenmez.

### 3.3 Sıra bağımsızlığı ve belirsizlik

- AI'lar **herhangi bir sırada** gelebilir; ayrıştırıcı sabit bir sıra varsaymaz.
- **Tahmin yürütülmez.** Şu durumlarda kod reddedilir:
  - Değişken bir alan 20 karakteri aşarsa (eksik ayırıcı) → `ambiguous`
  - (01) alanı yoksa ama değişken bir alanın içinde `01` + geçerli 14 haneli GTIN görünüyorsa
    (ayırıcı kaybolmuş olabilir) → `ambiguous`
  - Aynı AI iki kez geçerse, tarih geçersizse, alan boşsa veya izin verilmeyen karakter varsa
    → `malformed`
  - Sabit uzunluklu alan eksik veya içinde GS varsa → `truncated`
- Rastgele bir rakam dizisi GTIN kabul edilmez: DataMatrix içindeki 13 haneli çıplak bir sayı
  GS1 yapısına uymadığı için reddedilir.

### 3.4 Hata nedenleri

| Neden | Anlam | Kullanıcıya gösterilen |
|-------|-------|------------------------|
| `check_digit` | GTIN/EAN kontrol hanesi yanlış | "Kodun kontrol hanesi geçersiz…" |
| `truncated` | Kod eksik okundu | "Kod eksik okundu…" |
| `ambiguous` | Alan sınırları güvenle belirlenemiyor | "…Tahmin yürütmemek için kod kullanılmadı." |
| `no_gtin` | Geçerli GS1 verisi, ama (01) yok | "Kod okundu ancak ürün numarası (GTIN) içermiyor." |
| `malformed` | GS1 yapısına aykırı | "Kod yorumlanamadı. GS1 yapısına uymuyor." |
| `unsupported` | GS1 olmayan içerik / desteklenmeyen tür | "Bu kod türü desteklenmiyor…" |

Hata mesajları taranan içeriği **asla** tekrar etmez.

### 3.5 Sentetik örnekler

Aşağıdaki değerler tamamen kurgusaldır. GS1 `20` öneki "kısıtlı dolaşım" içindir ve gerçek
ürünlere atanmaz; seri ve parti numaraları uydurmadır. `<GS>` = U+001D; boşluklar yalnızca
okunabilirlik içindir (gerçek veride yoktur).

| Girdi | Sonuç |
|-------|-------|
| EAN-13 `2000000000015` | GTIN `02000000000015` |
| `<GS> 01 02000000000015 17 271231 10 LOT-A1 <GS> 21 SYNTH0001` | GTIN `02000000000015` (son kullanma, parti, seri atılır) |
| `<GS> 21 SYNTH0001 <GS> 10 LOT-A1 <GS> 17 271231 01 02000000000015` | Aynı GTIN (farklı sıra) |
| `]d2 01 02000000000015 21 S1` | GTIN `02000000000015` |
| `01 02000000000016 …` | `check_digit` |
| `21 SN1 01 02000000000015` (GTIN'den önce ayırıcı yok) | `ambiguous` |
| `https://example.invalid/x` | `unsupported` |

Kurgusal ürün eşleşmesi: API testlerinde `02000000000015` → "Testilin" (test verisi), demo
kataloğunda `02000000000008` (EAN-13 `2000000000008`) → "Kurgulin 500 mg".

## 4. Kamera İzinleri

- Yalnızca **kamera** izni istenir. Mikrofon izni istenmez:
  - `app.json` → `expo-camera` eklentisi: `microphonePermission: false`,
    `recordAudioAndroid: false`
  - `android.blockedPermissions: ["android.permission.RECORD_AUDIO"]` — `expo-image-picker`
    eklentisinin varsayılan olarak eklediği mikrofon iznini de birleştirilmiş manifestten
    kaldırır (uygulama video kaydetmez).
- iOS izin metni (`NSCameraUsageDescription`): "MediLens AI, ilaç kutusundaki barkodu ve
  karekodu (GS1 DataMatrix) okumak için kameranızı kullanır. Görüntü kaydedilmez veya
  gönderilmez."
- Akış:
  1. Kullanıcı henüz karar vermediyse ekran açılınca izin **bir kez** istenir.
  2. Reddedilirse "Kamera izni verilmedi" durumu ve **"Kamera izni ver"** düğmesi gösterilir.
  3. Kalıcı reddedildiyse (`canAskAgain = false`) **"Ayarları aç"** düğmesi sistem ayarlarını
     açar; uygulamaya dönüldüğünde izin yeniden okunur.
  4. Her durumda **elle GTIN girişi** ve demo eylemi kullanılabilir kalır.
- Yerel kod değiştiği için uygulama Expo Go yerine bir **geliştirme derlemesi** ile
  çalıştırılmalıdır (`npx expo run:android` veya `eas build --profile development`). Expo Go,
  `expo-camera`'yı içerir; ancak `app.json`'daki izin metni ve engellenen izinler yalnızca
  kendi derlemenizde uygulanır.

### Kamera yaşam döngüsü

- `CameraView` yalnızca ekran **odaktayken**, uygulama **ön plandayken** ve izin verilmişken
  bağlanır (mount). Ürün ayrıntısına geçildiğinde, ekran kapatıldığında veya uygulama arka
  plana alındığında kamera bileşeni kaldırılır ve oturum kapanır.
- Flaş (`enableTorch`) yalnızca kamera hazırken açılabilir; ekran odağı kaybedince kapatılır.
- Kamera başlatılamazsa (`onMountError`) "Kamera başlatılamadı" durumu ve
  **"Kamerayı yeniden başlat"** düğmesi gösterilir.

## 5. Durum Makinesi

```text
idle → requesting_permission → permission_denied ──(izin ver / ayarlar)──┐
                             ↘ scanning ←────────────────────────────────┘
scanning ──(kod)──→ processing ──→ product_found
         └─(geçersiz)→ invalid_code   ├→ product_not_found
                                      └→ network_error ──(Tekrar dene)──→ processing
her sonuç ──(Tekrar tara)──→ scanning          processing ──(İptal / ekrandan çıkış)──→ scanning
```

Ek durum: `camera_unavailable` (kamera başlatılamadı).

- **Yinelenen okumaları önleme:** Kod kabul edildiği anda bir `ref` kilidi **eşzamanlı** olarak
  kapanır; ayrıca sonuç gösterilirken `onBarcodeScanned` kameraya hiç verilmez. Kamera aynı kodu
  saniyede onlarca kez bildirse de tek istek yapılır. Yapay gecikme yoktur.
- **İptal ve eski yanıtlar:** Her sorgu bir `AbortController` ve artan bir istek kimliği taşır.
  "İptal", "Tekrar tara", ekrandan çıkış veya arka plana geçiş isteği iptal eder; geç gelen
  yanıt kimliği eşleşmediği için yok sayılır.
- Tarama yalnızca kullanıcı **"Tekrar tara"** dediğinde yeniden başlar.

## 6. API Sorgu Akışı

1. Kamera bir kod bildirir (`type`, `data`, Android'de `raw`).
2. Tür kontrol edilir (`datamatrix` / `ean13`, aksi hâlde `unsupported`).
3. Kod ayrıştırılır ve doğrulanır; **yalnızca GTIN-14** elde tutulur.
4. `GET /api/v1/products/by-gtin/{gtin}` (demo modunda demo kataloğu) sorgulanır.
5. Sonuç gösterilir:

| Sonuç | Ekran |
|-------|-------|
| 200 | "Ürün bulundu" — ürün adı, "Kod çözüldü", "Ürün MediLens veri tabanında bulundu", "Orijinallik doğrulaması yapılmadı" satırları ve İTS notu. **"Ürün bilgisini aç"** ürün ayrıntısına `source` parametresiyle gider |
| 404 | **"Ürün veritabanımızda bulunamadı."** — ürünün sahte, güvensiz veya geçersiz olduğu ima edilmez. Eylemler: **Tekrar tara**, **Barkodu elle gir**, **İlaç adıyla ara** |
| 422 | "Kod yorumlanamadı" (sunucu GTIN'i reddetti) |
| Ağ hatası / zaman aşımı / 5xx | "Ürün sorgulanamadı" + **Tekrar dene**. Demo verisine **geçilmez** |

Kamera, elle giriş ve demo eylemi aynı `lookupProductByGtin()` fonksiyonunu kullanır.

## 7. Elle GTIN Girişi

- 8, 12, 13 veya 14 haneli GTIN kabul edilir (yalnızca rakam); kontrol hanesi doğrulanır ve
  GTIN-14'e normalize edilir. Hatalı girişte ağ isteği yapılmaz.
- Sorgu sürerken "Ürünü bul" devre dışıdır ve giriş alanı kilitlenir; çift gönderim olmaz.
- Elle giriş penceresi açıkken kamera kod okumaz.
- "Bulunamadı" ve ağ hataları pencerenin içinde gösterilir (yazım hatasını düzeltmek kolay
  olsun diye); bulunamadığında "İlaç adıyla ara" bağlantısı sunulur.

## 8. Demo Modu

- **API modu:** Gerçek kamera + gerçek arka uç. Veri tabanında olmayan GTIN için "bulunamadı"
  gösterilir; ürün asla uydurulmaz.
- **Demo modu** (Ayarlar → Veri kaynağı): Gerçek kamera okur, ancak sorgu yalnızca **kurgusal
  demo kataloğunda** yapılır ve ekranda "Demo modu · Demo kataloğunda aranır" yazar. Gerçek bir
  ürünün GTIN'i hiçbir zaman bir demo ürününe eşlenmez (bulunamadı gösterilir).
- **"Demo: kurgusal ürün kodunu okut"** düğmesi her iki modda da bulunur: kamera kullanmadan
  demo kataloğundaki kurgusal GTIN'i (`02000000000008`) sorgular ve sonuç "Barkod okundu (demo)"
  / "Demo kodu okundu (kurgusal)" olarak etiketlenir.

## 9. Gizlilik ve Tıbbi Güvenlik Kuralları

- Ham tarama içeriği **saklanmaz, loglanmaz, gönderilmez**. Ayrıştırıcıdan çıkan tek değer
  GTIN'dir; son kullanma tarihi, parti ve seri numarası hemen atılır ve uygulama durumuna,
  ekrana veya ağa ulaşmaz.
- Arka uca yalnızca normalize edilmiş GTIN gider (testlerle doğrulanır).
- Kamera görüntüsü kaydedilmez; fotoğraf çekilmez.
- Uygulama orijinallik doğrulaması yapmaz, İTS'ye bağlanmaz ve tıbbi öneri vermez.
- "Bulunamadı" durumu ürün hakkında olumsuz bir yargı içermez.

## 10. Testler

```bash
cd apps/mobile
npm run typecheck && npm run lint && npm test
```

- `src/__tests__/barcode.test.ts` — GS1/EAN ayrıştırma (geçerli EAN-13 ve GTIN-14, hatalı
  kontrol hanesi, DataMatrix, değişken uzunluklu alanlar, GS ayırıcılar, farklı AI sıraları,
  bozuk / eksik / belirsiz kodlar, desteklenmeyen içerik), durum makinesi ve sorgu servisi
  (bulundu, 404, 422, 5xx, ağ hatası, zaman aşımı, iptal, demo/API ayrımı).
- `src/__tests__/barcodeScreen.test.tsx` — ekran akışı: izin verildi / ilk istek / reddedildi /
  kalıcı reddedildi (Ayarlar), kamera kullanılamıyor + yeniden başlatma, yinelenen geri
  çağrıların tek isteğe indirgenmesi, sonuç durumları, tekrar tarama, iptal ve eski yanıtın yok
  sayılması, ekrandan çıkınca kameranın kapanması, flaş, elle giriş ve çift gönderim engeli,
  demo modu.
- Kamera `src/__tests__/expoCameraMock.tsx` ile taklit edilir. **Bu testler gerçek donanımda kod
  çözmeyi kanıtlamaz**; yalnızca uygulama mantığını doğrular.

## 11. Platform Sınırlamaları

- **GS ayırıcısının korunması platforma bağlıdır.** Ayrıştırıcı, ayırıcıların GS (U+001D) olarak
  geldiğini varsayar. Bir cihaz/işletim sistemi ayırıcıyı düşürürse, değişken alanların sınırı
  belirlenemez; GTIN başta ise yine doğru okunur, değişken bir alandan sonra geliyorsa kod
  `ambiguous` olarak **reddedilir** (tahmin edilmez).
- iOS'ta `expo-camera`, ham bayt/değer alanı sunmaz; yalnızca `data` (AVFoundation
  `stringValue`) kullanılır.
- `CameraView`'ın `active` özelliği yalnızca iOS'ta vardır; bu nedenle kamera, odak kaybında
  bileşen kaldırılarak kapatılır (her iki platformda da çalışır).
- Flaş desteği cihaza bağlıdır; web'de çoğu tarayıcıda çalışmaz.
- Web sürümü kamerayı tarayıcı API'leriyle çalıştırabilir, ancak web'deki davranış yerel
  (native) kamera işlevini kanıtlamaz.
- Gerçek bir Android/iOS cihazda kod çözme **bu kilometre taşında doğrulanmamıştır**
  (geliştirme ortamında cihaz ve Android SDK bulunmuyordu).

## 12. Fiziksel Cihaz Test Listesi

Bir geliştirme derlemesi ile (`npx expo run:android` / `eas build --profile development`):

- [ ] İlk açılışta yalnızca kamera izni istendi (mikrofon izni istenmedi).
- [ ] İzin reddedilince "Kamera izni verilmedi" ve "Kamera izni ver" göründü; elle giriş çalıştı.
- [ ] Kalıcı ret sonrası "Ayarları aç" sistem ayarlarını açtı; izin verip dönünce kamera açıldı.
- [ ] Önizleme tarama çerçevesinde göründü; açık ve koyu temada okunaklı.
- [ ] Bir ilaç kutusundaki GS1 DataMatrix (karekod) okundu; tek istek yapıldı (sunucu logunda
      yalnızca `/products/by-gtin/<GTIN>` ve seri/parti/tarih **yok**).
- [ ] Aynı kutudaki EAN-13 barkod okundu ve aynı GTIN'i verdi.
- [ ] Boş veri tabanında "Ürün veritabanımızda bulunamadı." ve üç eylem göründü.
- [ ] Sunucu kapalıyken "Ürün sorgulanamadı" + "Tekrar dene" göründü; demo verisi gösterilmedi.
- [ ] Sorgu sırasında "İptal" taramaya döndürdü.
- [ ] Flaş açıldı/kapandı; ekrandan çıkınca flaş ve kamera kapandı (kamera göstergesi söndü).
- [ ] Uygulama arka plana alınıp geri getirildiğinde kamera yeniden başladı.
- [ ] Ürün ayrıntısına geçip geri dönünce tarama yeniden başladı.
- [ ] "Bulunamadı" / "Kod yorumlanamadı" sayfasından "Barkodu elle gir" elle giriş penceresini
      açtı ve elle bulunan ürün sonuç sayfasında göründü (özellikle iOS'ta art arda modal geçişi).
- [ ] Demo modunda gerçek bir kutu "bulunamadı" verdi; demo düğmesi "Kurgulin"i açtı.
- [ ] QR kod gibi desteklenmeyen kodlar okunmadı.
- [ ] Ekran okuyucu (TalkBack/VoiceOver) düğme ve durum metinlerini okudu.
