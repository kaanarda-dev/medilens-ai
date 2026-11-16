# Veritabanı Şeması

Bu belge, ilaç bilgi veritabanını açıklar. Şema PostgreSQL üzerinde çalışır ve üç Alembic
migrasyonuyla oluşturulur:

| Migrasyon | Kilometre taşı | İçerik |
|-----------|----------------|--------|
| `0001_initial_medication_schema` | 1 | Yedi katalog ve belge tablosu |
| `0002_document_ingestion_audit` | 3 | Belge içe aktarma için köken/denetim alanları ve `document_audit_events` tablosu ([document-ingestion.md](document-ingestion.md)) |
| `0003_catalog_data_onboarding` | 6 | Katalog verisi aktarımı için hazırlama, köken, inceleme ve denetim tabloları; GTIN köken alanları ([medication-data-onboarding.md](medication-data-onboarding.md)) |

> Veritabanında **hasta verisi, kullanıcı ilaç geçmişi veya tıbbi görüntü yoktur.** Şema
> yalnızca ilaç ürünlerini ve resmî bilgi belgelerini modellemektedir. Şu anda içinde
> gerçek ilaç verisi bulunmamaktadır.

## Temel Kavramlar

| Kavram | Tablo | Açıklama | Örnek (kurgusal) |
|--------|-------|----------|------------------|
| **İlaç markası / ürün ailesi** | `medications` | Ticari ad ve (biliniyorsa) üretici. Tek başına doz veya form içermez. | "Kurgulin" |
| **Ürün varyantı** | `medication_products` | Bir markanın piyasadaki belirli bir hâli: **etki gücü (strength) + farmasötik form + ambalaj**. Barkod ve resmî belgeler varyanta bağlanır. | "Kurgulin 500 mg film kaplı tablet, 20 tablet" |
| **Etkin madde** | `active_ingredients` | Birden çok üründe kullanılabilen, yeniden kullanılabilir madde kaydı. | "Fiktivol" |
| **Ürün–etkin madde bağlantısı** | `product_active_ingredients` | Bir varyantın hangi etkin maddeleri hangi miktarda içerdiği. Kombinasyon ürünlerde birden fazla satır olur. | Demokombin: Demozin 200 mg + Örnekamid 50 mg |
| **Ürün tanımlayıcısı** | `product_identifiers` | Varyanta ait GS1 GTIN barkod numarası. | `02000000000008` |
| **Resmî belge sürümü** | `official_documents` | Bir varyantın KÜB veya KT belgesinin **tek bir sürümü**. Yeni sürüm yeni satır olarak eklenir; eski sürüm silinmez, `superseded` olarak işaretlenir. | Kurgulin 500 mg KÜB, sürüm 2 |
| **Belge bölümü** | `document_sections` | Bir belge sürümünün sıralı metin bölümleri. İleride RAG (bilgi erişimi) için kullanılacak. | "4.2 Pozoloji ve uygulama şekli" |

**Etki gücü (strength) neden metin?** Resmî etki gücü ifadeleri her zaman tek bir sayı ve
birimden oluşmaz (ör. `200 mg/5 ml`, `250 mg + 125 mg`, `%2`). Bu nedenle resmî ifade
`medication_products.strength` alanında **değiştirilmeden** saklanır; yapılandırılmış
miktarlar ise ayrıca `product_active_ingredients` tablosunda (`amount`, `unit`,
`concentration_basis`) tutulur ve isteğe bağlıdır.

## ER Diyagramı

```mermaid
erDiagram
    medications ||--o{ medication_products : "varyantları (RESTRICT)"
    medication_products ||--o{ product_active_ingredients : "içerir (CASCADE)"
    active_ingredients ||--o{ product_active_ingredients : "kullanılır (RESTRICT)"
    medication_products ||--o{ product_identifiers : "tanımlanır (CASCADE)"
    medication_products ||--o{ official_documents : "belge sürümleri (RESTRICT)"
    official_documents ||--o{ document_sections : "bölümler (CASCADE)"
    official_documents ||--o{ document_audit_events : "denetim kaydı (RESTRICT)"

    medications {
        uuid id PK
        varchar brand_name
        varchar normalized_brand_name "arama anahtarı"
        varchar manufacturer "nullable"
        timestamptz created_at
        timestamptz updated_at
    }
    medication_products {
        uuid id PK
        uuid medication_id FK
        varchar strength "resmî ifade, olduğu gibi"
        varchar pharmaceutical_form
        varchar package_description "nullable"
        varchar status "active | suspended | discontinued"
        timestamptz created_at
        timestamptz updated_at
    }
    active_ingredients {
        uuid id PK
        varchar name
        varchar normalized_name UK "arama anahtarı"
        timestamptz created_at
        timestamptz updated_at
    }
    product_active_ingredients {
        uuid product_id PK, FK
        uuid active_ingredient_id PK, FK
        numeric amount "nullable, > 0"
        varchar unit "nullable"
        varchar concentration_basis "nullable"
    }
    product_identifiers {
        uuid id PK
        uuid product_id FK
        varchar identifier_type "gtin"
        varchar identifier_value "GTIN-14"
        timestamptz created_at
    }
    official_documents {
        uuid id PK
        uuid product_id FK
        varchar document_type "KUB | KT"
        varchar title
        varchar source_url "http(s); public sürümlerde zorunlu"
        varchar document_version "nullable"
        date publication_date "nullable"
        timestamptz retrieved_at "nullable"
        timestamptz verified_at "nullable"
        varchar checksum "nullable, SHA-256"
        varchar status "draft | current | superseded | withdrawn"
        varchar verified_by "nullable, gözden geçiren"
        varchar import_reference UK "nullable, iç içe aktarma kimliği"
        varchar source_filename "nullable"
        int page_count "nullable"
        jsonb extraction_report "nullable"
        timestamptz created_at
        timestamptz updated_at
    }
    document_audit_events {
        bigint id PK "identity, kronolojik"
        uuid document_id FK
        varchar action "imported | ... | published | superseded"
        varchar actor
        jsonb details "belge metni içermez"
        timestamptz created_at "clock_timestamp()"
    }
    document_sections {
        uuid id PK
        uuid document_id FK
        varchar section_key
        varchar heading
        text content
        int page_number "nullable"
        int section_order
    }
```

## Tablolar

### `active_ingredients`
Etkin maddeler. `normalized_name` benzersizdir; böylece "PARASETAMOL" ve "Parasetamol"
aynı kayıt olarak kabul edilir.

### `medications`
Marka / ürün ailesi. Aynı marka adı farklı üreticilerde bulunabilir; bu nedenle benzersizlik
`(normalized_brand_name, manufacturer)` çifti üzerindedir. Üretici bilinmiyorsa (`NULL`)
de aynı marka iki kez eklenemez (`NULLS NOT DISTINCT`).

### `medication_products`
Ürün varyantları. `(medication_id, strength, pharmaceutical_form, package_description)`
benzersizdir; farklı etki gücü, form veya ambalaj ayrı varyanttır.

### `product_active_ingredients`
Varyant–etkin madde ara tablosu. Birleşik birincil anahtar `(product_id, active_ingredient_id)`
aynı maddenin bir üründe iki kez yer almasını engeller. `amount` ve `unit` ya birlikte
doludur ya da birlikte boştur.

### `product_identifiers`
Şimdilik yalnızca `gtin` türü desteklenir. GTIN-8/12/13/14 girdileri, kontrol basamağı
doğrulandıktan sonra **14 haneye** (GTIN-14) tamamlanarak saklanır; böylece EAN-13
`8699...` ile GTIN-14 `08699...` aynı değer olur. `(identifier_type, identifier_value)`
benzersizdir: bir GTIN yalnızca tek bir ürüne ait olabilir. GS1 DataMatrix içindeki seri
numarası, parti/lot numarası ve son kullanma tarihi **saklanmaz**.

Köken alanları (migrasyon `0003`): `source_record_id` (GTIN'i yayımlayan onaylı hazırlama
kaydı, `ON DELETE RESTRICT`) ve `evidence_reference` (GTIN–ürün atamasının kaynak kanıtı).
Katalog aktarımıyla gelmeyen tanımlayıcılarda ikisi de boştur; `source_record_id` doluysa
kanıt zorunludur (`ck_product_identifiers_imported_requires_evidence`). Bu alanlar public
API'de gösterilmez.

### `catalog_import_batches`
Bir kaynak dosya + manifest = bir toplu iş (migrasyon `0003`). Köken (kurum, başlık, URL,
yayın ve edinme tarihi, kaynak türü, özgün dosya adı, dosya ve manifest SHA-256), kullanım
izni durumu ve referansı, operatör, inceleme kararları (kaynak gerçekliği, kullanım yetkisi,
onay, yayın, ret — kim ve ne zaman) ve durum (`staged`, `approved`, `published`, `rejected`).
`batch_reference` benzersizdir. Kısıtlar: onay/yayın için üç kararın tamamı; gerçek veri
yalnızca `authorized` iken (kurgusal test verisi yalnızca `not_applicable` iken)
onaylanabilir/yayımlanabilir; yayın ve ret bilgileri eksiksiz olmalıdır.

### `catalog_import_records`
Hazırlanan ürün kayıtları (verildiği gibi): marka, üretici, etki gücü, form, ambalaj,
pazarlama durumu, etkin maddeler (JSONB), GTIN (GTIN-14) ve kanıtı, kaynak ürün/belge
referansları, kayıt özeti. Hesaplanan inceleme verisi: eşleşme durumu, eşleşen ilaç/ürün,
sorunlar (JSONB), diff (JSONB), kayıt kararı (`pending`, `approved`, `rejected` + gerekçe),
yayın sonucu (`created`, `updated`, `unchanged`) ve yayımlanan ürün. Bir toplu işte aynı GTIN
iki kez olamaz (kısmi benzersiz indeks); onaylı GTIN kaydı kanıt içermelidir. Satırlar
silinmez; reddedilenlerin geçmişi korunur.

### `catalog_audit_events`
Toplu iş (ve isteğe bağlı olarak kayıt) için yalnızca eklemeli denetim kaydı: `staged`,
`reimport_ignored`, `source_authenticity_confirmed`, `usage_authorization_confirmed`,
`record_approved`, `record_rejected`, `batch_approved`, `batch_rejected`, `published`.
`details` sayılar, satır numaraları, kararlar ve gerekçeler içerir; kaynak kayıtların tamamını
içermez.

### `official_documents`
KÜB (Kısa Ürün Bilgisi) ve KT (Kullanma Talimatı) belge sürümleri.

- `publication_date`: Yayımcının belge için belirttiği tarih.
- `retrieved_at`: Sistemimizin belgeyi indirdiği zaman.
- `verified_at`: Saklanan içeriğin resmî kaynakla en son karşılaştırıldığı zaman.

Bu üç tarih birbirinden bağımsızdır ve aynı olduğu varsayılmaz.

Durumlar: `draft` (doğrulanmamış), `current` (yürürlükteki doğrulanmış sürüm),
`superseded` (yerini yeni sürüme bırakmış), `withdrawn` (geçersiz).

İçe aktarma alanları (migrasyon `0002`): `verified_by` (doğrulayan kişi; doluysa
`verified_at` da dolu olmalıdır), `import_reference` (benzersiz iç kimlik — resmî sürüm
numarası değildir), `source_filename`, `page_count` (> 0) ve `extraction_report` (JSONB:
sınıflandırma kanıtı, ürün eşleştirme kontrolleri, inceleme bayrakları). `source_url`
artık boş olabilir (yerel dosyanın henüz URL'si olmayabilir), ancak `current` ve
`superseded` sürümlerde zorunludur (`ck_official_documents_public_requires_source_url`).

### `document_sections`
Belge sürümünün bölümleri. `section_order` ve `section_key` her belge içinde benzersizdir.
Bölüm içeriği boş olabilir (ör. hemen ardından alt bölümü gelen bir KÜB üst başlığı).
Embedding (vektör) sütunu **yoktur**; pgvector bu aşamada etkinleştirilmemiştir.

### `document_audit_events`
Yalnızca eklemeli denetim kaydı: `imported`, `metadata_updated`, `product_relinked`,
`sections_replaced`, `verified`, `published`, `superseded`. `id` bir identity sütunudur ve
aynı işlem içindeki olaylar için bile kesin bir sıra verir. Denetim geçmişi olan bir belge
silinemez (`ON DELETE RESTRICT`). `details` yapılandırılmış, tıbbi olmayan bilgi içerir
(değişen alanlar, sayılar, içerik özetleri).

## Belge Sürümlerinin Korunması

1. Bir belgenin yeni sürümü **her zaman yeni bir satır** olarak eklenir; mevcut satırlar
   üzerine yazılmaz.
2. Yeni sürüm `current` olarak eklenirken, aynı ürün ve belge türündeki önceki `current`
   sürüm otomatik olarak `superseded` yapılır
   (`app/services/medications/documents.py::add_document_version`).
3. Veritabanı, ürün + belge türü başına **en fazla bir** `current` sürüme izin verir
   (kısmi benzersiz indeks `uq_official_documents_one_current`).
4. Yalnızca doğrulanmış (`verified_at` dolu) bir belge `current` olabilir.
5. Aynı sürüm etiketi veya aynı dosya (SHA-256 `checksum`) aynı ürün ve belge türü için
   ikinci kez saklanamaz.
6. Belge sürümleri bulunan bir ürün silinemez; ürünleri bulunan bir ilaç markası silinemez.

## Veri Bütünlüğü Kuralları

| Kural | Uygulama |
|-------|----------|
| Marka silme | Ürünleri varsa **engellenir** (`ON DELETE RESTRICT`) |
| Ürün silme | Resmî belgesi varsa **engellenir**; belgesi yoksa etkin madde bağlantıları ve tanımlayıcıları birlikte silinir (`CASCADE`) |
| Etkin madde silme | Herhangi bir ürün kullanıyorsa **engellenir** |
| Belge silme | Yalnızca açık bir işlemle; bölümleri birlikte silinir (`CASCADE`) |
| Durum değerleri | `CHECK` kısıtlarıyla sınırlı (yerel PostgreSQL ENUM yerine `VARCHAR + CHECK`; yeni değer eklemek basit bir kısıt değişikliğidir) |
| Boş metinler | Ad, marka, etki gücü, form, başlık ve bölüm anahtarı boş olamaz |
| GTIN biçimi | Veritabanında 14 hane (`CHECK`); kontrol basamağı uygulama katmanında doğrulanır |
| URL | `source_url` yalnızca `http://` veya `https://` olabilir; herkese açık sürümlerde zorunludur |
| Denetim | Doğrulama/yayın işlemleri `document_audit_events` tablosuna yazılır; denetim geçmişi olan belge silinemez |
| Checksum | Küçük harfli 64 karakterlik SHA-256 onaltılık değer |
| Zaman damgaları | `TIMESTAMP WITH TIME ZONE`; bağlantı oturumu UTC'ye ayarlıdır |
| Kimlikler | UUID; uygulamada üretilir, düz SQL eklemeleri için `gen_random_uuid()` varsayılanı vardır |

Kısıt adları sabittir (ör. `fk_official_documents_product_id_medication_products`) ve
entegrasyon testleri ihlalleri bu adlarla doğrular.

## Uygulama Katmanları

| Katman | Dosya | Görev |
|--------|-------|-------|
| ORM modelleri | `app/models/medication.py`, `app/models/document.py` | Tablolar, ilişkiler, kısıtlar |
| Pydantic şemaları | `app/schemas/medications.py`, `app/schemas/documents.py` | Create / Update / Read modelleri; iç arama anahtarları dışarı verilmez |
| Repository | `app/services/medications/repository.py` | Veritabanı erişimi (`flush` yapar, `commit` yapmaz) |
| Kurallar | `app/services/medications/documents.py` | Belge sürümleme |
| Yardımcılar | `app/services/medications/normalization.py`, `identifiers.py` | Türkçe duyarlı ad normalizasyonu, GTIN doğrulama |

Henüz bu verileri sunan bir **API uç noktası yoktur.**

## Test Verileri

`backend/tests/fixtures/fictional_catalog.py` yalnızca testlerde kullanılan,
**açıkça kurgusal** kayıtlar içerir: birden fazla varyantı olan bir marka, birden fazla
etkin maddeli bir ürün, GTIN'li bir ürün, birden çok KÜB sürümü olan bir ürün ve belge
bölümleri. GTIN'ler GS1'in açık ticarette kullanılmayan `20` önekini, URL'ler ayrılmış
`.invalid` alan adını kullanır. Bu veriler uygulama tarafından hiçbir zaman yüklenmez ve
yalnızca geri alınan test işlemlerinde, geçici test veritabanlarında bulunur.

**Gelecekteki test senaryosu — Enfluvir:** Enfluvir, ileride doğrulanmış resmî kaynaklarla
uçtan uca bir test senaryosu olarak ele alınabilir. Doğrulanmış kaynak olmadan hiçbir tıbbi
verisi (etkin madde, doz, GTIN, belge içeriği) veritabanına veya test verilerine
**eklenmemiştir.**

## Migrasyon Komutları

`backend/` dizininde (sanal ortam etkinken):

```bash
alembic upgrade head        # Tüm migrasyonları uygula
alembic current             # Veritabanının mevcut sürümü
alembic history             # Migrasyon geçmişi
alembic check               # Modeller ile veritabanı arasında fark var mı?
alembic downgrade -1        # Son migrasyonu geri al (geliştirme veritabanında dikkatle)
alembic upgrade head --sql  # Bağlantı olmadan SQL betiği üret

# Yeni migrasyon (sıralı kimlik, Ruff ile otomatik biçimlenir):
alembic revision --autogenerate --rev-id 0002 -m "kisa aciklama"
```

Docker ile: `docker compose run --rm api alembic upgrade head`

> `alembic downgrade base` **tüm ilaç tablolarını ve verilerini siler.** Yalnızca geliştirme
> veya geçici test veritabanlarında kullanın.
