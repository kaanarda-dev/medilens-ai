# Resmî İlaç Belgelerinin Kontrollü İçe Aktarımı (KÜB / KT)

Bu belge Kilometre Taşı 3 ile eklenen, yerel olarak sağlanan KÜB ve KT PDF dosyalarını
denetlenebilir biçimde içe aktaran hattı (pipeline) ve yönetim komut satırı aracını (CLI)
açıklar.

> **Önemli:** Bir PDF'in başarıyla ayrıştırılması **ve** bir kişi tarafından gözden
> geçirilmesi, belgenin **gerçek/orijinal olduğunu tek başına kanıtlamaz.** Doğrulama
> (`verify`), gözden geçiren kişinin saklanan içeriği belirttiği resmî kaynakla
> karşılaştırdığını kayıt altına alır. Dosya adı veya PDF meta verisi "TİTCK" dese bile bu,
> belgenin resmî olduğu anlamına gelmez ve sistem tarafından dikkate alınmaz.

## 1. Veri Kaynağı Politikası

- Birincil başvuru kaynağı: <https://www.titck.gov.tr/kubkt> (resmî KÜB/KT listeleri).
- Bu aşamada yalnızca **yetkili bir kişi tarafından manuel olarak sağlanan yerel PDF
  dosyaları** içe aktarılır.
- **Yapılmayanlar:** web kazıma (scraping), toplu indirme, uzak URL'den otomatik içe aktarma,
  CAPTCHA / hız sınırı / erişim kısıtlarını aşma, resmî bir API olduğunu varsayma, belge
  üretme veya uydurma.
- `--source-url` yalnızca operatörün belgeyi aldığı resmî sayfayı **kaydetmek** içindir; sistem
  bu adrese bağlanmaz.
- **Lisans:** Üretim ölçeğinde içe aktarmadan önce belgelerin yeniden kullanım koşulları ve
  lisans izinleri hukuken gözden geçirilmelidir.
- Mimari, ileride yetkili bir kaynak bağdaştırıcısının (adapter) eklenmesine uygundur: bir
  bağdaştırıcı dosyayı yerel olarak sağlayıp aynı hattı (`DocumentIngestionService`)
  kullanabilir.

## 2. Desteklenen PDF Biçimleri

| Özellik | Kural |
|---------|-------|
| Dosya türü | `.pdf` uzantılı, `%PDF-` imzasıyla başlayan ve dosya sonu işareti (`%%EOF`) içeren normal dosya |
| Boyut | En fazla `INGESTION_MAX_FILE_SIZE_MB` (varsayılan 20 MB); okumadan önce kontrol edilir |
| Sayfa | 1 ile `INGESTION_MAX_PAGES` (varsayılan 200) arası |
| Metin | Seçilebilir metin içeren (metin tabanlı) PDF'ler. **OCR yoktur.** |
| Reddedilenler | Boş, bozuk/kesik, ayrıştırılamayan, **şifreli/parola korumalı** PDF'ler; dizinler, sembolik bağlantılar, PDF olmayan dosyalar |
| Dosya sistemi | Yalnızca yerel normal dosyalar. `INGESTION_IMPORT_ROOT` ayarlıysa dosya bu dizinin içinde olmalıdır (dizin dışına çıkma — path traversal — engellenir). Docker'da bu değer `/imports`'tur. |

Orijinal PDF dosyası veritabanında **saklanmaz**; SHA-256 özeti, dosya adı ve sayfa sayısı
saklanır. Orijinal dosyanın arşivlenmesi operatörün sorumluluğundadır.

## 3. İşleme Hattı

| Aşama | Modül | Ne yapar |
|-------|-------|----------|
| A — Doğrulama | `validation.py` | Dosya yolu, boyut, imza, yapı, şifreleme ve sayfa sınırları |
| B — Metin çıkarma | `extraction.py` | `pypdf` ile sayfa sayfa metin; kalite kontrolleri |
| C — Sınıflandırma | `classification.py` | KÜB / KT, yapısal kanıtlarla |
| D — Bölümler | `sections.py` | Başlıklar ve metin, olduğu gibi |
| E — Ürün eşleştirme | `matching.py` | Muhafazakâr, yalnızca tam eşleşme |
| F — Kayıt ve iş akışı | `service.py` | Köken bilgisi, tekrar kontrolü, gözden geçirme, doğrulama, yayın |

Tüm modüller `backend/app/services/ingestion/` altındadır.

### B — Metin Çıkarma Davranışı

Metin **değiştirilmeden** saklanır; yalnızca şu teknik temizlikler yapılır:

- Unicode NFC normalizasyonu (Türkçe harfler tek karakter olarak: ş, ğ, ı, İ…),
- satır sonundaki boşlukların ve NUL karakterlerinin silinmesi,
- art arda boş satırların tek boş satıra indirilmesi (paragraf sınırı korunur),
- bir sayfanın **ilk veya son** satırı yalnızca sayfa numarasıysa (`3`, `- 3 -`, `3/12`,
  `Sayfa 3 / 12`) bu satırın çıkarılması.

İnceleme bayrağı (review flag) üreten durumlar:

| Bayrak | Anlamı |
|--------|--------|
| `low_text_pages` | Bazı sayfalarda çok az metin var (muhtemelen taranmış görüntü) |
| `insufficient_text` | Toplam metin çok az |
| `garbled_text` | Eşlenemeyen karakterler (yazı tipi kodlaması sorunu) |
| `page_extraction_failed` / `page_text_truncated` | Sayfa okunamadı / sınır aşıldı |

### C — Sınıflandırma

Yalnızca belge metni kullanılır; **dosya adı ve PDF meta verisi dikkate alınmaz.**

- KÜB kanıtı: ilk sayfanın başında "KISA ÜRÜN BİLGİSİ" başlığı ve şablon başlıkları
  ("BEŞERİ TIBBİ ÜRÜNÜN ADI", "KALİTATİF VE KANTİTATİF BİLEŞİM", "FARMASÖTİK FORM",
  "KLİNİK ÖZELLİKLER", "FARMAKOLOJİK ÖZELLİKLER", "FARMASÖTİK ÖZELLİKLER", "RUHSAT SAHİBİ").
- KT kanıtı: "KULLANMA TALİMATI" başlığı ve beş standart numaralı başlık
  ("… nedir ve ne için kullanılır?", "… kullanmadan önce dikkat edilmesi gerekenler",
  "… nasıl kullanılır?", "Olası yan etkiler nelerdir?", "… saklanması").
- Bir tür ancak kendi başlığı **ve** en az iki şablon başlığı varsa, diğer türün başlığı yoksa
  ve diğer türden en fazla bir başlık varsa tespit edilir.
- Aksi hâlde belirsizdir: içe aktarma reddedilir ve operatörün `--document-type KUB|KT` ile
  açıkça onaylaması istenir (`classification_operator_confirmed` bayrağı eklenir).
- Yapı açıkça bir türü gösterirken operatör diğer türü verirse işlem reddedilir
  (`classification_conflict`).

### D — Bölüm Çıkarma

- Başlıklar ve metin **olduğu gibi** saklanır; özetleme, yeniden yazma, çeviri veya eksik
  bölüm üretme yapılmaz. Çıkarılan her satır tam olarak bir bölüme aittir.
- `preamble`: ilk başlıktan önceki metin (ilk satırı başlık olarak kullanılır).
- **KÜB:** Numaralı başlıklar yalnızca sırayla kabul edilir (üst düzey `N.` büyük harfle,
  alt düzey `N.M`). Her numara bir öncekinin +1'i olmalıdır; +2 (bir bölüm eksik) kabul edilir
  ancak `missing_sections` bayrağı eklenir. Sıra dışı başlık benzeri satırlar gövde metni
  olarak kalır ve `heading_sequence_uncertain` bayrağı eklenir.
- **KT:** Beş standart başlık numara **ve** şablon ifadesiyle tanınır. "Bu Kullanma
  Talimatında:" içindekiler listesi başlıkları tekrarladığı için her başlığın **son**
  geçtiği yer kullanılır; içindekiler listesi `preamble` içinde olduğu gibi kalır. Bölümler
  anlamsal karşılıklarıyla raporlanır: ne olduğu/ne için kullanıldığı, kullanmadan önce,
  nasıl kullanıldığı, olası yan etkiler, saklama.
- Hiç başlık bulunamazsa metin tek bir `body` bölümü olarak saklanır
  (`no_sections_detected`); metin yoksa bölüm oluşturulmaz (`no_text`).
- Her bölüm başlığının bulunduğu **sayfa numarası** ve **sırası** saklanır.

### E — Ürün Eşleştirme Kuralları

Kanıt yalnızca belge metninden alınır: KÜB'de bölüm 1'in ilk satırı (ürün adı), bölüm 3
(farmasötik form) ve bölüm 7 (ruhsat sahibi); KT'de başlıktan sonraki ilk satır ve
"Ruhsat sahibi:" satırı.

| Kontrol | Kural (büyük/küçük harf ve Türkçe karakter duyarsız) |
|---------|-----------------------------------------------------|
| Marka | Ürün adı satırı, markanın normalize adıyla **tam kelime olarak** başlamalıdır. Benzerlik / bulanık eşleşme **yoktur** ("KURGULINE" ≠ "Kurgulin"). |
| Etki gücü | Saklanan etki gücü, sayı/birim dizisi olarak sınırlarıyla birlikte geçmelidir: "50 mg", "250 mg" içinde eşleşmez; "500 mg", "500 mg/5 ml" ile eşleşmez; "2,5" = "2.5". |
| Farmasötik form | Etki gücünden sonra gelen metne **veya** KÜB bölüm 3'ün ilk satırına **eşit** olmalıdır ("tablet" ≠ "film kaplı tablet"). |
| Üretici | Hem ürün hem belge üretici bilgisi içeriyorsa karşılaştırılır; uyuşmazlık eşleşmeyi engeller. |

- Tam olarak **bir** ürün tüm kontrolleri geçerse belge bu ürüne otomatik bağlanır
  (`exact_unique_match`).
- Hiç ürün geçmezse veya birden fazla ürün geçerse içe aktarma reddedilir ve
  `--product-id` istenir.
- `--product-id` verildiğinde kontroller yine çalışır; başarısız bir kontrol, ancak
  `--override-product-check "gerekçe"` ile ve gerekçe kayda geçirilerek aşılabilir
  (`product_check_overridden` bayrağı).
- **Sınırlama — çok varyantlı belgeler:** Şema bir belge kaydını tek bir ürün varyantına
  bağlar. Birden çok etki gücünü kapsayan tek bir KÜB/KT, her varyant için ayrı içe aktarılır.
  Aynı dosyanın başka ürünlere de bağlı olduğu `same_file_other_products` bayrağıyla
  gösterilir.

### F — Köken Bilgisi (Provenance)

| Kaynağın verdiği (yalnızca açıkça biliniyorsa) | Yerel olarak atanan |
|-----------------------------------------------|---------------------|
| `title` (belgedeki başlık; verilmezse ürün adı satırı) | `import_reference` (iç içe aktarma kimliği — resmî sürüm numarası **değildir**) |
| `source_url` | `created_at` (içe aktarma zamanı) |
| `document_version` (resmî sürüm etiketi) | `checksum` (dosyanın SHA-256 özeti) |
| `publication_date` (yayım/onay tarihi) | `source_filename`, `page_count` |
| `retrieved_at` (dosyanın indirildiği zaman) | `extraction_report` (sınıflandırma, eşleştirme, bayraklar) |
| | `verified_at`, `verified_by` (doğrulama) |

- Tarih **uydurulmaz**: belge metninde bulunan tarihler (`date_candidates`) yalnızca
  gözden geçirene gösterilir, meta veri olarak kaydedilmez.
- Sürüm bilgisi yoksa `document_version` boş kalır; kayıt `import_reference` ile tanımlanır.
- `extraction_report` belge gövde metni içermez (yalnızca ürün adı satırı).

## 4. İçe Aktarma ve Gözden Geçirme İş Akışı

```text
import ──▶ draft (herkese açık değil)
             │  preview / export-sections
             │  update (meta veri, ürün)  ·  replace-sections (düzeltme)
             ▼
          verify  (gözden geçiren + zaman; hâlâ draft, hâlâ gizli)
             ▼
          publish --confirm  (current olur; önceki current → superseded)
```

1. **İçe aktarma** her zaman `draft` (herkese açık olmayan) bir kayıt oluşturur. Hiçbir şey
   otomatik yayınlanmaz.
2. **Önizleme:** meta veri (kaynak / yerel ayrı ayrı), bayraklar, ürün kontrolleri, bölüm
   listesi ve denetim kaydı. Bölüm metni yalnızca `--section KEY` ile açıkça istenirse
   gösterilir.
3. **Düzeltme** (yalnızca doğrulanmamış taslaklarda): `update` ile meta veri veya ürün
   bağlantısı; `export-sections` → JSON dosyasını düzenleme → `replace-sections` ile
   bölümler. Her düzeltme denetim kaydına yazılır (eski/yeni değerler, içerik özetleri).
4. **Doğrulama** (`verify`) ayrı ve açık bir işlemdir; şunları gerektirir: `draft` durumu,
   henüz doğrulanmamış olma, `source_url`, en az bir bölüm, gözden geçiren kimliği
   (`--actor`) ve tüm inceleme bayraklarının `--acknowledge-review-flags` ile onaylanması.
   `verified_at` (veritabanı saati, UTC) ve `verified_by` kaydedilir; içerik özeti
   (SHA-256) denetim kaydına yazılır. Doğrulanan içerik **kilitlenir.**
5. **Yayın** (`publish --confirm`): doğrulama ve değişmemiş içerik (doğrulamadaki özetle
   aynı) gerekir. Aynı ürün ve belge türündeki önceki `current` sürüm `superseded` yapılır
   (silinmez, üzerine yazılmaz); yeni sürüm `current` olur. Mevcut sürümden daha eski yayım
   tarihli bir belge yayınlanmaz (`older_than_current`).

**Kimlik:** Tam bir kimlik doğrulama sistemi yoktur. `--actor` serbest metindir; ayrıca
işletim sistemi kullanıcı adı denetim kaydına (`system_user`) eklenir. CLI yalnızca
veritabanına erişimi olan yöneticiler tarafından yerel olarak çalıştırılmalıdır.

**Denetim kaydı:** `document_audit_events` tablosu yalnızca eklemeli (append-only) bir
kayıttır: `imported`, `metadata_updated`, `product_relinked`, `sections_replaced`,
`verified`, `published`, `superseded`. Denetim geçmişi olan bir belge silinemez
(`ON DELETE RESTRICT`). Kayıtlar belge metni içermez.

**Public API ile ilişki:** Mevcut görünürlük politikası değişmemiştir: yalnızca doğrulanmış
`current` ve `superseded` sürümler görünür. İçe aktarılan taslaklar — doğrulanmış olsalar
bile — yayınlanana kadar API'de görünmez. Veritabanı, herkese açık her sürümün bir
`source_url` içermesini zorunlu kılar.

## 5. Sürüm Yönetimi

- Resmî bir belge sürümü **asla sessizce üzerine yazılmaz**; yeni sürüm yeni bir satırdır.
- **Tam tekrar tespiti:** aynı SHA-256 özetine sahip dosya, aynı ürün ve belge türü için
  ikinci kez içe aktarılamaz (`duplicate_document`).
- Aynı resmî sürüm etiketi ikinci kez kaydedilemez (`duplicate_version`).
- Önceki sürümler `superseded` olarak korunur ve public API'de tarihî sürüm olarak listelenir.
- Yayın yalnızca doğrulamadan sonra yapılır; işlem satır kilidiyle (`SELECT … FOR UPDATE`)
  eşzamanlı yayınlara karşı korunur.
- Yıkıcı işlem yoktur: silme komutu bulunmaz, doğrulanmış içerik değiştirilemez.

## 6. CLI Komutları

Yerel: `backend/` dizininde, sanal ortam etkinken `python -m app.cli …` (veya
`pip install -e .` sonrası `medilens-admin …`).

| Komut | Amaç |
|-------|------|
| `documents import DOSYA.pdf --actor AD [--document-type KUB\|KT] [--product-id UUID] [--override-product-check GEREKÇE] [--title …] [--source-url …] [--document-version …] [--publication-date YYYY-AA-GG] [--retrieved-at ISO8601+saat dilimi] [--json]` | Taslak olarak içe aktar |
| `documents list [--product-id UUID] [--status draft\|current\|superseded\|withdrawn] [--limit N] [--json]` | Tüm durumlardaki belgeleri listele |
| `documents preview ID [--section KEY] [--json]` | Meta veri, bayraklar, bölümler, denetim kaydı |
| `documents export-sections ID --output DOSYA.json\|- [--force]` | Bölümleri düzeltme için JSON'a aktar |
| `documents replace-sections ID --input DOSYA.json --actor AD` | Doğrulanmamış taslağın bölümlerini değiştir |
| `documents update ID --actor AD [--source-url …] [--title …] [--document-version …] [--publication-date …] [--retrieved-at …] [--product-id UUID [--override-product-check GEREKÇE]]` | Meta veri / ürün düzeltmesi |
| `documents verify ID --actor GÖZDEN_GEÇİREN [--acknowledge-review-flags] [--note NOT]` | Açık insan doğrulaması (yayınlamaz) |
| `documents publish ID --actor AD --confirm` | Doğrulanmış taslağı current olarak yayınla |

Çıkış kodları: `0` başarılı, `1` işlem reddedildi (`Error [kod]: mesaj` standart hataya
yazılır), `2` hatalı kullanım. Her komut tek bir veritabanı işlemidir; hata olursa hiçbir
değişiklik kalmaz. Loglara belge metni yazılmaz.

**Örnek (kurgusal):**

```bash
python -m app.cli documents import ./imports/kurgulin-500-kub.pdf --actor "Ayşe Kurgu"
python -m app.cli documents preview <ID>
python -m app.cli documents update <ID> --actor "Ayşe Kurgu" \
    --source-url "https://example.invalid/kurgusal/kurgulin-500-kub.pdf"
python -m app.cli documents verify <ID> --actor "Dr. Kurgu Gözden Geçiren" --note "Kaynakla karşılaştırıldı"
python -m app.cli documents publish <ID> --actor "Yayın Sorumlusu" --confirm
```

**Docker ile** (dosyalar `./imports` dizininden salt okunur bağlanır):

```bash
docker compose run --rm -v "$(pwd)/imports:/imports:ro" api \
    python -m app.cli documents import /imports/kurgulin-500-kub.pdf --actor "Ayşe Kurgu"
```

## 7. Bilinen Sınırlamalar

- OCR yoktur; taranmış PDF'ler bayraklanır ve bölümleri elle girilmeden doğrulanamaz.
- Bölüm tanıma standart KÜB/KT şablonuna dayanır; farklı düzenler, tablolar, çok sütunlu
  sayfalar veya sayfa başlık/altlıkları (sayfa numarası dışında) metne karışabilir — bu
  nedenle insan incelemesi zorunludur.
- Sayfa numarası, bölüm başlığının bulunduğu sayfadır; birden fazla sayfaya yayılan bölümler
  için tek bir sayfa saklanır.
- Bir belge kaydı tek bir ürün varyantına bağlanır (çok varyantlı belgeler her varyant için
  ayrı içe aktarılır).
- `--actor` doğrulanmış bir kimlik değildir (kimlik doğrulama sistemi yoktur); dört göz
  ilkesi (içe aktaran ≠ doğrulayan ≠ yayınlayan) zorunlu tutulmaz.
- Orijinal PDF dosyası saklanmaz; arşivleme dışarıda yapılmalıdır.
- `withdrawn` durumuna geçiren bir komut henüz yoktur.
- Belgelerin orijinalliği kriptografik olarak doğrulanmaz.

## 8. Testler

Testler, `tests/fixtures/pdf_factory.py` ile **deterministik ve sentetik** olarak üretilen
PDF'leri kullanır: yalnızca KÜB/KT şablon başlıkları ve "Sentetik test metnidir; tıbbi bilgi
içermez." gibi yer tutucu metinler içerir; ürünler kurgusaldır. Türkçe harfler gerçek glif
olarak gömülür ve metin çıkarmada korunduğu doğrulanır.

```bash
cd backend
pytest tests/test_ingestion_pipeline.py                     # Birim (veritabanı gerekmez)
TEST_DATABASE_URL=postgresql+psycopg://medilens:change_me@127.0.0.1:5432/medilens \
    pytest tests/integration/test_ingestion_service.py tests/integration/test_ingestion_cli.py
```

Kapsam: geçerli/geçersiz/şifreli/büyük/boş PDF'ler, dizin dışı yol ve sembolik bağlantı,
Türkçe karakterler, KÜB/KT/belirsiz sınıflandırma, dosya adının etkisizliği, eksik ve sıra
dışı başlıklar, bölüm sırası ve sayfa numaraları, tam tekrar tespiti, ürün eşleştirme (yanlış
etki gücü, form, marka benzerliği, üretici, birden fazla eşleşme), düzeltmeler, doğrulama
kuralları, yetkisiz/eksik yayın denemeleri, sürüm geçmişi, public API görünürlüğü, CLI hata
yönetimi ve işlem geri alma (rollback).
