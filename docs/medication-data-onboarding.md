# Doğrulanmış İlaç Verisi Aktarımı ve GTIN Eşleme (Kilometre Taşı 6)

Bu belge, gerçek ilaç ürün meta verilerinin (marka, ürün varyantı, etkin maddeler, farmasötik
form, etki gücü, ambalaj, üretici/ruhsat sahibi, GTIN) mevcut PostgreSQL kataloğuna **güvenli,
tekrarlanabilir ve denetlenebilir** biçimde aktarılması için kurulan iş akışını açıklar.

> **Durum:** İş akışı yazılım olarak tamamlanmıştır. **Veritabanına henüz gerçek ilaç verisi
> aktarılmamıştır.** Geliştirme ortamında yetkili, doğrulanabilir bir kaynak dosya bulunmadığı
> için pilot yalnızca **açıkça kurgusal** bir paketle, izole test veritabanlarında
> çalıştırılmıştır. Geliştirme/üretim kataloğu değiştirilmemiştir. İlk gerçek pilot için
> gerekenler [§12](#12-ilk-gerçek-veri-pilotu-kontrol-listesi) bölümündedir.

## İçindekiler

1. [Kaynak Uygunluk Politikası](#1-kaynak-uygunluk-politikası)
2. [Köken Bilgisi (Manifest)](#2-köken-bilgisi-manifest)
3. [Kabul Edilen Girdi Biçimleri](#3-kabul-edilen-girdi-biçimleri)
4. [İş Akışı](#4-iş-akışı)
5. [Ürün Kimliği ve Eşleştirme](#5-ürün-kimliği-ve-eşleştirme)
6. [GTIN Doğrulama Gereksinimleri](#6-gtin-doğrulama-gereksinimleri)
7. [Gözden Geçirme ve Onay](#7-gözden-geçirme-ve-onay)
8. [Güncelleme Politikası ve Telafi Süreci](#8-güncelleme-politikası-ve-telafi-süreci)
9. [Resmî Belgelerle İlişki](#9-resmî-belgelerle-ilişki)
10. [CLI Komutları](#10-cli-komutları)
11. [Veritabanı, Güvenlik ve Testler](#11-veritabanı-güvenlik-ve-testler)
12. [İlk Gerçek Veri Pilotu Kontrol Listesi](#12-ilk-gerçek-veri-pilotu-kontrol-listesi)
13. [Bilinen Sınırlamalar](#13-bilinen-sınırlamalar)

---

## 1. Kaynak Uygunluk Politikası

- Yalnızca **erişimi ve yeniden kullanımı yetkilendirilmiş** kaynak dosyaları kullanılır.
  Olası resmî başvuru kaynakları: [TİTCK](https://www.titck.gov.tr/) ve
  [KÜB/KT sayfası](https://titck.gov.tr/kubkt). Bir sayfanın herkese açık olması toplu
  kopyalama veya yeniden dağıtım izni anlamına **gelmez**.
- Web kazıma (scraping), otomatik TİTCK indirmesi, CAPTCHA aşma, özel API'lerin tersine
  mühendisliği ve İlaç Takip Sistemi'ne (İTS) yetkisiz erişim **yapılmaz**. Sistem ağ
  erişimi gerektirmez; dosyalar operatör tarafından elle sağlanır.
- Kaynakta GTIN yoksa **GTIN uydurulmaz**. Geçerli bir kontrol hanesi yalnızca söz diziminin
  doğru olduğunu gösterir; GTIN'in belirli bir ilaca **atandığını kanıtlamaz**.
- Manifestteki kurum adı verinin nereden geldiğini kaydeder; içe aktarılan veri hiçbir yerde
  TİTCK veya başka bir kurum tarafından **onaylanmış gibi gösterilmez**.
- Kurgusal veriler (`source.type = "fictional_test"`) yalnızca test ve gösterim içindir;
  `CATALOG_ALLOW_FICTIONAL_PUBLICATION=true` olmayan bir veritabanında yayımlanamaz.

## 2. Köken Bilgisi (Manifest)

Her veri dosyası, makine tarafından okunabilir bir **manifest** (UTF-8 JSON, en fazla 64 KB)
ile birlikte verilir:

```json
{
  "schema_version": 1,
  "batch_id": "PILOT-2026-001",
  "operator": "Ad Soyad",
  "source": {
    "organization": "Kaynak kurum",
    "title": "Kaynak belge / veri seti başlığı",
    "url": "https://...",
    "publication_date": "2026-01-15",
    "type": "official_registry_export",
    "acquired_on": "2026-11-16",
    "original_filename": "urunler.csv",
    "sha256": "<veri dosyasının SHA-256 özeti>"
  },
  "authorization": { "status": "authorized", "reference": "İzin yazısı / lisans no." },
  "notes": "İlgili notlar"
}
```

| Alan | Zorunluluk | Kural |
|------|-----------|-------|
| `batch_id` | Hazırlama için zorunlu | 3–64 karakter, `A-Z a-z 0-9 . _ -`; toplu iş kimliği |
| `operator` | Zorunlu | Manifesti hazırlayan kişi |
| `source.organization`, `source.title` | Zorunlu | Kaynak kurum ve belge/veri seti başlığı |
| `source.url` | İsteğe bağlı | Yalnızca `http(s)://` |
| `source.publication_date` | İsteğe bağlı | Biliniyorsa; gelecekte olamaz |
| `source.type` | Zorunlu | `official_registry_export`, `official_document`, `licensed_dataset`, `authorization_holder`, `fictional_test` |
| `source.acquired_on` | Zorunlu | Edinme tarihi; gelecekte olamaz |
| `source.original_filename` | Zorunlu | Veri dosyasının adıyla **aynı** olmalı |
| `source.sha256` | Zorunlu | Veri dosyasının SHA-256 özetiyle **aynı** olmalı |
| `authorization.status` | Zorunlu | `authorized`, `pending`, `not_authorized`; `not_applicable` yalnızca `fictional_test` için |
| `authorization.reference` | Yayın için zorunlu | Lisans, sözleşme, yazılı izin vb. |

**Hazırlama ve yayın ayrımı:** Yapısal eksikler (zorunlu alan, dosya adı veya özet uyuşmazlığı)
hazırlamayı (staging) reddeder. **Onay bilgisi** eksikse (ör. kullanım izni `pending` veya
izin referansı yok) toplu iş hazırlanabilir, ancak onay ve yayın engellenir.

Kaynak gerçekliği, kullanım yetkisi ve ürün eşleştirmesi **üç ayrı inceleme kararıdır**
(bkz. [§7](#7-gözden-geçirme-ve-onay)).

## 3. Kabul Edilen Girdi Biçimleri

Dosyalar yerel, normal dosya olmalıdır (sembolik bağlantı yok). `CATALOG_IMPORT_ROOT`
tanımlıysa veri ve manifest dosyaları bu dizinin içinde olmalıdır. Kodlama **katı UTF-8**'dir
(BOM kabul edilir; Windows-1254 gibi kodlamalar reddedilir). NUL ve diğer kontrol karakterleri
reddedilir. Varsayılan sınırlar: 5 MB, 5000 kayıt (`CATALOG_IMPORT_MAX_FILE_SIZE_MB`,
`CATALOG_IMPORT_MAX_RECORDS`).

### Alanlar

| Alan | Zorunlu | Açıklama |
|------|---------|----------|
| `brand_name` | ✔ | Marka adı (olduğu gibi saklanır) |
| `strength` | ✔ | Resmî etki gücü metni, **olduğu gibi** (ör. `250 mg + 125 mg`, `100 mg/5 ml`); ayrıştırılmaz |
| `pharmaceutical_form` | ✔ | Resmî farmasötik form metni, olduğu gibi |
| `package_description` | | Ambalaj (ör. `28 film kaplı tablet`) |
| `manufacturer` | | Üretici / ruhsat sahibi |
| `marketing_status` | | `active`, `suspended`, `discontinued`; yeni ürünlerde boşsa `active` kabul edilir ve inceleme raporunda belirtilir |
| `active_ingredients` | | Etkin maddeler (aşağıya bakın) |
| `gtin` | | GTIN-8/12/13/14; GTIN-14 olarak saklanır |
| `gtin_evidence` | GTIN varsa yayın için zorunlu | GTIN–ürün atamasını destekleyen kaynak kanıtı (ör. kaynak listedeki satır/sayfa) |
| `source_product_reference` | | Kaynağın kendi ürün kimliği |
| `source_document_reference` | | İlgili KÜB/KT belgesinin kaynak referansı |

**Etkin madde miktarları:** `amount` yalnızca düz, pozitif bir ondalık sayıdır (`500`, `2.5`).
Ondalık ayırıcı **nokta**dır; virgül, binlik ayırıcı, aralık (`5-10`) veya ifade kabul edilmez.
`amount` ve `unit` birlikte verilir. Aynı etkin madde bir kayıtta iki kez yer alamaz. Karmaşık
doz ifadeleri ayrıştırılmaz; resmî metin `strength` alanında korunur.

### CSV

Virgülle ayrılmış, başlık satırı zorunlu, yalnızca belgelenmiş sütunlar. Birden çok etkin madde
**numaralı sütunlarla** verilir: `ingredient_N_name`, `ingredient_N_amount`, `ingredient_N_unit`,
`ingredient_N_basis` (N = 1…10). Excel gibi araçlar GTIN'in baştaki sıfırını silebilir; dosyayı
metin olarak saklayın.

```csv
brand_name,strength,pharmaceutical_form,package_description,manufacturer,marketing_status,gtin,gtin_evidence,source_product_reference,source_document_reference,ingredient_1_name,ingredient_1_amount,ingredient_1_unit,ingredient_1_basis,ingredient_2_name,ingredient_2_amount,ingredient_2_unit,ingredient_2_basis
Pilotamin,10 mg,film kaplı tablet,28 film kaplı tablet,Örnek Pilot İlaç A.Ş. (kurgusal),active,2000001000014,KURGUSAL-LISTE-2026 satır 1 (test kanıtı),KRG-0001,KRG-KUB-0001,Pilotazol,10,mg,1 film kaplı tablet,,,,
Şimdikombin,250 mg + 125 mg,tablet,20 tablet,Demo Sağlık Ürünleri Ltd. (kurgusal),,,,KRG-0003,,Kurgamid,250,mg,1 tablet,Demovit,125,mg,1 tablet
```

### JSON

```json
{
  "schema_version": 1,
  "records": [
    {
      "brand_name": "Şimdikombin",
      "strength": "250 mg + 125 mg",
      "pharmaceutical_form": "tablet",
      "package_description": "20 tablet",
      "manufacturer": "Demo Sağlık Ürünleri Ltd. (kurgusal)",
      "active_ingredients": [
        { "name": "Kurgamid", "amount": "250", "unit": "mg", "concentration_basis": "1 tablet" },
        { "name": "Demovit", "amount": "125", "unit": "mg", "concentration_basis": "1 tablet" }
      ],
      "source_product_reference": "KRG-0003"
    }
  ]
}
```

GTIN JSON'da **metin** olarak verilir (baştaki sıfırlar korunsun diye). Yinelenen JSON anahtarları
reddedilir.

**Kurgusal örnek paket:** `backend/tests/fixtures/catalog_import/fictional_products.csv` ve
`fictional_products.manifest.json` (4 kurgusal ürün; biri iki etkin maddeli). Tüm adlar, üreticiler
ve GTIN'ler uydurmadır; GTIN'ler GS1'in kısıtlı dolaşım öneki `20` ile başlar ve gerçek ürünlere
atanmaz.

## 4. İş Akışı

```text
 1 dosyaları yükle ─ 2 biçim + manifest doğrula ─ 3 kayıtları ayrıştır ─ 4 arama anahtarları
 5 meta veri doğrula ─ 6 GTIN söz dizimi ─ 7 katalog eşleşmeleri ─ 8 belirsizlik/çatışma
 9 inceleme raporu ─ 10 açık operatör onayı ─ 11 işlemsel (atomik) yayın
```

```text
import ─▶ staged ─▶ [kayıt reddi] ─▶ approve ─▶ approved ─▶ publish ─▶ published
             └───────────── toplu iş reddi (rejected, terminal; geçmiş korunur) ◀──┘
```

- Hazırlanan (staged) kayıtlar **herkese açık değildir**; yalnızca `catalog_import_*`
  hazırlama tablolarında durur. Katalog tabloları yalnızca **yayın** sırasında değişir.
- Hiçbir şey ayrıştırmadan sonra otomatik yayımlanmaz.
- Normalizasyon ve GTIN doğrulaması mevcut modüllerle yapılır
  (`services/medications/normalization.py`, `identifiers.py`); ayrı bir uygulama yoktur.
- Herhangi bir kayıt geçersizse dosyanın tamamı reddedilir ve tüm satır hataları birlikte
  raporlanır (kaynak kaydın tamamı yansıtılmaz).

## 5. Ürün Kimliği ve Eşleştirme

Ürün kimliği marka adından daha özeldir: **marka + üretici + etki gücü + farmasötik form +
ambalaj**, varsa **kaynak ürün referansı** ve doğrulanmış **GTIN**.

| Durum | Anlamı | Yayın |
|-------|--------|-------|
| `new_medication` | Marka (+ üretici) katalogda yok | Onayla oluşturulur |
| `new_product` | Mevcut markanın yeni varyantı | Onayla oluşturulur |
| `identical` | Hiçbir şey değişmez | Değişiklik yok (`unchanged`) |
| `changed` | Mevcut ürün için fark var (diff) | `--accept-changes` ile |
| `conflict` | Ör. GTIN başka bir ürüne atanmış; toplu iş içi tekrar | **Engeller** — kayıt reddedilmeli |
| `ambiguous` | Güvenle eşleştirilemiyor | **Engeller** — kayıt reddedilmeli |
| `invalid` | Yayın ön koşulu eksik (ör. GTIN kanıtı) | **Engeller** — kayıt reddedilmeli |

Kurallar:

- Yalnızca normalize edilmiş marka adının eşleşmesi hiçbir şeyi **birleştirmez**.
- Marka katalogda **farklı (veya hiç) üreticiyle** varsa kayıt `ambiguous` olur
  (`manufacturer_mismatch`): üretici değişikliği de olabilir, farklı ürün de; kişi karar verir.
- Varyant metinleri birebir eşleşmelidir. Yalnızca büyük/küçük harf, boşluk veya Türkçe karakter
  farkı olan metinler `ambiguous` olur (`variant_text_differs`); yakın kopya varyant oluşturulmaz.
- Daha önce başka bir ürün için yayımlanmış bir kaynak ürün referansı `ambiguous` olur.
- Boş isteğe bağlı alanlar "**sağlanmadı**" demektir, asla "sil" değil; fark üretmez.
- Toplu iş içinde aynı varyant veya aynı kaynak referansı → `conflict`. Aynı GTIN'in bir dosyada
  iki kez geçmesi dosyayı tamamen reddeder.

## 6. GTIN Doğrulama Gereksinimleri

- GTIN-8/12/13/14 kabul edilir; kontrol hanesi doğrulanır; **14 haneli kanonik** değer saklanır
  (EAN-13 `2000001000014` → `02000001000014`). Bozuk değerler reddedilir.
- Aynı GTIN iki farklı varyanta atanamaz (veritabanı kısıtı + eşleştirme kuralı). Başka bir
  ürüne atanmış GTIN `conflict`'tir; GTIN'ler **asla otomatik taşınmaz**.
- Mevcut bir ürünün zaten farklı bir GTIN'i varsa ikinci GTIN otomatik eklenmez (`ambiguous`).
- Her GTIN–ürün ataması kaynak kanıtı (`gtin_evidence`) gerektirir. Kanıtsız, elle yazılmış bir
  GTIN doğrulanmış eşleme olarak yayımlanamaz (`invalid`; ayrıca veritabanı kısıtı).
- Yayımlanan GTIN'ler köken bilgisini saklar: `product_identifiers.source_record_id` (onaylı
  hazırlama kaydı) ve `evidence_reference`. Bu alanlar herkese açık API'de **gösterilmez**.
- Tartışmalı bir eşlemeyi yetkili bir inceleyici `catalog reject --record N` ile reddeder.
- Gerçek görünümlü GTIN üretilip gerçek bir ilaca atanmaz. Sentetik GTIN'ler yalnızca test
  fikstürlerinde, kısıtlı önek `20` ile kullanılır.

## 7. Gözden Geçirme ve Onay

1. **İnceleme raporu:** `catalog preview` (köken, engeller, kayıtlar, sorunlar, denetim kaydı);
   `--report-csv` ile elektronik tabloya aktarılabilir. `catalog diff` mevcut ürünlerdeki
   değişiklikleri gösterir.
2. **Kayıt reddi:** Engelleyici sorunu olan her kayıt gerekçeyle reddedilir
   (`catalog reject BATCH --record N --reason …`). Reddedilen kayıtların geçmişi korunur.
3. **Onay** (`catalog approve`) üç ayrı kararı kaydeder:
   - kaynağın gerçek olduğu (`--confirm-source-authenticity`),
   - yeniden kullanımın yetkili olduğu (`--confirm-usage-authorization`),
   - bekleyen kayıtların ürün eşleştirmesinin doğru olduğu (kayıt başına `record_approved`).
   Onay şu durumlarda reddedilir: manifest düzeyinde yayın engeli varsa; bekleyen bir kaydın
   engelleyici sorunu varsa; mevcut ürünleri değiştiren kayıtlar varken `--accept-changes`
   verilmemişse.
4. **Yayın** (`catalog publish --confirm`) ayrı bir işlemdir. Onaylı her kayıt katalogun
   **güncel hâliyle** yeniden karşılaştırılır; incelemeden sonra bir şey değiştiyse
   (`review_outdated`) yayın reddedilir. Tüm değişiklikler tek bir veritabanı işleminde
   uygulanır: ya hepsi ya hiçbiri.

> **Kimlik doğrulama yoktur.** `--actor` değerleri kaydedilir ancak kriptografik olarak
> doğrulanmaz. Yetki, şimdilik CLI'yi çalıştırabilen kişilerin (veritabanı erişimi) kontrolüyle
> sağlanır. Herkese açık yazma uç noktası yoktur.

## 8. Güncelleme Politikası ve Telafi Süreci

- **Idempotent yeniden içe aktarma:** Aynı `batch_id` ile aynı dosyalar tekrar içe aktarılırsa
  hiçbir veri değişmez (yalnızca `reimport_ignored` denetim kaydı yazılır). Aynı `batch_id`'nin
  farklı veriyle kullanılması reddedilir (`batch_reference_conflict`). İncelemesi süren bir
  toplu işin dosyası ikinci kez hazırlanamaz (`duplicate_source_file`).
- Aynı veri yeni bir `batch_id` ile tekrar gelirse katalogla yeniden karşılaştırılır; zaten
  yayımlanmışsa tüm kayıtlar `identical` olur ve yayın hiçbir şeyi değiştirmez.
- Değişen kayıtlar incelenebilir bir **diff** üretir; doğrulanmış değerler sessizce
  **üzerine yazılmaz** (`--accept-changes` zorunlu). Yayında değiştirilebilen alanlar: etkin
  madde listesi, pazarlama durumu ve (ürünün GTIN'i yoksa) GTIN eklenmesi. Kimlik alanları
  (marka, üretici, etki gücü, form, ambalaj) içe aktarmayla değiştirilmez.
- Çatışan GTIN atamaları yayını engeller. Reddedilen kayıt ve toplu işlerin geçmişi silinmez.
- **Önceki kaynak kanıtları erişilebilir kalır:** `catalog evidence PRODUCT_ID` bir ürüne
  dokunan tüm toplu işleri, kaynak özetlerini ve GTIN kanıtlarını listeler.
- **Yayımlanmış bir toplu işin geri alınması:** Güvenli bir otomatik geri alma
  **garanti edilemez** (sonradan başka toplu işler aynı ürünleri kullanmış olabilir; ürünler
  resmî belgelere bağlanmış olabilir). Bu nedenle telafi süreci uygulanır:
  1. `catalog preview BATCH --json` ile etkilenen kayıtlar ve `published_product_id` değerleri
     belirlenir.
  2. Düzeltilmiş kaynakla **yeni bir toplu iş** hazırlanır; değişiklikler diff olarak
     incelenir ve normal onay/yayın sürecinden geçer.
  3. Yanlışlıkla oluşturulmuş bir ürünün kaldırılması gerekiyorsa bu, belge geçmişini koruyan
     kısıtlar (RESTRICT) nedeniyle bilinçli, elle ve gözden geçirilmiş bir veritabanı işlemidir;
     yapılan işlem denetim notu olarak kaydedilmelidir. CLI bunu otomatik yapmaz.

## 9. Resmî Belgelerle İlişki

- Belge içe aktarma hattı (Kilometre Taşı 3) **değişmeden** kullanılır: önce ürün yayımlanır,
  sonra KÜB/KT `documents import FILE.pdf --product-id <ürün kimliği>` ile taslak olarak içe
  aktarılır, doğrulanır ve yayımlanır. Doğrulama ve yayın kuralları atlanmaz.
- `source_document_reference` yalnızca köken bilgisi olarak saklanır ve inceleme raporunda
  gösterilir; belge içeriği kopyalanmaz, eksik tıbbi bölüm üretilmez, yapay zekâ özeti yoktur.
- Katalog yayını belge görünürlüğünü değiştirmez (yalnızca doğrulanmış `current`/`superseded`
  sürümler herkese açıktır; uçtan uca testle doğrulanır).
- **Sınırlama:** Mevcut şemada bir belge kaydı tek bir ürün varyantına bağlıdır. Birden fazla
  varyantı kapsayan bir KÜB/KT, şimdilik her varyant için ayrı belge kaydı olarak içe
  aktarılmalıdır (bkz. [document-ingestion.md](document-ingestion.md)).

## 10. CLI Komutları

`backend/` dizininde, sanal ortam etkinken (`BATCH` = manifestteki `batch_id` veya toplu iş UUID'si):

```bash
python -m app.cli catalog validate DATA.csv --manifest DATA.manifest.json   # yazma yok
python -m app.cli catalog import   DATA.csv --manifest DATA.manifest.json --actor "Ad Soyad"
python -m app.cli catalog list-batches [--status staged|approved|published|rejected] [--json]
python -m app.cli catalog preview  BATCH [--json] [--report-csv rapor.csv [--force]]
python -m app.cli catalog diff     BATCH [--json]
python -m app.cli catalog reject   BATCH --actor "Ad Soyad" --reason "Gerekçe" --record 3 [--record 5]
python -m app.cli catalog reject   BATCH --actor "Ad Soyad" --reason "Gerekçe"      # tüm toplu iş
python -m app.cli catalog approve  BATCH --actor "Ad Soyad" \
    --confirm-source-authenticity --confirm-usage-authorization [--accept-changes] [--note "…"]
python -m app.cli catalog publish  BATCH --actor "Ad Soyad" --confirm
python -m app.cli catalog evidence PRODUCT_ID [--json]
```

Çıkış kodları: `0` başarılı, `1` işlem reddedildi (kararlı hata kodu yazdırılır, ör.
`[unresolved_records]`), `2` geçersiz komut satırı. Her komut tek bir veritabanı işleminde çalışır.

**Kurgusal paketle deneme (yalnızca izole bir test veritabanında):**

```bash
CATALOG_ALLOW_FICTIONAL_PUBLICATION=true python -m app.cli catalog import \
  tests/fixtures/catalog_import/fictional_products.csv \
  --manifest tests/fixtures/catalog_import/fictional_products.manifest.json --actor "Deneme"
```

Geliştirme veritabanınızda bu ayarı **açmayın**; kurgusal kayıtlar gerçek ilaç gibi görünebilir.

## 11. Veritabanı, Güvenlik ve Testler

**Migrasyon `0003`** (0001 ve 0002 değiştirilmedi):

- `catalog_import_batches`: köken, yetki durumu, dosya/manifest SHA-256, inceleme kararları,
  durum. Kısıtlar: onay için üç kararın tamamı; yayın/ret bilgilerinin eksiksizliği; gerçek veri
  yalnızca `authorized` iken onaylanabilir/yayımlanabilir.
- `catalog_import_records`: hazırlanan kayıtlar, eşleşme durumu, sorunlar, diff, kayıt kararı.
  Kısıtlar: toplu iş içinde GTIN tekil (kısmi benzersiz indeks); onaylı GTIN kaydı kanıt içerir;
  yayın sonucu yalnızca onaylı kayıtta.
- `catalog_audit_events`: yalnızca eklenen (append-only) denetim kaydı.
- `product_identifiers.source_record_id`, `evidence_reference`: GTIN köken bilgisi.
- Köken ve geçmiş satırlarına giden tüm yabancı anahtarlar `RESTRICT`'tir. **Downgrade**, toplu
  iş varken veri silmek yerine reddeder.

**Güvenlik önlemleri:** CSV formül enjeksiyonuna karşı rapor hücreleri etkisizleştirilir
(`=`, `+`, `-`, `@`, sekme, satır sonu ve tam genişlik karşılıkları `'` ile başlatılır); bozuk
CSV/JSON, boyut ve kayıt sınırları, katı UTF-8, güvensiz dosya yolları (sembolik bağlantı, içe
aktarma kökü dışı), yinelenen kimlikler, onaysız yayın, kısmi yazma (savepoint + tek işlem),
SQL enjeksiyonu (yalnızca parametreli ORM sorguları) ve loglarda hassas veri (yalnızca toplu iş
kimliği ve sayılar loglanır) ele alınır.

**Testler** (`backend/` içinde):

```bash
pytest tests/test_catalog_parsing.py                     # birim testleri (veritabanı gerekmez)
TEST_DATABASE_URL=postgresql+psycopg://medilens:change_me@127.0.0.1:5432/medilens \
  pytest tests/integration/test_catalog_import.py tests/integration/test_catalog_cli.py \
         tests/integration/test_catalog_api_e2e.py tests/integration/test_migrations.py
```

Kapsam: CSV/JSON, kodlama ve Türkçe karakterler, bozuk girdi, geçersiz/yinelenen/çatışan GTIN,
belirsiz eşleştirme, çok etkin maddeli kayıtlar, eksik köken/yetki, onay gereksinimleri, onaysız
yayın denemesi, idempotent yeniden içe aktarma, denetim geçmişi, diff, işlem geri alma (yayın
ortasında hata), mevcut katalog API'si ve belge görünürlüğü (ayrı, izole bir veritabanında uçtan
uca), CLI davranışı, migrasyon ve downgrade koruması. Tüm veriler kurgusaldır.

## 12. İlk Gerçek Veri Pilotu Kontrol Listesi

İlk gerçek pilot (yaklaşık 3–5 ürün) için bir operatörün temin etmesi gerekenler:

- [ ] **Kaynak dosya:** Yetkili bir kaynaktan, yerel olarak sağlanmış ürün listesi (CSV/JSON'a
      dönüştürülmüş). Dönüştürme elle yapılıyorsa orijinal dosya da arşivlenmeli.
- [ ] **Yeniden kullanım izni:** Yazılı izin, lisans veya kullanım koşullarının açıkça izin
      verdiğini gösteren belge; referansı `authorization.reference` alanına yazılır.
- [ ] **Kaynak gerçekliği:** Dosyanın resmî kaynaktan alındığını gösteren kayıt (ör. edinme
      tarihi, URL, yazışma) ve SHA-256 özeti.
- [ ] **GTIN kanıtı:** Her GTIN için kaynağın kendisinde (ör. ruhsat/fiyat listesi satırı veya
      ruhsat sahibinin yazılı beyanı) GTIN–ürün eşleşmesini gösteren referans. Kutu üzerindeki
      barkodun fotoğrafı tek başına kaynak kanıtı **değildir**; varsa ek not olarak saklanır.
- [ ] **Ürün kimliği:** Resmî metinlerle etki gücü, farmasötik form, ambalaj ve ruhsat sahibi.
- [ ] **İnceleyici:** Kaynak gerçekliği, kullanım yetkisi ve eşleştirmeleri onaylayacak kişi
      (tercihen içe aktarmayı yapan kişiden farklı).
- [ ] Önce `catalog validate`, sonra `import` → `preview --report-csv` → engelleyici kayıtların
      reddi → `approve` → `publish --confirm`. Ardından `GET /api/v1/products/by-gtin/{gtin}`
      ile kontrol ve uygulamada barkod taraması.
- [ ] KÜB/KT belgeleri: ürün yayımlandıktan sonra `documents import … --product-id` ile.

Yukarıdakiler sağlanmadan gerçek ilaç verisi yayımlanmamalıdır. Doğrulama kuralları gerçek veri
yokluğunda gevşetilmez.

## 13. Bilinen Sınırlamalar

- Gerçek ilaç verisi henüz aktarılmamıştır (yetkili kaynak dosyası yok).
- `--actor` değerleri doğrulanmış kimlik değildir; dört göz (farklı inceleyici) ilkesi
  teknik olarak zorlanmaz.
- Üretici değişikliği ve yazım farkı içeren varyantlar otomatik çözümlenmez; kayıt reddedilip
  kaynak/katalog elle düzeltilmelidir (ayrı bir "çözümleme" komutu yoktur).
- Bir ürüne ikinci GTIN eklenmesi, kimlik alanlarının değiştirilmesi ve ürün silme içe aktarma
  ile yapılmaz.
- Yayımlanmış toplu işler otomatik geri alınamaz; telafi süreci uygulanır ([§8](#8-güncelleme-politikası-ve-telafi-süreci)).
- Yalnızca UTF-8 ve virgülle ayrılmış CSV desteklenir; parantezli GS1 insan-okunur biçimi ve
  Excel (.xlsx) desteklenmez.
- Bir resmî belge tek bir ürün varyantına bağlanır ([§9](#9-resmî-belgelerle-ilişki)).
