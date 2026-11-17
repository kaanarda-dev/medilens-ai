# Mimari Notları

Bu belge, Kilometre Taşı 9 itibarıyla **mevcut** backend altyapısını açıklar. Veritabanı şeması için:
[database-schema.md](database-schema.md) · API için: [api.md](api.md).

## Genel Yaklaşım

- **Modüler monolit:** Backend tek bir FastAPI sürecidir. İş yetenekleri
  `backend/app/services/` altında ayrı paketler olarak düzenlenir (`medications`,
  `recognition`, `barcode`, `rag`). Modüller birbirleriyle doğrudan Python çağrılarıyla
  konuşur; ağ üzerinden servisler arası iletişim yoktur.
- **Monorepo:** Mobil uygulama (`apps/mobile`) ve backend (`backend/`) aynı depodadır.

## Backend Katmanları

```text
HTTP isteği
  │
  ▼
CORSMiddleware            (yalnızca CORS_ORIGINS tanımlıysa)
  │
  ▼
RequestContextMiddleware  istek kimliği, erişim logu, yakalanmamış istisna → JSON 500
  │
  ▼
BodySizeLimitMiddleware   JSON gövde sınırı (REQUEST_MAX_BODY_KB) → 413; /recognition/ hariç
  │
  ▼
Exception handlers        HTTPException / doğrulama hataları → ortak hata zarfı;
                          SQLAlchemy OperationalError → 503 database_unavailable
  │
  ▼
api/v1 routes  ──▶  services (MedicationCatalog)  ──▶  repository  ──▶  db (Session)  ──▶  PostgreSQL
```

### Uygulama Fabrikası

`app.main.create_app(settings=None)` her çağrıldığında yeni bir uygulama örneği oluşturur:

1. Ayarları yükler (`app.core.config.get_settings()` veya verilen `Settings`).
2. Loglamayı yapılandırır.
3. SQLAlchemy engine'i ve session factory'yi oluşturup `app.state` üzerinde saklar
   (engine tembeldir; ilk sorguya kadar bağlantı açmaz).
4. Hata yöneticilerini, ara katmanları ve `/api/v1` yönlendiricisini kaydeder.

Uvicorn bu fabrikayı `--factory` seçeneğiyle çağırır. Testler kendi `Settings` nesnelerini
geçirerek `.env` dosyalarından ve ortam değişkenlerinden bağımsız çalışır.

### Yapılandırma

`Settings` (Pydantic Settings) değerleri şu öncelikle okur: açık parametreler → ortam
değişkenleri → `backend/.env` → depo kökündeki `.env`. Production'a özgü doğrulamalar
`Settings` içinde yapılır (yer tutucu parola ve `*` CORS reddi, dokümantasyonun varsayılan
olarak kapatılması).

### Veritabanı

- Sürücü: `psycopg` 3 (`postgresql+psycopg`).
- `pool_pre_ping=True` ve bağlantı zaman aşımı (`DB_CONNECT_TIMEOUT`) etkindir.
- PostgreSQL oturum saat dilimi UTC'ye ayarlanır; `timestamptz` değerleri UTC olarak döner.
- `get_db` bağımlılığı istek başına bir `Session` açar, hata durumunda geri alır ve her
  durumda kapatır.
- `Base` (`app/db/base.py`), Alembic migrasyonlarında belirleyici kısıt adları için bir
  adlandırma kuralı (naming convention) içerir; çok sütunlu kısıtların adlarında tüm sütun
  adları yer alır.
- İlaç kataloğu ve resmî belge tabloları `app/models/` altında tanımlıdır. Repository
  katmanı (`app/services/medications/repository.py`) `flush` yapar ancak `commit` yapmaz;
  işlem sınırını çağıran belirler. Kurallar (ör. belge sürümleme) servis fonksiyonlarındadır.
- Migrasyon dosyaları sıralı kimlik kullanır (`0001_...`) ve oluşturulduklarında Ruff ile
  otomatik biçimlenir.
- Alembic, bağlantı URL'sini uygulama ayarlarından alır; `alembic.ini` içinde kimlik bilgisi
  bulunmaz.

### Salt Okunur İlaç API'si

- **Rotalar** (`app/api/v1/routes/medicines.py`, `products.py`, `documents.py`) yalnızca
  HTTP ile ilgilenir: parametre doğrulama, 404 kararı ve yanıt şemasına dönüştürme.
- **`MedicationCatalog`** (`app/services/medications/catalog.py`) repository sorgularını
  belge görünürlük politikasıyla (`visibility.py`) birleştirir.
- **Repository** sorguları N+1 olmadan çalışır: çoka-bir ilişkiler `joinedload`, bire-çok
  ilişkiler `selectinload` ile yüklenir; arama `EXISTS` alt sorgusu kullanır ve sayım ile
  sayfa olmak üzere iki sorgudan oluşur.
- **Oturumlar:** `get_read_only_db` bağımlılığı istek başına bir oturum açar, PostgreSQL'de
  işlemi `READ ONLY` olarak bildirir ve istek bitince (hata durumunda da) oturumu kapatır.
  Global/paylaşılan oturum yoktur; testler `app.dependency_overrides` ile oturumu değiştirebilir.
- **Yanıtlar** `app/schemas/catalog.py` içindeki açık Pydantic şemalarıyla üretilir; ORM
  nesneleri doğrudan serileştirilmez ve iç alanlar (normalize anahtarlar, checksum, iç zaman
  damgaları) dışarı verilmez.

### Belge İçe Aktarma ve Yönetim CLI'si

- `app/services/ingestion/` modül başına bir aşama içerir: `validation` → `extraction` →
  `classification` → `sections` → `matching` → `service` (köken bilgisi, tekrar kontrolü,
  gözden geçirme, doğrulama, yayın). Ayrıntılar: [document-ingestion.md](document-ingestion.md).
- Yazma işlemleri **public API'de yoktur**; yalnızca yerel yönetim CLI'si
  (`python -m app.cli`, `app/cli/main.py`, standart kütüphane `argparse`) kullanılır.
- CLI her komutu tek bir veritabanı işleminde çalıştırır (başarılıysa commit, aksi hâlde
  tam rollback). Servisler `commit` yapmaz; yayın sırasında belge ve mevcut sürüm satırları
  `SELECT … FOR UPDATE` ile kilitlenir.
- Tüm gözden geçirme ve yayın işlemleri `document_audit_events` tablosuna yazılır.

### Kaynağa Dayalı Asistan (Erişim → Kanıt → Yanıt)

- `app/services/assistant/`: `questions` → `safety` → `documents` (seçili ürünün yalnızca current
  + doğrulanmış belgeleri; `is_publicly_visible` ile çift kontrol) → `passages` (ofsetli dilimler)
  → `topics` → `retrieval` (`Retriever`; uygulanan: BM25 + Türkçe önek kökleri) → `evidence`
  (yeterlilik, çelişki) → `generation` (`AnswerGenerator`: çıkarımsal varsayılan, LLM isteğe
  bağlı) → `citations` (korpusa karşı doğrulama) → `service` (zaman bütçesi, içerik içermeyen log).
- `POST /api/v1/assistant/ask` salt okunur oturumla çalışır; `AssistantRuntime`
  (`app.state.assistant`) yapılandırmadan üreticiyi seçer (anahtar yoksa daima çıkarımsal).
  Sorular ve yanıtlar saklanmaz. Ayrıntılar: [medication-rag.md](medication-rag.md).

### Fotoğrafla Tanıma (OCR → Aday Eşleştirme)

- `app/services/recognition/`: `images` (bellekte doğrulama ve ön işleme, sıkıştırma bombası
  koruması) → `ocr` (`OcrProvider`; uygulanan: stdin/stdout ile yerel Tesseract, geçici dosya yok)
  → `text` (katalogun `normalize_name`'i, tam kelime eşleşmesi, güç sınırları) →
  `MedicationRepository.find_products_by_names` (aday getirme) → `ranking` (kanıt seviyesi,
  deterministik sıralama, sınıflandırma) → `service` (orkestrasyon).
- `POST /api/v1/recognition/image` (`app/api/v1/routes/recognition.py`) ham gövdeyi boyut
  sınırıyla okur ve işi thread havuzunda yürütür; `RecognitionRuntime` (`app.state.recognition`)
  süreç başına eşzamanlı OCR sayısını sınırlar. Salt okunur oturum kullanılır; hazırlama
  (`catalog_import_*`) verisi okunmaz. Görüntü ve OCR metni saklanmaz ve loglanmaz.
- Ayrıntılar: [photo-recognition.md](photo-recognition.md).

### Katalog Verisi Aktarımı (Hazırlama → Onay → Yayın)

- `app/services/catalog_import/`: `manifest` (köken bilgisi, yayın engelleri) → `parsing`
  (güvenli dosya okuma, katı UTF-8, CSV/JSON, satır doğrulama; mevcut `normalize_name` ve
  `normalize_gtin` kullanılır) → `matching` (muhafazakâr katalog eşleştirmesi, çatışma ve
  belirsizlik tespiti, diff) → `service` (hazırlama, kayıt reddi, onay, işlemsel yayın) →
  `report` (formül enjeksiyonuna karşı korunmuş CSV raporu). CLI komutları
  `app/cli/catalog.py` içindedir (`python -m app.cli catalog …`).
- İçe aktarılan veriler `catalog_import_batches` / `catalog_import_records` hazırlama
  tablolarında bekler; herkese açık katalog tabloları **yalnızca** onaylı bir toplu işin
  yayınında değişir. Yayın, onaylı kayıtları katalogun güncel hâliyle yeniden karşılaştırır,
  toplu iş satırını `SELECT … FOR UPDATE` ile kilitler ve tüm değişiklikleri tek bir
  savepoint içinde uygular.
- Denetim kayıtları `catalog_audit_events` tablosuna eklenir (append-only). Yayımlanan GTIN'ler
  `product_identifiers.source_record_id` / `evidence_reference` ile köken bilgisini taşır; bu
  alanlar public API şemalarında yoktur.
- Belge hattı (`ingestion`) değişmeden kullanılır; katalog aktarımı belge doğrulama ve yayın
  kurallarını atlamaz. Ayrıntılar: [medication-data-onboarding.md](medication-data-onboarding.md).

### Entegrasyon Testleri ve Pilot Hazırlığı

- `tests/integration/test_pilot_e2e.py` tüm zinciri (katalog → belge → arama/GTIN → OCR →
  asistan → kaynak doğrulama) geçici bir veritabanında, gerçek CLI ve API yollarıyla çalıştırır;
  zincir oluşturucu `tests/fixtures/pilot_e2e/pipeline.py`, cihaz testi veritabanı aracı
  `tests/tools/device_test_db.py` tarafından da kullanılır.
- Ayrıntılar ve açık engeller: [pilot-readiness.md](pilot-readiness.md).

### Sağlık Kontrolleri

| Uç nokta | Amaç | Veritabanı |
|----------|------|-----------|
| `/api/v1/health` | Canlılık (liveness): süreç çalışıyor mu? | Kullanılmaz |
| `/api/v1/ready` | Hazırlık (readiness): bağımlılıklar erişilebilir mi? | `SELECT 1`; başarısızsa `503` |

Docker Compose, API konteynerinin sağlığını `/api/v1/health` ile denetler.

### Loglama

Standart kütüphane `logging` kullanılır. `LOG_FORMAT=json` her satıra bir JSON nesnesi
yazar (`timestamp`, `level`, `logger`, `message`, `request_id` ve ek alanlar).
`LOG_FORMAT=console` geliştirme için okunabilir çıktı üretir. Her istek için tek bir erişim
logu yazılır (yöntem, yol, durum kodu, süre); başarılı `/health` istekleri, sağlık
kontrollerinin logları doldurmaması için `DEBUG` seviyesinde loglanır.

## Mobil Uygulama

- **Expo Router** dosya tabanlı yönlendirme: ekranlar `apps/mobile/src/app/` altındadır.
  Kök düzen (`_layout.tsx`) bir `Stack` navigasyonu tanımlar.
- **`src/config/api.ts`**: `EXPO_PUBLIC_API_BASE_URL` değişkeninden backend adresini ve
  `/api/v1` kök adresini üretir.
- **`src/lib/http.ts`**: `fetch` üzerine kurulu istemci; JSON işleme, zaman aşımı, iptal ve
  backend hata zarfını anlayan `ApiError` sınıfı.
- Tasarım sistemi bilinçli olarak eklenmemiştir; arayüz, Claude Design referanslarından
  sonraki bir kilometre taşında uygulanacaktır.
