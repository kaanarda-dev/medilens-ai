# Fotoğrafla İlaç Tanıma Temeli (Kilometre Taşı 7)

Bu belge; ambalaj fotoğrafından **gerçek OCR** ile metin okumayı, okunan metni mevcut ilaç
kataloğuyla **muhafazakâr** biçimde eşleştirmeyi ve sonucun mobil uygulamada kullanıcı
onayına sunulmasını açıklar.

> **Önemli:** Tanıma sonucu **tıbbi doğrulama değildir**. Uygulama bir ürünü kendi başına
> seçmez; tek bir güçlü aday olsa bile kullanıcı onayı gerekir. Görsel-dil modeli, bulut
> görüntü API'si, LLM veya RAG kullanılmaz. Geliştirme veritabanında gerçek ilaç verisi
> olmadığı için API modunda geçerli bir fotoğraf bugün **"tanınamadı"** sonucunu verir; bu
> beklenen durumdur ve yerine kurgusal sonuç konmaz.

## İçindekiler

1. [Mimari](#1-mimari)
2. [OCR Sağlayıcısının Seçimi](#2-ocr-sağlayıcısının-seçimi)
3. [Görüntü Edinme (Mobil)](#3-görüntü-edinme-mobil)
4. [Görüntü Doğrulama](#4-görüntü-doğrulama)
5. [OCR Çıktısı](#5-ocr-çıktısı)
6. [Metin Normalizasyonu](#6-metin-normalizasyonu)
7. [Aday Eşleştirme ve Sıralama](#7-aday-eşleştirme-ve-sıralama)
8. [Sonuç Durumları ve Kullanıcı Onayı](#8-sonuç-durumları-ve-kullanıcı-onayı)
9. [API](#9-api)
10. [Demo ve API Modları](#10-demo-ve-api-modları)
11. [Gizlilik ve Veri Akışı](#11-gizlilik-ve-veri-akışı)
12. [Hata Durumları](#12-hata-durumları)
13. [Değerlendirme Yöntemi ve Sonuçlar](#13-değerlendirme-yöntemi-ve-sonuçlar)
14. [Testler](#14-testler)
15. [Fiziksel Cihaz Test Listesi](#15-fiziksel-cihaz-test-listesi)
16. [Bilinen Sınırlamalar](#16-bilinen-sınırlamalar)

---

## 1. Mimari

```text
Mobil: Kamera / Galeri → Önizleme (yeniden çek / onayla) → Yükleme (ham gövde, iptal edilebilir)
                                                              │
Backend  POST /api/v1/recognition/image                       ▼
  images.py   görüntü doğrulama + ön işleme (bellekte)
  ocr.py      OCR metin gözlemleri (OcrProvider → Tesseract)
  text.py     normalizasyon (katalogun normalize_name'i) + kanıt ilkelleri
  repository  MedicationRepository.find_products_by_names → aday getirme (yalnızca yayımlanmış katalog)
  ranking.py  kanıt seviyesi, deterministik sıralama, sınıflandırma
  service.py  orkestrasyon, eşzamanlılık sınırı, içerik içermeyen log
                                                              │
Mobil: Sonuç ekranı → kullanıcı onayı → mevcut ürün ayrıntısı ◀┘
```

Her aşama ayrı modül ve ayrı testlerle doğrulanır. `OcrProvider` arayüzü genişleme noktasıdır:
ileride cihaz üzerinde OCR veya bir görsel model aynı arayüzle eklenebilir.

## 2. OCR Sağlayıcısının Seçimi

| Seçenek | Türkçe | Gizlilik | Bakım / derleme | Bu ortamda test edilebilir mi? |
|---------|--------|----------|-----------------|--------------------------------|
| Cihaz üzerinde (ör. ML Kit metin tanıma, üçüncü taraf RN modülü) | Latin alfabesi, iyi | En iyi (görüntü cihazdan çıkmaz) | Expo SDK 58'de birinci taraf modül yok; üçüncü taraf native modül + **geliştirme derlemesi** gerekir | Hayır (Android SDK / cihaz yok; yalnızca mock) |
| Bulut OCR (ücretli API'ler) | İyi | Üçüncü tarafa görüntü gider | Kimlik bilgisi, ücret | Kapsam dışı (yetkisiz) |
| **Backend'de Tesseract 5 (`tur+eng`)** | İyi (resmî `tur` dil verisi) | Görüntü yalnızca kendi sunucunuza gider, saklanmaz | apt paketi; Docker imajı ve CI'da kurulu | **Evet** (Docker ve CI'da gerçek çalıştırma) |

**Seçim: backend'de açık kaynak Tesseract.** Gerçekten çalıştırılıp test edilebilen en basit
seçenektir: Expo Go dahil mevcut uygulamayla çalışır (yeni native modül gerekmez), ücretsiz
ve çevrimdışıdır; üçüncü tarafa görüntü gönderilmez. Bedeli: görüntü kendi backend'inize
gider (HTTPS zorunluluğu, bkz. §11). Cihaz üzerinde OCR, ileride `OcrProvider` ile eklenebilir.

Kurulum: `backend/Dockerfile` `tesseract-ocr` ve `tesseract-ocr-tur` paketlerini kurar
(Debian, Tesseract 5.5.0). Docker dışında çalıştırırken Tesseract ve Türkçe dil verisi ayrıca
kurulmalıdır (`TESSERACT_CMD` ile yol verilebilir). Kurulu değilse uç nokta `503 ocr_unavailable`
döndürür.

## 3. Görüntü Edinme (Mobil)

- **Kamera** (`app/(tabs)/scan.tsx`): `expo-camera` `CameraView` tasarımdaki çerçevenin içinde;
  deklanşör `takePictureAsync({ quality: 0.8, exif: false })`. Kamera yalnızca ekran odaktayken
  ve uygulama ön plandayken bağlanır; flaş yalnızca kamera hazırken açılır.
- **İzinler:** yalnızca kamera izni (M5'te yapılandırıldı; mikrofon engelli). İlk açılışta bir kez
  sorulur; reddedilirse "Kamera izni ver", kalıcı ret durumunda "Ayarları aç". Galeri her durumda
  kullanılabilir.
- **Galeri:** `expo-image-picker` sistem seçicisi (medya kitaplığı izni istemez). Yalnızca
  JPEG/PNG kabul edilir; diğer biçimlerde açık bir mesaj gösterilir.
- **Önizleme** (`app/scan/preview.tsx`): fotoğraf, "Bu fotoğrafı kullan" ve "Yeniden çek";
  gizlilik notu.
- **Tanıma** (`app/scan/analyzing.tsx`): API modunda fotoğraf yüklenir; "İptal" isteği keser.
- **Yükleme:** `expo-file-system` yerel yükleme görevi, `UploadType.BINARY_CONTENT` — dosya
  JavaScript belleğine okunmadan ham gövde olarak gönderilir; 60 sn zaman aşımı; iptal edilebilir.
- Oturum (`features/recognition/session.ts`) yalnızca bellektedir; rota parametresinde opak bir
  kimlik taşınır.

## 4. Görüntü Doğrulama

Backend (`services/recognition/images.py`), hepsi bellekte:

1. Bildirilen `Content-Type` `image/jpeg` veya `image/png` olmalı **ve** dosya imzası uymalı
   (aksi hâlde `415`).
2. Boyut: boş değil, en fazla `RECOGNITION_MAX_UPLOAD_MB` (varsayılan 8 MB). `Content-Length`
   önceden, gövde okunurken akış içinde de kontrol edilir (`413`).
3. Yalnızca başlık okunarak: biçim, boyutlar, piksel bütçesi `RECOGNITION_MAX_PIXELS`
   (varsayılan 40 MP) — **sıkıştırma bombası koruması**, piksel verisi çözülmeden önce;
   en kısa kenar en az `RECOGNITION_MIN_SIDE` (64 px). Pillow'un bomba uyarısı da hata sayılır.
4. Tam çözme korumalı blokta: bozuk / kesik dosyalar `422`.

Ön işleme: EXIF yönü uygulanır, 8 bit gri tonlamaya çevrilir, en uzun kenar
`RECOGNITION_MAX_SIDE` (2400 px) üzerindeyse küçültülür, 1200 px altındaysa en çok 2× büyütülür
(küçük ambalaj yazısı için) ve kayıpsız PNG olarak OCR'a verilir. Tek renkli (boş) görüntülerde
OCR atlanır (`reason: blank_image`). Her görüntünün ilaç içerdiği varsayılmaz.

## 5. OCR Çıktısı

- Tesseract `--oem 1 --psm 11` (LSTM, dağınık metin), `-l tur+eng`, görüntü **stdin** üzerinden;
  **geçici dosya yoktur**. Her çağrının zaman aşımı istek başına toplam OCR bütçesinden
  (`RECOGNITION_OCR_TIMEOUT_SECONDS`, 20 sn) türetilir; aşılırsa `504`.
- Dik geçiş neredeyse hiç kullanılabilir metin vermezse 90°/270°/180° döndürmeler bütçe içinde
  denenir ve **motorun kendi güven değerleriyle ağırlıklandırılmış** en çok metni veren döndürme
  seçilir (ilk eşiği geçen döndürmede durmak, güvenli görünen anlamsız metni kabul ederdi —
  gerçek OCR testinde görüldü ve düzeltildi).
- Yapılandırılmış gözlemler: satırlar → kelimeler; her kelime için metin, sınırlayıcı kutu ve
  **Tesseract'ın kendi kelime güveni (0–100)**. Güven uydurulmaz; motor vermezse `null`.
  Bu değer olasılık değildir.
- Eşleştirmede yalnızca güveni ≥ 45 olan kelimeler kanıt olarak kullanılır (`used_as_evidence`);
  diğerleri şeffaflık için döndürülür. Tek başına duran `+`, `/`, `%` bileşik güçler için korunur.
- Türkçe karakterler (İ, ı, Ş, Ğ, Ü, Ö, Ç) gerçek OCR testinde doğru okundu.
- Eşzamanlı OCR işlemi `RECOGNITION_MAX_CONCURRENCY` (2) ile sınırlıdır; fazlası anında
  `503 recognition_busy` alır.

## 6. Metin Normalizasyonu

- Katalogun kendi `normalize_name` fonksiyonu kullanılır (büyük/küçük harf, Türkçe harfler,
  aksanlar, boşluklar) — ayrı bir normalizasyon yoktur.
- **Bulanık eşleştirme yoktur:** adlar satır içinde **tam kelime** olarak aranır. "Kurgulin" ile
  "Kurgulim" karıştırılmaz; OCR hatası yanlış eşleşme değil, eşleşmemek demektir.
- 4 karakterden kısa katalog adları kanıt sayılmaz.
- Güç anahtarı: boşluklar kaldırılır, ondalık virgül noktaya çevrilir (`"2,5 mg"` = `"2.5 mg"`).
  Rakam sınırları zorunludur (`"50 mg"` `"250 mg"` içinde, `"500 mg"` `"1500 mg"` içinde eşleşmez)
  ve bileşik bir gücün parçası eşleşmez (`"500 mg"` `"500 mg/5 ml"` içinde, `"125 mg"`
  `"250 mg + 125 mg"` içinde eşleşmez).
- Tek tolerans: bileşik bir gücün **tüm bileşenleri aynı satırda doğru sırayla** okunmuşsa,
  aralarındaki `+` işaretinin `*` olarak okunmuş ya da düşmüş olması kabul edilir (gerçek
  Tesseract çıktısında `+` → `*` karışıklığı görüldü). Tek bileşenli bir ürün bundan kanıt almaz.

## 7. Aday Eşleştirme ve Sıralama

**Aday getirme:** Kullanılabilir OCR satırlarından 1–4 kelimelik n-gram'lar üretilir; katalogda
normalize marka adı veya etkin madde adı bunlardan biriyle **birebir** eşleşen ürünler getirilir
(en çok 50, parametreli sorgu). Yalnızca yayımlanmış katalog tabloları okunur; `catalog_import_*`
hazırlama verisi ve içe aktarma köken bilgisi asla kullanılmaz ya da döndürülmez.

**Kanıt** (her aday ürün için, yalnızca metinde **görülen**):

| Kanıt | Anlamı |
|-------|--------|
| `brand` | Marka adı tam kelime olarak okundu |
| `strength` | Bu ürünün güç metni okundu (§6 kuralları) |
| `pharmaceutical_form` | Bu ürünün farmasötik formu okundu |
| `active_ingredients` | Okunan etkin madde adları |
| `manufacturer` | Üretici adının tamamı okundu (yalnızca bilgi / eşitlik bozma) |

**Kanıt seviyesi** — sayısal puan **yoktur**:

| Seviye | Koşul |
|--------|-------|
| `exact` | marka + güç + form |
| `partial` | marka + (güç veya form); ya da tüm etkin maddeler + güç + form (marka yok) |
| `weak` | yalnızca marka; ya da yalnızca etkin madde(ler) (± güç) |

**Sıralama:** sözlük sırası (seviye, marka, güç, form, eşleşen etkin madde sayısı, üretici), sonra
marka / form / güç / ambalaj / kimlik — deterministik. En çok 10 aday döndürülür (`candidates_truncated`).

**Sınıflandırma:**

- `matched` — **tam olarak bir** `exact` aday (uygulama yine de onay ister);
- `needs_confirmation` — diğer tüm boş olmayan durumlar: birden çok `exact` (ör. çelişen güçler),
  yalnızca `partial`/`weak` kanıt (güç görünmüyorsa varyantların hepsi listelenir; **güç asla
  çıkarsanmaz**), iki farklı marka;
- `not_recognized` — aday yok (`reason`: `blank_image`, `no_text`, `no_catalog_match`).

Kalibrasyon durumu: seviyeler istatistiksel olarak kalibre edilmiş olasılıklar **değildir** ve
yüzde olarak gösterilmez.

## 8. Sonuç Durumları ve Kullanıcı Onayı

Claude Design ekranları (05a/05b/05c) yeniden kullanılır (`app/scan/result.tsx`):

- **Olası eşleşme (05a):** marka, güç, form, etken madde; "Ad, güç ve form okundu" ve kanıt
  çipleri ("Marka: okundu" …). "Evet, bu benim ilacım" → onay iletişim kutusu → mevcut ürün
  ayrıntısı (`source=api`). "Hayır, farklı bir ilaç" → aday listesi veya "tanınamadı".
  Metin: "Bu bir tıbbi doğrulama değildir; kutunuzla karşılaştırıp onaylayın."
- **Onay gerekli (05b):** adaylar güç ve form çipleriyle; hiçbiri önceden seçili değildir; seçim
  yapılmadan "Seçimi onayla" devre dışıdır; "Hiçbiri değil".
- **Tanınamadı (05c):** "**İlaç güvenilir şekilde tanınamadı.**", nedene göre olası nedenler,
  "Tekrar Tara", "Barkod Tara", "Adıyla Ara".
- **Okunan metin:** açılır bölümde OCR satırları (yalnızca cihazda gösterilir).
- Hiçbir ekranda yüzde, "AI doğruladı" veya kesinlik ifadesi yoktur.

## 9. API

`POST /api/v1/recognition/image` — gövde: ham JPEG/PNG baytları, `Content-Type: image/jpeg|image/png`.
Yanıt `Cache-Control: no-store` içerir. Ayrıntılı alanlar OpenAPI'de (`/docs`).

```json
{
  "status": "matched",
  "reason": null,
  "candidates": [{
    "product_id": "…", "medication_id": "…", "brand_name": "Kurgulin", "manufacturer": "…",
    "strength": "500 mg", "pharmaceutical_form": "film kaplı tablet", "package_description": "…",
    "status": "active", "active_ingredients": ["Fiktivol"], "match_level": "exact",
    "evidence": {"brand": true, "strength": true, "pharmaceutical_form": true,
                 "active_ingredients": [], "all_active_ingredients": false, "manufacturer": false}
  }],
  "candidates_truncated": false,
  "observed": {"strengths": ["500 mg"]},
  "ocr": {"provider": "tesseract", "provider_version": "5.5.0", "languages": "tur+eng",
          "status": "text_found", "skipped_reason": null, "rotation_degrees": 0, "duration_ms": 180,
          "lines": [{"text": "KURGULİN", "bbox": {"x": 160, "y": 180, "width": 610, "height": 88},
                     "words": [{"text": "KURGULİN", "confidence": 91.4, "bbox": {…}, "used_as_evidence": true}]}]},
  "image": {"source_format": "PNG", "original_width": 1200, "original_height": 800, "width": 1800, "height": 1200},
  "processing_ms": 210,
  "disclaimer": "Bu sonuç … tıbbi doğrulama değildir. …"
}
```

(Örnek değerler kurgusaldır.) OCR gözlemleri, eşleştirme kanıtı, aday kayıtları ve durum ayrı
nesnelerdir. Adaylar yalnızca herkese açık katalog alanlarını içerir.

## 10. Demo ve API Modları

- **API modu:** gerçek kamera/galeri, gerçek OCR, gerçek katalog. Boş veritabanında sonuç
  `not_recognized` (`no_catalog_match` veya `no_text`) olur; kurgusal eşleşme **konmaz**.
- **Demo modu:** fotoğraf çekilebilir ama **hiçbir yere gönderilmez**; analiz ekranı açıkça
  etiketli senaryo seçicisini (Eşleşme / Onay gerekli / Tanınamadı) gösterir ve sonuçlar kurgusal
  demo kataloğunu kullanır. Senaryo seçilince geçici fotoğraf silinir. Demo mantığı
  (`features/recognition/demoRecognition.ts`) gerçek tanıma servisinden ayrıdır.

## 11. Gizlilik ve Veri Akışı

```text
Kamera/galeri → uygulama önbelleğinde geçici dosya → (onay) → yerel ikili yükleme → MediLens API
   API: bellekte doğrulama → bellekte gri PNG → Tesseract stdin/stdout → eşleştirme → yanıt → bellekten atılır
   Cihaz: yanıt bellekte → sonuç ekranından çıkınca silinir; geçici fotoğraf dosyası işlemden sonra silinir
```

- Görüntü varsayılan olarak **saklanmaz**: ne backend'de (disk yok, geçici dosya yok, ham gövde
  bellekte okunur), ne cihazda (önbellekteki geçici kopya; başarıdan sonra, yeniden çekmede,
  iptalde ve akıştan çıkıldığında silinir). Galeri asıl dosyalarına dokunulmaz; fotoğraf
  kullanıcı istemeden galeriye kaydedilmez.
- Üçüncü tarafa görüntü gönderilmez; bulut OCR yoktur.
- Ham görüntü ve OCR metni **loglanmaz**; log yalnızca durum, neden, aday sayısı ve süreleri içerir
  (testle doğrulanır). OCR metni sunucuda tutulmaz; yalnızca isteği yapan istemciye döner.
- Tanıma için hasta adı veya reçete bilgisi toplanmaz; ambalajda görünüyorsa bile saklanmaz.
- Desteklenmeyen girdiler güvenle reddedilir (§4).
- **HTTPS:** Fotoğraf hassas bilgi içerebilir. Yerel geliştirme dışındaki her dağıtımda API
  yalnızca HTTPS (TLS sonlandıran ters vekil sunucu) üzerinden sunulmalıdır; Android/iOS üretim
  derlemeleri düz HTTP'yi zaten kısıtlar. Ters vekil sunucuda istek gövdesi sınırı
  (≥ `RECOGNITION_MAX_UPLOAD_MB`) ve istek loglarında gövde kaydı kapalı olmalıdır.

## 12. Hata Durumları

| Durum | HTTP / kod | Uygulama |
|-------|-----------|----------|
| Desteklenmeyen biçim | 415 `unsupported_image` | "Desteklenmeyen görüntü biçimi" (yeni fotoğraf) |
| Çok büyük | 413 `image_too_large` | "Fotoğraf çok büyük" |
| Boş / bozuk / çok küçük / çok fazla piksel | 422 `empty_image`, `invalid_image`, `image_too_small`, `image_dimensions_too_large` | "Fotoğraf okunamadı" |
| OCR kurulu değil | 503 `ocr_unavailable` | "Metin okuma şu anda kullanılamıyor" + tekrar dene |
| Meşgul | 503 `recognition_busy` | "Servis şu anda meşgul" + tekrar dene |
| OCR zaman aşımı | 504 `ocr_timeout` | "Okuma zaman aşımına uğradı" + tekrar dene |
| Ağ hatası / istemci zaman aşımı | — | "Sunucuya ulaşılamadı" + tekrar dene |
| Okunabilir metin yok / eşleşme yok | 200 `not_recognized` | 05c ekranı |

Hiçbir hata durumunda kurgusal sonuca geri dönülmez.

## 13. Değerlendirme Yöntemi ve Sonuçlar

Araç: `backend/tests/tools/recognition_eval.py` (tek kullanımlık veritabanı oluşturur, kurgusal
tanıma kataloğunu ekler, gerçek Tesseract + eşleştirme çalıştırır, veritabanını siler):

```bash
cd backend
TEST_DATABASE_URL=postgresql+psycopg://medilens:change_me@127.0.0.1:5432/medilens \
  python -m tests.tools.recognition_eval --report rapor.json
# Tesseract kurulu değilse Docker imajında:
docker compose run --rm --no-deps --user root -v "$(pwd)/backend:/src:ro" -w /src \
  -e TEST_DATABASE_URL=postgresql+psycopg://medilens:change_me@db:5432/medilens \
  --entrypoint "" api python -m tests.tools.recognition_eval
```

**Veri seti** (`backend/tests/fixtures/recognition/`, `generate.py` ile üretildi, `labels.json`
etiketleri): 18 **kurgusal** sentetik görüntü — düz zemin üzerine yazı; gerçek bir ambalajı veya
resmî belgeyi taklit etmez. Kapsam: net metin (PNG/JPEG), Türkçe karakterler, 90° döndürme, düşük
kontrast, çok bölge, güç eksik, çelişen güçler, aynı marka farklı form, şurup, katalogdaki benzer
ad, katalogda olmayan benzer ad, yalnızca etkin madde, kombinasyon ürünü, bilinmeyen ilaç, boş
görüntü, ilgisiz şekiller, rastgele gürültü.

**Ölçülen sonuçlar** (Docker, Tesseract 5.5.0, bu makinede, 2026-11-16):

| Metrik | Değer |
|--------|-------|
| OCR kelime geri çağırma | 1.00 |
| Aday getirme geri çağırma | 1.00 |
| Top-1 doğruluk | 1.00 (11 beklenen ürünlü örnek) |
| Top-3 doğruluk | 1.00 |
| Durum doğruluğu | 1.00 (18/18) |
| Belirsiz örneklerin onaya düşmesi | 1.00 (3/3) |
| Yanlış pozitif | 0 |
| Negatif örneklerde beklenmeyen aday | 0 |
| Gecikme (OCR + eşleştirme) | ort. 314 ms, en çok 1998 ms (gürültü görüntüsü, dört döndürme) |

> Bu sayılar yalnızca **temiz, sentetik, kurgusal** bu fikstür seti içindir. Gerçek ambalaj
> fotoğraflarında (parlama, eğim, kavis, küçük yazı, bulanıklık, karmaşık arka plan) doğruluk
> **ölçülmemiştir** ve çok daha düşük olması beklenir. Gerçek dünya doğruluğu iddiası yoktur.
> Değerlendirme yalnızca başarılı örnekler için değil, yanlış pozitifleri yakalamak için
> tasarlanmıştır; yanlış pozitif ciddi hata sayılır ve araç bu durumda 1 ile çıkar.

## 14. Testler

- `backend/tests/test_recognition_unit.py` — doğrulama (biçim, imza, boş, büyük, bozuk, küçük,
  sıkıştırma bombası, EXIF, boyutlandırma, boş görüntü), TSV ayrıştırma, normalizasyon, güç
  sınırları, kanıt ve sınıflandırma (veritabanı / OCR gerekmez).
- `backend/tests/integration/test_recognition_matching.py` — PostgreSQL kataloğuyla eşleştirme:
  tam eşleşme, çoklu güç, aynı marka farklı form, benzer adlar, etkin madde, çelişen gözlemler,
  güç eksik, çoklu aday, bilinmeyen ilaç, **boş katalog**.
- `backend/tests/integration/test_recognition_api.py` — senaryolu OCR sağlayıcısıyla HTTP
  sözleşmesi, hata zarfı, 413/415/422/503/504, eşzamanlılık sınırı, `no-store`, OCR metninin
  loglanmadığı.
- `backend/tests/integration/test_recognition_ocr_real.py` — **gerçek Tesseract** ile veri seti
  değerlendirmesi ve API; Tesseract + `tur` yoksa atlanır (CI ve Docker imajında çalışır).
- `apps/mobile/src/__tests__/recognitionScreen.test.tsx` — kamera çekimi, galeri (JPEG/PNG,
  desteklenmeyen biçim), izin reddi / ayarlar, önizleme, yeniden çekme, ilerleme, iptal, aday
  onayı, tanınamadı, hata + tekrar dene, gezinme temizliği (kamera serbest bırakılır, geçici
  dosyalar silinir), demo/API ayrımı, flaş, yükleme istemcisi zaman aşımı/iptal.
  Kamera, galeri ve yerel yükleme **mock**'tur; gerçek donanım doğrulaması değildir.

## 15. Fiziksel Cihaz Test Listesi

Geliştirme derlemesi veya Expo Go ile (yeni native modül eklenmedi), API `EXPO_PUBLIC_API_BASE_URL`
ile erişilebilir olmalı ve backend'de Tesseract kurulu olmalı:

- [ ] Kamera izni ilk açılışta soruldu; reddedince "Kamera izni ver" ve galeri çalıştı.
- [ ] Kalıcı ret sonrası "Ayarları aç" çalıştı; dönünce kamera açıldı.
- [ ] Önizleme çerçevede göründü; flaş açılıp kapandı; başka sekmeye geçince kamera kapandı.
- [ ] Fotoğraf çekildi, önizlemede net göründü; "Yeniden çek" kameraya döndü.
- [ ] Galeriden JPEG ve PNG seçildi; HEIC gibi biçimlerde anlaşılır mesaj göründü.
- [ ] Yükleme sırasında "İptal" taramaya döndü; sunucu loglarında görüntü/metin yoktu.
- [ ] Boş veritabanında gerçek bir kutu "İlaç güvenilir şekilde tanınamadı." verdi.
- [ ] (İzole test veritabanında kurgusal ürünlerle) basılı kurgusal etiket tanındı ve onay istendi.
- [ ] Uçak modunda "Sunucuya ulaşılamadı" + "Tekrar dene" göründü.
- [ ] İşlemden sonra uygulama önbelleğinde fotoğraf kalmadı.
- [ ] Demo modunda ağ isteği yapılmadı; ekranlar "Demo" etiketliydi.
- [ ] Ekran okuyucu düğmeleri, durumları ve aday listesini okudu.

## 16. Bilinen Sınırlamalar

- **Gerçek cihazda ve gerçek ambalajlarda doğrulanmadı.** Gerçek OCR yalnızca sentetik
  görüntülerde (Docker'da) çalıştırıldı; Windows geliştirme makinesinde Tesseract kurulu olmadığı
  için gerçek OCR testleri orada atlanır.
- Veritabanında gerçek ilaç verisi yoktur; API modunda tanıma bugün eşleşme üretmez.
- Tesseract, parlama, kavisli yüzey, eğik çekim, çok küçük veya süslü yazılarda zayıftır;
  görüntü ön işleme bilinçli olarak sade tutuldu (gri ton, ölçekleme, döndürme).
- Bulanık eşleştirme olmadığı için tek harflik OCR hatası eşleşmeyi engeller (yanlış pozitif yerine
  yanlış negatif tercih edildi).
- Marka adı tek kelime/kısa ise (4 karakter altı) kanıt sayılmaz.
- Görüntü kendi backend'inize gönderilir (cihaz üzerinde OCR yok); HTTPS ve ters vekil
  yapılandırması dağıtım sorumluluğundadır.
- Kimlik doğrulama ve hız sınırlama yoktur; yalnızca süreç başına eşzamanlılık sınırı vardır.
- Sonuç ekranında kullanıcının fotoğrafı gösterilmez (geçici dosya işlemden sonra silinir).
