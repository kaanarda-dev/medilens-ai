# MediLens AI

MediLens AI, Türkiye'deki kullanıcıların ilaçları tanımlamasına ve resmî ilaç bilgilerini
anlamasına yardımcı olmayı hedefleyen, Türkçe, yapay zekâ destekli bir mobil uygulamadır.

> **Önemli:** MediLens AI bir **ilaç bilgilendirme** uygulamasıdır. Tanı koymaz, tedavi
> önermez ve hekim ya da eczacı görüşünün yerine geçmez.

> **Proje durumu:** Kilometre Taşı 0–9 tamamlandı: altyapı, ilaç veritabanı, salt okunur API,
> yerel KÜB/KT PDF içe aktarma + insan doğrulaması, Claude Design tasarımlarından uygulanan
> mobil arayüz, **gerçek kamera ile GS1 DataMatrix / EAN-13 barkod okuma**, **doğrulanmış
> ilaç verisi aktarımı için hazırlama → inceleme → onay → yayın iş akışı** ve **ambalaj
> fotoğrafından OCR (Tesseract) + muhafazakâr katalog eşleştirmesi** ve **resmî belgelere dayalı
> asistan (çıkarımsal RAG)**. Mobil uygulamada arama, ilaç/ürün ayrıntısı, resmi belge
> görüntüleme, barkod/GTIN sorgusu, fotoğrafla tanıma ve asistan gerçek API ile çalışır; demo
> modu açıkça etiketlidir. **Veritabanında henüz gerçek ilaç verisi yoktur**; bu yüzden API
> modunda tanıma, barkod ve asistan bugün eşleşme veya yanıt üretmez. Barkod ve fotoğraf sonuçları ürünün orijinal olduğunu doğrulamaz, tıbbi
> doğrulama değildir ve İTS'ye bağlanmaz.
>
> **Hazırlık (KT 9):** Dahili teste hazır; gerçek verili kontrollü pilota **hazır değil**;
> herkese açık dağıtım **engelli** (TLS, hız sınırlama, erişim denetimi yok). Fiziksel cihaz
> doğrulaması yapılmadı. Ayrıntılar: [docs/pilot-readiness.md](docs/pilot-readiness.md).

---

## İçindekiler

- [MVP Özellikleri (Planlanan)](#mvp-özellikleri-planlanan)
- [Teknoloji Yığını](#teknoloji-yığını)
- [Mimari](#mimari)
- [Kurulum Gereksinimleri](#kurulum-gereksinimleri)
- [Yerel Geliştirme Ortamı Kurulumu](#yerel-geliştirme-ortamı-kurulumu)
- [Veritabanı](#veritabanı)
- [Resmî Belge İçe Aktarma (KÜB/KT)](#resmî-belge-içe-aktarma-kübkt)
- [Doğrulanmış İlaç Verisi Aktarımı](#doğrulanmış-ilaç-verisi-aktarımı)
- [Fotoğrafla İlaç Tanıma](#fotoğrafla-ilaç-tanıma)
- [Kaynağa Dayalı İlaç Asistanı](#kaynağa-dayalı-ilaç-asistanı)
- [Pilot Hazırlığı](#pilot-hazırlığı)
- [Docker Talimatları](#docker-talimatları)
- [Backend'i Başlatma (Docker Olmadan)](#backendi-başlatma-docker-olmadan)
- [Expo Uygulamasını Başlatma](#expo-uygulamasını-başlatma)
- [Ortam Değişkenleri](#ortam-değişkenleri)
- [API Uç Noktaları](#api-uç-noktaları)
- [Test ve Kalite Komutları](#test-ve-kalite-komutları)
- [Sürekli Entegrasyon (CI)](#sürekli-entegrasyon-ci)
- [GitHub ve Dal Stratejisi](#github-ve-dal-stratejisi)
- [Proje Yapısı](#proje-yapısı)
- [Güvenlik İlkeleri](#güvenlik-ilkeleri)
- [Mevcut Sınırlamalar](#mevcut-sınırlamalar)
- [Planlanan Kilometre Taşları](#planlanan-kilometre-taşları)

---

## MVP Özellikleri (Planlanan)

| # | Özellik | Açıklama | Durum |
|---|---------|----------|-------|
| 1 | Fotoğrafla ilaç tanıma | İlaç ambalajının fotoğrafından ilacı tanımlama | Temel uygulandı (KT 7: OCR + katalog eşleştirme, kullanıcı onayı) |
| 2 | Barkodla tanıma | GS1 DataMatrix ve EAN barkodlarını okuyup doğrulanmış kayıtlarla eşleştirme | Uygulandı (KT 5) — veri tabanı henüz boş |
| 3 | Resmî ilaç bilgileri | Resmî KÜB/KT belgelerine dayanan, anlaşılır ilaç bilgisi sunma | Planlandı |
| 4 | Yapay zekâ ilaç asistanı | Kaynak gösteren, RAG (retrieval-augmented generation) tabanlı soru-cevap | Temel uygulandı (KT 8: çıkarımsal mod; LLM isteğe bağlı) |

## Teknoloji Yığını

Aşağıdaki sürümler bu altyapı kurulurken yüklenip doğrulanan sürümlerdir.

**Backend**

| Bileşen | Sürüm |
|---------|-------|
| Python | 3.12 |
| FastAPI | 0.163 |
| Uvicorn | 0.54 |
| Pydantic / Pydantic Settings | 2.14 / 2.16 |
| SQLAlchemy | 2.0.57 |
| Alembic | 1.20 |
| psycopg (PostgreSQL sürücüsü) | 3.3 |
| PostgreSQL | 18 (Docker imajı `postgres:18-alpine`) |
| Pytest / httpx2 (test istemcisi) | 9.2 / 2.16 |
| Ruff (lint + format) | 0.17.5 |

**Mobil**

| Bileşen | Sürüm |
|---------|-------|
| Expo SDK | 58 |
| React Native | 0.88 |
| React | 19.3 |
| Expo Router | 58 |
| TypeScript | 6.0 |
| Inter yazı tipi / Lucide simgeleri | `@expo-google-fonts/inter` / `lucide-react-native` + `react-native-svg` |
| Kalıcı ayarlar | `@react-native-async-storage/async-storage` |
| Test / Lint | Jest (`jest-expo`) + Testing Library / ESLint (`eslint-config-expo`) |

**Altyapı:** Docker, Docker Compose v2, Git, GitHub Actions.

## Mimari

Proje, **modüler monolit** olarak tasarlanmış bir monorepodur. Mikroservis kullanılmaz.

```text
┌──────────────────────┐        HTTP/JSON         ┌───────────────────────────────┐
│  Mobil uygulama      │  ─────────────────────▶  │  FastAPI backend (tek süreç)  │
│  Expo + Expo Router  │     /api/v1/...          │  api → services → db          │
└──────────────────────┘                          └───────────────┬───────────────┘
                                                                  │ SQLAlchemy (psycopg)
                                                          ┌───────▼───────┐
                                                          │  PostgreSQL   │
                                                          └───────────────┘
```

- **`backend/app/api/v1`** — HTTP katmanı. Tüm uç noktalar `/api/v1` önekiyle sunulur.
- **`backend/app/core`** — Yapılandırma (ortam değişkenleri), yapılandırılmış loglama,
  istek kimliği (request ID) ara katmanı ve merkezî hata yönetimi.
- **`backend/app/db`** — SQLAlchemy engine, oturum (session) yönetimi ve ortak `Base` sınıfı.
- **`backend/app/models`** — İlaç kataloğu ve resmî belge ORM modelleri (SQLAlchemy 2.x).
- **`backend/app/schemas`** — Pydantic v2 şemaları (Create / Update / Read).
- **`backend/app/services/*`** — İş yeteneklerine göre ayrılmış modüller. `medications`
  modülü repository katmanını, belge sürümleme kuralını, ad normalizasyonunu ve GTIN
  doğrulamasını içerir. `recognition`, `barcode` ve `rag` henüz boş yer tutuculardır.
- **`apps/mobile`** — Expo uygulaması. Docker dışında çalıştırılır.

Ayrıntılar için: [docs/architecture.md](docs/architecture.md).

## Kurulum Gereksinimleri

| Araç | Sürüm | Not |
|------|-------|-----|
| Git | güncel | |
| Docker Desktop / Docker Engine | Compose v2 dahil | PostgreSQL ve backend konteynerleri için |
| Python | 3.12 | Backend'i Docker dışında çalıştırmak ve testler için |
| Node.js | 22.13+ veya 24.3+ | Expo SDK 58 gereksinimi |
| npm | Node.js ile gelen | |
| Expo Go (isteğe bağlı) | SDK 58 uyumlu | Fiziksel cihazda test için |

## Yerel Geliştirme Ortamı Kurulumu

```bash
git clone https://github.com/kaanarda-dev/medilens-ai.git   # özel depo: erişim yetkisi gerekir
cd medilens-ai

# Ortam değişkenleri dosyasını oluşturun ve gerekirse düzenleyin
cp .env.example .env
```

`.env` dosyası Git tarafından yok sayılır. `.env.example` içindeki `POSTGRES_PASSWORD=change_me`
değeri yalnızca yerel geliştirme içindir; `APP_ENV=production` iken uygulama bu değerle
**başlamayı reddeder**.

## Veritabanı

Türkiye ilaç pazarı için normalize edilmiş, genişletilebilir bir ilaç bilgi şeması
PostgreSQL üzerinde kuruludur. Ayrıntılı açıklama ve Mermaid ER diyagramı:
**[docs/database-schema.md](docs/database-schema.md)**.

> Şemada hasta verisi veya kullanıcı ilaç geçmişi yoktur. Veritabanı şu anda **boştur**;
> gerçek ilaç verisi içe aktarma sonraki aşamalara bırakılmıştır.

### Kavramlar

- **İlaç markası** (`medications`): Ticari ad ve üretici — ör. "Kurgulin" (kurgusal).
- **Ürün varyantı** (`medication_products`): Markanın belirli etki gücü + farmasötik form +
  ambalaj kombinasyonu — ör. "Kurgulin 500 mg film kaplı tablet". Barkodlar ve resmî
  belgeler varyanta bağlıdır.
- **Etkin madde** (`active_ingredients`): Birçok üründe kullanılabilen madde kaydı.
- **Resmî belge sürümü** (`official_documents`): Bir varyantın KÜB veya KT belgesinin tek
  bir sürümü. Yeni sürümler yeni satır olarak eklenir; eski sürümler silinmez.

### Varlık İlişkileri

```text
medications 1──* medication_products 1──* product_active_ingredients *──1 active_ingredients
                         │
                         ├──* product_identifiers   (GTIN)
                         └──* official_documents 1──* document_sections
                                       │
                                       └──* document_audit_events   (denetim kaydı)
```

### Tablolar

| Tablo | İçerik |
|-------|--------|
| `active_ingredients` | Etkin maddeler; normalize edilmiş ad benzersizdir |
| `medications` | Marka / ürün ailesi ve üretici |
| `medication_products` | Ürün varyantı: resmî etki gücü metni (olduğu gibi), farmasötik form, ambalaj, durum |
| `product_active_ingredients` | Varyant–etkin madde bağlantısı; isteğe bağlı miktar, birim ve miktarın dayanağı (ör. "5 ml") |
| `product_identifiers` | GTIN (14 haneye normalize edilmiş, global olarak benzersiz) |
| `official_documents` | KÜB/KT belge sürümleri: kaynak URL, sürüm, yayım tarihi, indirme ve doğrulama zamanı, doğrulayan kişi, SHA-256, durum; içe aktarma kimliği, dosya adı, sayfa sayısı, çıkarma raporu |
| `document_sections` | Belge sürümlerinin sıralı bölümleri (ileride RAG için) |
| `document_audit_events` | İçe aktarma, düzeltme, doğrulama ve yayın işlemlerinin yalnızca eklemeli denetim kaydı |

### Veri Bütünlüğü Kuralları

- Ürünleri olan bir marka, resmî belgesi olan bir ürün ve bir ürünün kullandığı etkin madde
  **silinemez** (`ON DELETE RESTRICT`). Böylece belge geçmişi hiçbir silme işleminin yan
  etkisi olarak kaybolamaz.
- Bir ürün silindiğinde yalnızca ona ait etkin madde bağlantıları ve tanımlayıcılar silinir;
  bir belge silindiğinde yalnızca bölümleri silinir.
- Aynı GTIN iki kez eklenemez; GTIN kontrol basamağı doğrulanır.
- Ürün + belge türü başına en fazla bir `current` belge olabilir ve yalnızca doğrulanmış
  (`verified_at` dolu) belgeler `current` olabilir.
- Aynı belge sürüm etiketi veya aynı dosya (checksum) aynı ürün için ikinci kez saklanamaz.
- Durum ve belge türü değerleri `CHECK` kısıtlarıyla sınırlıdır; zaman damgaları UTC ve
  saat dilimi bilgilidir.

### Migrasyon Komutları

`backend/` dizininde (sanal ortam etkinken):

```bash
alembic upgrade head        # Migrasyonları uygula (0001 şema, 0002 belge denetimi, 0003 katalog aktarımı)
alembic current             # Mevcut sürüm
alembic check               # Modeller ve veritabanı uyumlu mu?
alembic downgrade -1        # Son migrasyonu geri al (TÜM ilaç tablolarını siler)
alembic revision --autogenerate --rev-id 0002 -m "kisa aciklama"   # Yeni migrasyon
```

Docker ile: `docker compose run --rm api alembic upgrade head`

## Resmî Belge İçe Aktarma (KÜB/KT)

Yetkili bir kişinin **yerel olarak sağladığı** KÜB ve KT PDF dosyaları, yönetim CLI'si ile
denetlenebilir biçimde içe aktarılır. Ayrıntılar: **[docs/document-ingestion.md](docs/document-ingestion.md)**.

- **Kaynak politikası:** Web kazıma, toplu indirme veya uzak URL'den otomatik içe aktarma
  yoktur. Üretim ölçeğinde kullanımdan önce belgelerin lisans/yeniden kullanım koşulları
  gözden geçirilmelidir.
- **Hat:** dosya doğrulama (imza, yapı, şifreleme, boyut, sayfa sınırı, güvenli dosya yolu) →
  metin çıkarma (`pypdf`, OCR yok) → yapısal KÜB/KT sınıflandırma (dosya adı kullanılmaz) →
  bölümler (başlık ve metin olduğu gibi, sayfa numaralarıyla) → muhafazakâr ürün eşleştirme
  (yalnızca tam marka + etki gücü + form [+ üretici] eşleşmesi veya açık `--product-id`).
- **İş akışı:** `import` her zaman herkese açık olmayan bir **taslak** oluşturur →
  `preview` / düzeltme → `verify` (gözden geçiren kimliği ve zamanı; hâlâ gizli) →
  `publish --confirm` (önceki sürüm `superseded` olur). Her adım denetim kaydına yazılır;
  tam tekrar dosyalar (SHA-256) reddedilir; doğrulanan içerik kilitlenir.
- **Uyarı:** Ayrıştırma ve insan incelemesi, bir belgenin **orijinal olduğunu tek başına
  kanıtlamaz.**

```bash
cd backend
python -m app.cli documents import ./imports/belge.pdf --actor "Ad Soyad"
python -m app.cli documents preview <ID>
python -m app.cli documents update <ID> --actor "Ad Soyad" --source-url "https://…"
python -m app.cli documents verify <ID> --actor "Gözden Geçiren"
python -m app.cli documents publish <ID> --actor "Yayın Sorumlusu" --confirm
```

## Doğrulanmış İlaç Verisi Aktarımı

Gerçek ilaç ürün meta verileri (marka, varyant, etkin maddeler, form, etki gücü, ambalaj,
üretici/ruhsat sahibi, GTIN) **yerel olarak sağlanan CSV/JSON dosyaları** ve makine tarafından
okunabilir bir **manifest** (kaynak, SHA-256, kullanım izni, operatör) ile aktarılır.
Ayrıntılar: **[docs/medication-data-onboarding.md](docs/medication-data-onboarding.md)**.

- **Kaynak politikası:** Yalnızca yeniden kullanımı yetkilendirilmiş kaynaklar; kazıma, otomatik
  TİTCK indirmesi veya İTS erişimi yoktur. Kaynakta olmayan GTIN uydurulmaz; geçerli kontrol
  hanesi GTIN'in o ilaca atandığını kanıtlamaz.
- **Hazırlama:** İçe aktarılan veriler önce `catalog_import_*` tablolarında bekler, **herkese
  açık değildir**. Muhafazakâr eşleştirme marka adına göre birleştirme yapmaz; başka ürüne atanmış
  GTIN, üretici farkı ve yazım farklı varyantlar yayını engeller. GTIN'ler asla otomatik taşınmaz.
- **İnceleme:** Kaynak gerçekliği, kullanım yetkisi ve ürün eşleştirmesi ayrı kararlardır.
  Onay ve yayın ayrı komutlardır; yayın katalogu yeniden kontrol eder ve tek bir işlemde
  uygulanır. Her adım denetim kaydına yazılır; aynı toplu işin yeniden içe aktarılması
  hiçbir şeyi değiştirmez.

```bash
cd backend
python -m app.cli catalog validate ./imports/urunler.csv --manifest ./imports/urunler.manifest.json
python -m app.cli catalog import   ./imports/urunler.csv --manifest ./imports/urunler.manifest.json --actor "Ad Soyad"
python -m app.cli catalog preview  PILOT-2026-001 --report-csv rapor.csv
python -m app.cli catalog approve  PILOT-2026-001 --actor "İnceleyici" \
    --confirm-source-authenticity --confirm-usage-authorization
python -m app.cli catalog publish  PILOT-2026-001 --actor "Yayın Sorumlusu" --confirm
```

## Fotoğrafla İlaç Tanıma

Ambalaj fotoğrafı (kamera veya galeri) önizlemeden sonra kendi backend'inize gönderilir; açık
kaynak **Tesseract** (`tur+eng`) metni okur ve okunan ad, güç, form ve etken madde katalogla
**birebir** (bulanık olmayan) eşleştirilir. Ayrıntılar: **[docs/photo-recognition.md](docs/photo-recognition.md)**.

- `POST /api/v1/recognition/image` — ham JPEG/PNG gövde; boyut, biçim, piksel (sıkıştırma
  bombası) ve süre sınırları; görüntü diske yazılmaz, saklanmaz, loglanmaz.
- Sonuç durumları: `matched` (tek tam aday — yine de **kullanıcı onayı** gerekir),
  `needs_confirmation` (birden çok aday / eksik bilgi; otomatik seçim yok), `not_recognized`
  ("İlaç güvenilir şekilde tanınamadı."). Sayısal puan veya yüzde gösterilmez.
- Tesseract Docker imajına ve CI'a kuruludur; Docker dışında ayrıca kurulmalıdır, aksi hâlde uç
  nokta `503 ocr_unavailable` döndürür. Değerlendirme aracı:
  `python -m tests.tools.recognition_eval` (yalnızca kurgusal sentetik veri seti).
- Bulut OCR, görsel-dil modeli, LLM veya RAG yoktur. Gerçek ambalajlarda ve cihazda doğruluk
  ölçülmemiştir.

## Kaynağa Dayalı İlaç Asistanı

Seçili ürün hakkındaki sorular **yalnızca o ürünün current ve doğrulanmış resmî KÜB/KT
belgelerinden** yanıtlanır. Ayrıntılar: **[docs/medication-rag.md](docs/medication-rag.md)**.

- `POST /api/v1/assistant/ask` — `{product_id, question}`; yanıt durumu, kanıt durumu, mod,
  alıntılar ve yapılandırılmış kaynaklar (belge, sürüm, bölüm, sayfa) döner.
- **Çıkarımsal mod (varsayılan):** resmî pasajlar **aynen** alıntılanır; yapay zekâ metin
  üretmez, harici servis veya API anahtarı gerekmez. PostgreSQL'den uygunluk filtreli yükleme +
  Türkçe önek kökleriyle BM25 erişimi; yetersiz kanıtta `insufficient_evidence`.
- **LLM modu (isteğe bağlı, varsayılan kapalı):** yalnızca `ASSISTANT_GENERATION_MODE=llm`,
  `ASSISTANT_LLM_PROVIDER=anthropic` ve açık `ASSISTANT_LLM_API_KEY` ile; çıktı kaynak ve sayı
  denetiminden geçmezse çıkarımsal yanıt gösterilir. Canlı API ile denenmedi.
- Kişisel doz, başlama/bırakma, teşhis ve ilaç değişikliği soruları reddedilir; acil durumda
  112 / UZEM 114 yönlendirmesi yapılır. Sorular saklanmaz ve loglanmaz.

## Pilot Hazırlığı

Kilometre Taşı 9 bir sağlamlaştırma aşamasıdır (yeni özellik yok). Ayrıntılar:
**[docs/pilot-readiness.md](docs/pilot-readiness.md)** ·
cihaz prosedürü: **[docs/android-device-testing.md](docs/android-device-testing.md)**.

- **Uçtan uca zincir testi** (`tests/integration/test_pilot_e2e.py`, geçici veritabanı):
  kurgusal katalog → onay → yayın, sentetik KÜB/KT → doğrulama → yayın, arama, GTIN, gerçek
  Tesseract ile OCR → adaylar → seçim, asistan → kaynakların yayımlanmış bölüm metniyle
  karşılaştırılması; taslak/geri çekilmiş/eski sürüm belgelerin hiç kullanılmadığı.
- **Sağlamlaştırma:** veritabanı kesintisinde `503 database_unavailable`; JSON istek gövdesi
  sınırı (`413 request_too_large`); production'da kurgusal yayın ve `DATABASE_URL`'deki yer
  tutucu parola reddi; kamera izni metninin fotoğraf yüklemesini doğru açıklaması.
- **Mobil:** Expo SDK 58 yama güncellemeleri (`expo-doctor` 20/20); ilk ekran testlerindeki
  zaman aşımlarının kök nedeni (soğuk Babel önbelleğinde rota ağacının ilk testte yüklenmesi)
  zaman aşımı artırılmadan giderildi.
- **Cihaz testi verisi:** `python -m tests.tools.device_test_db --database-url …/medilens_device_test`
  kurgusal pilot verisini **ayrı** bir veritabanına yükler (adı `_device_test` ile bitmeyen
  veya dolu bir veritabanını reddeder).

## Docker Talimatları

Docker Compose; **PostgreSQL** (`db`) ve **FastAPI backend** (`api`) servislerini çalıştırır.
Expo uygulaması Docker dışında kalır.

```bash
# Derle ve arka planda başlat (api, db sağlıklı olana kadar bekler)
docker compose up -d --build

# Durum ve sağlık kontrolleri
docker compose ps

# Loglar
docker compose logs -f api

# Veritabanı migrasyonlarını çalıştır (ilk kurulumda gereklidir)
docker compose run --rm api alembic upgrade head

# Durdur (veriler korunur)
docker compose down

# Durdur ve veritabanı verisini SİL
docker compose down -v
```

Başlattıktan sonra:

- Sağlık kontrolü: <http://localhost:8000/api/v1/health>
- Hazırlık kontrolü: <http://localhost:8000/api/v1/ready>
- API dokümantasyonu (Swagger UI): <http://localhost:8000/docs>

Notlar:

- PostgreSQL verisi `medilens_postgres_data` adlı kalıcı Docker volume'ünde saklanır.
- PostgreSQL portu yalnızca `127.0.0.1` adresine açılır (varsayılan `5432`, `POSTGRES_PORT`
  ile değiştirilebilir).
- API portu (varsayılan `8000`, `API_PORT`) varsayılan olarak **yalnızca `127.0.0.1`**'de
  yayımlanır. Fiziksel cihaz testi için `API_BIND_ADDRESS` geçici olarak bilgisayarın LAN IP'sine
  ayarlanır (yalnızca güvenilir ağda) veya USB ile `adb reverse` kullanılır; ayrıntılar:
  [docs/android-device-testing.md](docs/android-device-testing.md#3-backend-bağlantısı).
- Kod değiştiyse imajı yeniden derleyin: `docker compose build api` (çalışan konteyner kodu
  imajdan alır; eski bir imajda sonraki kilometre taşlarının uç noktaları bulunmaz).
- Her iki servisin de Docker sağlık kontrolü (healthcheck) vardır.

## Backend'i Başlatma (Docker Olmadan)

Geliştirme sırasında otomatik yeniden yükleme (`--reload`) için backend'i doğrudan
çalıştırabilirsiniz. Veritabanı yine Docker'da çalışır.

```bash
# 1) Yalnızca veritabanını başlatın
docker compose up -d db
# (api konteyneri çalışıyorsa 8000 portu dolu olur: docker compose stop api)

# 2) Sanal ortam ve bağımlılıklar
cd backend
python -m venv .venv
# Windows:      .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -e ".[dev]"

# 3) Migrasyonlar
alembic upgrade head

# 4) Sunucuyu başlatın
uvicorn app.main:create_app --factory --reload --port 8000
```

Backend, ayarları depo kökündeki `.env` dosyasından (varsa `backend/.env` ile birlikte) okur.
Yerel çalıştırmada `POSTGRES_HOST=127.0.0.1` kullanılır. (`localhost` yerine `127.0.0.1`
tercih edilmiştir: Compose PostgreSQL'i yalnızca IPv4'e bağlar; `localhost` bazı sistemlerde
önce IPv6 denediği için bağlantı birkaç saniye gecikebilir.)

## Expo Uygulamasını Başlatma

```bash
cd apps/mobile
npm install
cp .env.example .env     # EXPO_PUBLIC_API_BASE_URL değerini ortamınıza göre ayarlayın
npm start                # Expo geliştirme sunucusu (Metro)
```

Terminalde:

- `a` → Android emülatörü, `i` → iOS simülatörü (yalnızca macOS), `w` → web tarayıcısı
- Fiziksel cihaz: Expo Go ile QR kodu okutun.

Uygulama, Claude Design referanslarındaki 10 ekranı içerir: Karşılama, Ana Sayfa, Kamera,
Tanıma Sürüyor, Tanıma Sonucu (3 varyant), İlaç Bilgisi, Barkod, AI Asistan, İlaç Ara ve
Ayarlar (açık / koyu / sistem teması). Ayrıntılar: **[docs/mobile-frontend.md](docs/mobile-frontend.md)**.

- **API modu (varsayılan):** Arama, ilaç/ürün ayrıntısı, resmi belgeler ve elle GTIN araması
  gerçek MediLens API'sini kullanır. Veri tabanı boşsa boş durumlar gösterilir; demo verisi
  asla sessizce yerine konmaz.
- **Demo modu** (Ayarlar → Veri kaynağı): Tamamen kurgusal bir katalog (ör. Kurgulin) ile
  arayüzü denemek içindir; her ekranda "Demo" rozeti bulunur.
- **Barkod Tarayıcı** gerçek kamerayla (`expo-camera`) GS1 DataMatrix (karekod) ve EAN-13
  okur, yalnızca GTIN'i çıkarır ve `GET /api/v1/products/by-gtin/{gtin}` ile sorgular. Seri,
  parti ve son kullanma bilgisi saklanmaz, loglanmaz, gönderilmez. Barkod okuma ürünün orijinal
  olduğunu doğrulamaz ve İTS sorgusu değildir. Ayrıntılar:
  **[docs/barcode-scanning.md](docs/barcode-scanning.md)**.
- Kamera izni ve `app.json` izin ayarlarının uygulanması için bir **geliştirme derlemesi**
  gerekir: APK'yı GitHub Actions derler (*Android APK build*); indirme ve kurulum:
  [docs/android-device-testing.md](docs/android-device-testing.md#2-geliştirme-derlemesi-github-actions-apk).
- **Kamera sekmesi** (fotoğrafla tanıma) gerçek kamera ve galeriyi kullanır; API modunda fotoğraf
  önizlemeden sonra OCR için backend'e gönderilir (saklanmaz), demo modunda hiçbir yere gönderilmez
  ve sonuç etiketli kurgusal senaryodur. Ayrıntılar: [docs/photo-recognition.md](docs/photo-recognition.md).
- **Asistan** API modunda seçili ürünün resmî belgelerinden alıntılarla yanıt verir (kaynak
  kartları ilgili belge bölümünü açar); demo modunda önceki deterministik demo yanıtları
  kullanılır. Ayrıntılar: [docs/medication-rag.md](docs/medication-rag.md).

`EXPO_PUBLIC_API_BASE_URL` değerleri:

| Ortam | Değer |
|-------|-------|
| iOS simülatörü / web | `http://localhost:8000` |
| Android emülatörü | `http://10.0.2.2:8000` |
| Fiziksel cihaz, USB (`adb reverse tcp:8000 tcp:8000`) | `http://localhost:8000` |
| Fiziksel cihaz, güvenilir Wi-Fi (`API_BIND_ADDRESS=<LAN-IP>`) | `http://<bilgisayarınızın-yerel-IP-adresi>:8000` |

`EXPO_PUBLIC_*` değişkenleri uygulama paketine gömülür; **bu değişkenlere asla gizli bilgi
yazmayın.** Değeri değiştirdikten sonra Expo sunucusunu yeniden başlatın.

## Ortam Değişkenleri

### Kök `.env` (backend + Docker Compose)

| Değişken | Varsayılan | Açıklama |
|----------|-----------|----------|
| `APP_ENV` | `development` | `development`, `test` veya `production` |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `LOG_FORMAT` | `json` (`.env.example`: `console`) | `json` (yapılandırılmış) veya `console` (okunabilir) |
| `API_DOCS_ENABLED` | boş (otomatik) | Boşsa: production dışında açık, production'da kapalı |
| `CORS_ORIGINS` | boş (CORS kapalı) | Virgülle ayrılmış izinli kaynaklar. Production'da `*` reddedilir |
| `POSTGRES_HOST` | `127.0.0.1` | Yerel backend için veritabanı adresi (Compose içinde `db` kullanılır) |
| `POSTGRES_PORT` | `5432` | Veritabanı portu; Compose'un PostgreSQL için açtığı host portu |
| `POSTGRES_USER` | `medilens` | Veritabanı kullanıcısı |
| `POSTGRES_PASSWORD` | — (zorunlu) | Veritabanı parolası. Production'da yer tutucu değerler reddedilir |
| `POSTGRES_DB` | `medilens` | Veritabanı adı |
| `DATABASE_URL` | boş | İsteğe bağlı tam SQLAlchemy URL'si; doluysa `POSTGRES_*` değerlerinin yerine geçer |
| `API_PORT` | `8000` | Compose'un API konteyneri için açtığı host portu |
| `API_BIND_ADDRESS` | `127.0.0.1` | API'nin yayımlandığı host arayüzü; cihaz testinde geçici olarak LAN IP'si |
| `INGESTION_MAX_FILE_SIZE_MB` | `20` | İçe aktarılacak PDF için en büyük boyut |
| `INGESTION_MAX_PAGES` | `200` | İçe aktarılacak PDF için en fazla sayfa |
| `INGESTION_IMPORT_ROOT` | boş (Docker'da `/imports`) | Doluysa CLI yalnızca bu dizindeki dosyaları okur |
| `CATALOG_IMPORT_MAX_FILE_SIZE_MB` | `5` | Katalog veri dosyası için en büyük boyut |
| `CATALOG_IMPORT_MAX_RECORDS` | `5000` | Bir toplu işteki en fazla kayıt |
| `CATALOG_IMPORT_ROOT` | boş (Docker'da `/imports`) | Doluysa katalog CLI'si yalnızca bu dizindeki dosyaları okur |
| `CATALOG_ALLOW_FICTIONAL_PUBLICATION` | `false` | Kurgusal test verisinin yayımına izin verir; **yalnızca izole test veritabanlarında** açın |
| `RECOGNITION_MAX_UPLOAD_MB` | `8` | Tanıma için yüklenebilecek en büyük fotoğraf |
| `RECOGNITION_OCR_TIMEOUT_SECONDS` | `20` | İstek başına toplam OCR süresi |
| `RECOGNITION_MAX_CONCURRENCY` | `2` | Süreç başına eşzamanlı OCR; fazlası `503 recognition_busy` |
| `TESSERACT_CMD` | `tesseract` | Tesseract programının yolu (Docker imajında kurulu) |
| `ASSISTANT_GENERATION_MODE` | `extractive` | `llm` yalnızca sağlayıcı ve anahtarla birlikte etkili olur |
| `ASSISTANT_LLM_PROVIDER` | boş | `anthropic` (isteğe bağlı; `pip install -e ".[llm]"`) |
| `ASSISTANT_LLM_API_KEY` | boş | LLM için açık API anahtarı; boşsa harici çağrı yapılmaz |
| `ASSISTANT_LLM_MODEL` | `claude-opus-5-5` | LLM modeli |
| `REQUEST_MAX_BODY_KB` | `64` | JSON istek gövdesi sınırı (fotoğraf yüklemesinin kendi sınırı vardır) |
| `ASSISTANT_TIMEOUT_SECONDS` | `20` | Soru başına toplam süre (LLM için `ASSISTANT_LLM_TIMEOUT_SECONDS`, 12) |

Gelişmiş tanıma ayarları: `RECOGNITION_MAX_PIXELS` (40 000 000), `RECOGNITION_MAX_SIDE` (2400),
`RECOGNITION_MIN_SIDE` (64), `RECOGNITION_OCR_LANGUAGES` (`tur+eng`).

Gelişmiş (isteğe bağlı): `DB_POOL_SIZE` (5), `DB_MAX_OVERFLOW` (10), `DB_CONNECT_TIMEOUT`
(5 saniye).

### `apps/mobile/.env`

| Değişken | Varsayılan | Açıklama |
|----------|-----------|----------|
| `EXPO_PUBLIC_API_BASE_URL` | `http://localhost:8000` | Backend adresi (`/api/v1` olmadan) |

## API Uç Noktaları

| Yöntem | Yol | Açıklama |
|--------|-----|----------|
| GET | `/api/v1/health` | Canlılık kontrolü. Veritabanına bağlanmaz. Yanıt: `{"status": "ok", "service": "medilens-api"}` |
| GET | `/api/v1/ready` | Hazırlık kontrolü. PostgreSQL bağlantısını test eder; başarılıysa `200`, değilse `503` döner |
| GET | `/api/v1/medicines` | İlaç arama: marka veya etkin madde, kısmi, Türkçe karakter duyarsız; `query`, `limit` (1–50, varsayılan 20), `offset` (0–10000) |
| GET | `/api/v1/medicines/{medication_id}` | İlaç (marka) ayrıntısı ve ürün varyantları |
| GET | `/api/v1/products/{product_id}` | Ürün varyantı: etki gücü (olduğu gibi), form, etkin maddeler, GTIN'ler, herkese açık belge meta verileri |
| GET | `/api/v1/products/by-gtin/{gtin}` | GTIN-8/12/13/14 doğrulanır, GTIN-14'e çevrilir ve tam eşleşme aranır |
| GET | `/api/v1/products/{product_id}/documents` | Herkese açık KÜB/KT sürümleri (meta veri, önce `current`); `document_type` filtresi |
| GET | `/api/v1/documents/{document_id}/sections` | Herkese açık bir belgenin bölümleri (`section_order` sırasıyla) |
| POST | `/api/v1/recognition/image` | Ambalaj fotoğrafı (ham JPEG/PNG) → OCR + katalog adayları; yazma yapmaz, görüntü saklanmaz |
| POST | `/api/v1/assistant/ask` | Seçili ürünün resmî belgelerinden kaynaklı yanıt (çıkarımsal); soru saklanmaz |
| GET | `/docs`, `/redoc` | OpenAPI dokümantasyonu (production'da varsayılan olarak kapalı) |
| GET | `/api/v1/openapi.json` | OpenAPI şeması |

İlaç API'si **salt okunurdur** (yalnızca `GET`; oturumlar PostgreSQL'de `READ ONLY` işlem
olarak açılır) ve tıbbi tavsiye sunmaz. Parametreler, yanıt örnekleri, sayfalama, GTIN
davranışı ve hata kodları: **[docs/api.md](docs/api.md)**.

**Resmî belge görünürlük politikası:** Yalnızca doğrulanmış (`verified_at` dolu) ve durumu
`current` veya `superseded` olan belge sürümleri gösterilir. Taslak (`draft`), geri çekilmiş
(`withdrawn`) ve doğrulanmamış belgeler hiçbir uç noktada yer almaz; bu belgelerin bölümleri
istendiğinde, var olmayan bir belgeyle aynı `404` yanıtı döner.

**GTIN araması** yalnızca katalog kaydını bulur; ambalajın orijinalliğini doğrulamaz ve İlaç
Takip Sistemi'ni (İTS) sorgulamaz.

Örnek (kurgusal kayıt):

```http
GET /api/v1/medicines?query=sifa
```

```json
{"items": [{"id": "6c5b4a39-2817-4f6e-9d5c-4b3a29180716", "brand_name": "Şifalin", "manufacturer": null}], "total": 1, "limit": 20, "offset": 0}
```

Tüm hatalar tek tip bir zarf ile döner ve iç ayrıntılar (istisna mesajları, gönderilen
değerler) istemciye gösterilmez:

```json
{"error": {"code": "not_found", "message": "Product not found.", "request_id": "3f2c..."}}
```

| HTTP | `code` | Ne zaman |
|------|--------|----------|
| 404 | `not_found` | Kayıt yok veya herkese açık değil |
| 405 | `method_not_allowed` | Desteklenmeyen HTTP yöntemi |
| 422 | `validation_error` | Geçersiz parametre (UUID, `limit`, `offset`, `query` uzunluğu, GTIN, `document_type`) |
| 500 | `internal_error` | Beklenmeyen hata (ayrıntı gösterilmez) |

Her yanıtta bir `X-Request-ID` başlığı bulunur; aynı kimlik loglarda da yer alır.

## Test ve Kalite Komutları

Backend (`backend/` dizininde, sanal ortam etkinken):

```bash
pytest                    # Birim testleri (PostgreSQL gerekmez; gerçek OCR testleri Tesseract yoksa atlanır)
ruff check .              # Lint
ruff format --check .     # Biçim kontrolü (düzeltmek için: ruff format .)
```

Birim testleri veritabanı gerektirmez (sağlık uç noktası testleri bellek içi SQLite engine
kullanır; şema, kısıt ve migrasyon testleri SQLite ile **çalıştırılmaz**).

PostgreSQL entegrasyon testleri (`tests/integration/`) `TEST_DATABASE_URL` tanımlıysa aynı
`pytest` çalıştırmasına dahil edilir; tanımlı değilse atlanır. Testler bu adresteki
sunucuda **benzersiz adlı geçici veritabanları** oluşturur (`medilens_test_*`), Alembic ile
migrasyonları uygular, her testi geri alınan bir işlem içinde çalıştırır ve sonunda geçici
veritabanlarını siler. Bu nedenle URL'deki kullanıcının `CREATE DATABASE` yetkisi olmalıdır
(Docker Compose'daki `medilens` kullanıcısında vardır). Geliştirme veritabanınızdaki verilere
dokunulmaz.

```bash
docker compose up -d db
# macOS/Linux:
TEST_DATABASE_URL=postgresql+psycopg://medilens:change_me@127.0.0.1:5432/medilens pytest
# Windows PowerShell:
$env:TEST_DATABASE_URL="postgresql+psycopg://medilens:change_me@127.0.0.1:5432/medilens"; pytest
```

Mobil (`apps/mobile/` dizininde):

```bash
npm run typecheck         # TypeScript doğrulaması (tsc --noEmit)
npm run lint              # ESLint
npm test                  # Jest ekran ve birim testleri (ağ istekleri taklit edilir)
npx expo-doctor           # Expo uyumluluk kontrolü
npx expo install --check  # Expo SDK sürüm uyumu (CI'da da çalışır)
```

Docker:

```bash
docker compose config --quiet   # Compose dosyasını doğrular (.env gerekir)
```

Test kapsamı:

- **Altyapı:** uygulama başlatma/kapatma, sağlık ve hazırlık uç noktaları (veritabanı
  erişilebilir ve erişilemez durumlar), yapılandırma, hata yanıtları (404, 405, 422, 500),
  CORS, istek kimliği ve yapılandırılmış loglama.
- **İlaç veritabanı (PostgreSQL):** model oluşturma, ilişkiler, benzersizlik kısıtları,
  yabancı anahtarlar ve silme kuralları, `CHECK` kısıtları (ihlaller kısıt adıyla doğrulanır),
  çoklu varyant ve çoklu etkin madde, tekrarlanan GTIN reddi, belge sürümlerinin korunması,
  bölüm sıralaması, repository sorguları, migrasyon `upgrade → downgrade → upgrade` döngüsü
  ve modeller ile migrasyonlar arasında fark olmaması.
- **İlaç API'si (PostgreSQL):** marka ve etkin madde araması, Türkçe karakter
  normalizasyonu, kısmi eşleşme, `%`/`_` kaçışlama, tekrar önleme, sayfalama ve geçersiz
  parametreler, ilaç/ürün ayrıntısı ve 404'ler, GTIN (geçerli / bilinmeyen / hatalı),
  belge listesi ve türe göre filtre, tarihî sürümler, bölüm sıralaması, taslak / geri
  çekilmiş / doğrulanmamış belgelerin gizlenmesi, oturumların havuza iadesi (hata
  durumunda dahil), salt okunur işlem, bağımlılık değiştirme (override), N+1 sorgu
  regresyon testleri, hata zarfı tutarlılığı ve arama terimlerinin loglanmaması.
- **Belge içe aktarma:** sentetik PDF'lerle dosya doğrulama (geçersiz, şifreli, büyük, boş,
  dizin dışı yol), Türkçe karakterler, KÜB/KT/belirsiz sınıflandırma, bölüm sırası ve sayfa
  numaraları, eksik başlıklar, ürün eşleştirme (yanlış etki gücü/form/üretici, benzer marka),
  tekrar tespiti, düzeltmeler, doğrulama ve yayın kuralları, sürüm geçmişi, API görünürlüğü,
  CLI hata yönetimi ve işlem geri alma (PostgreSQL).
- **Birim:** Türkçe duyarlı ad normalizasyonu, GTIN doğrulama, Pydantic şemaları.
- **Pilot uçtan uca zinciri ve olumsuz senaryolar:** bkz.
  [docs/pilot-readiness.md](docs/pilot-readiness.md#3-olumsuz-ve-güvenlik-senaryoları)
  (veritabanı kesintisi, istek boyutu sınırı, yanlış GTIN, benzer ad, farklı etki gücü vb.).

Testlerde kullanılan ilaç kayıtları `tests/fixtures/fictional_catalog.py` içinde bulunur ve
**tamamen kurgusaldır**.

## Sürekli Entegrasyon (CI)

[.github/workflows/ci.yml](.github/workflows/ci.yml), `main` dalına her push'ta, her pull
request'te ve elle (`workflow_dispatch`, GitHub Actions sekmesi veya
`gh workflow run CI --ref <dal>`) çalışır:

1. **backend** — Ruff lint ve format kontrolü, PostgreSQL servis konteyneriyle
   `alembic upgrade head` + `alembic check`, ardından tek bir `pytest` çalıştırması
   (birim + PostgreSQL entegrasyon testleri; geçici test veritabanlarıyla). Gerçek OCR testleri
   için `tesseract-ocr` ve `tesseract-ocr-tur` kurulur.
2. **mobile** — `npm ci`, Expo SDK uyumluluğu (`npx expo install --check`), TypeScript
   doğrulaması, ESLint ve Jest ekran/birim testleri (kamera ve ağ istekleri taklit edilir).
3. **docker** — `docker compose config` doğrulaması ve backend imajının derlenmesi.

Feature dallarına yapılan push'lar CI'ı tek başına tetiklemez; CI, pull request açıldığında
veya elle başlatıldığında çalışır. Son başarılı çalıştırma `main` (4595b7c) üzerindedir;
Kilometre Taşı 7–9 dalları için henüz CI çalıştırması yoktur.

## GitHub ve Dal Stratejisi

- **Depo:** [github.com/kaanarda-dev/medilens-ai](https://github.com/kaanarda-dev/medilens-ai)
  (özel / private). Varsayılan dal: `main`.
- **`main`:** Tamamlanmış ve doğrulanmış en son kilometre taşı. Yalnızca ileri sarma
  (fast-forward) ile ilerler; geçmiş yeniden yazılmaz, force push yapılmaz.
- **`feat/<ad>`:** Her kilometre taşı kendi dalında geliştirilir (ör.
  `feat/medication-data-onboarding`). Tamamlanan kilometre taşı dalları arşiv olarak korunur.
- **`chore/<ad>`:** Altyapı, CI ve dokümantasyon gibi özellik dışı değişiklikler.

Pull request akışı:

```bash
git switch main && git pull --ff-only
git switch -c feat/<ad>
# … geliştirme ve yerel testler …
git push -u origin feat/<ad>
gh pr create --base main          # CI pull request üzerinde çalışır
# CI yeşilse main ileri sarılır (fast-forward); merge commit'i oluşturulmaz.
```

Ücretsiz plandaki özel depolarda dal koruma kuralları kullanılamadığı için bu akış teknik
olarak zorlanmaz; bir çalışma kuralıdır.

## Proje Yapısı

```text
medilens-ai/
├── apps/
│   └── mobile/                  # Expo (React Native + TypeScript) uygulaması
│       ├── src/
│       │   ├── app/             # Expo Router ekranları: (tabs)/ (Ana Sayfa, Tara, Asistan),
│       │   │                    #   onboarding, scan/, barcode, search, medication/, product/,
│       │   │                    #   document/, settings, info/
│       │   ├── api/             # OpenAPI'den alınan tipler + 6 uç nokta servisi
│       │   ├── components/      # Tasarım sistemi bileşenleri
│       │   ├── data/            # Veri kaynağı seçimi (API / demo), demo/ kurgusal katalog, GTIN
│       │   ├── features/        # barcode/ (GS1 ayrıştırıcı, durum makinesi, GTIN sorgusu),
│       │   │                    #   demo tanıma, demo asistan, belge bölümü eşlemesi
│       │   ├── theme/           # Tasarım token'ları ve tema sağlayıcısı
│       │   ├── settings/        # Kalıcı tercihler
│       │   ├── config/api.ts    # API yapılandırması (EXPO_PUBLIC_API_BASE_URL)
│       │   ├── lib/http.ts      # Yeniden kullanılabilir HTTP istemcisi
│       │   └── __tests__/       # Jest ekran ve birim testleri
│       ├── assets/              # Expo varsayılan ikonları
│       ├── app.json             # Expo yapılandırması
│       ├── AGENTS.md            # Expo'nun geliştirme yönergeleri (şablondan)
│       ├── .env.example
│       └── package.json
├── backend/
│   ├── app/
│   │   ├── api/v1/              # /api/v1: deps.py, routes/ (health, medicines, products, documents)
│   │   ├── core/                # config, logging, middleware, errors, request_context
│   │   ├── db/                  # SQLAlchemy Base ve oturum yönetimi
│   │   ├── models/              # ORM modelleri: medication.py, document.py, enums.py, mixins.py
│   │   ├── schemas/             # Pydantic: catalog (API yanıtları), medications, documents, health, errors
│   │   ├── services/
│   │   │   ├── medications/     # catalog, visibility, repository, belge sürümleme, normalizasyon, GTIN
│   │   │   ├── ingestion/       # PDF doğrulama, metin, sınıflandırma, bölümler, eşleştirme, iş akışı
│   │   │   ├── catalog_import/  # Katalog aktarımı: manifest, CSV/JSON, eşleştirme, onay, yayın
│   │   │   ├── recognition/     # Fotoğraf tanıma: görüntü doğrulama, OCR, normalizasyon, sıralama
│   │   │   ├── assistant/       # Kaynağa dayalı asistan: erişim, kanıt, üretim, kaynaklar, güvenlik
│   │   │   └── barcode/, rag/   # yer tutucu
│   │   ├── cli/                 # Yönetim CLI'si: python -m app.cli documents … | catalog …
│   │   └── main.py              # Uygulama fabrikası: create_app()
│   ├── alembic/
│   │   └── versions/            # 0001 şema, 0002 belge denetimi, 0003 katalog aktarımı
│   ├── alembic.ini
│   ├── tests/
│   │   ├── fixtures/            # Kurgusal test verileri
│   │   └── integration/         # PostgreSQL entegrasyon ve migrasyon testleri
│   ├── Dockerfile
│   └── pyproject.toml           # Bağımlılıklar + Ruff + Pytest yapılandırması
├── design/
│   └── reference/               # Claude Design referansları (HTML prototip + PNG arşivi)
├── docs/
│   ├── api.md                   # Salt okunur ilaç API'si
│   ├── document-ingestion.md    # KÜB/KT içe aktarma, doğrulama ve yayın
│   ├── mobile-frontend.md       # Mobil ekranlar, token'lar, API entegrasyonu, demo modu
│   ├── barcode-scanning.md      # Kamera ile barkod / GS1 DataMatrix okuma
│   ├── medication-data-onboarding.md  # Doğrulanmış ilaç verisi aktarımı ve GTIN eşleme
│   ├── photo-recognition.md     # Fotoğrafla tanıma: OCR, eşleştirme, gizlilik, değerlendirme
│   ├── medication-rag.md        # Kaynağa dayalı asistan (RAG): erişim, kaynaklar, güvenlik
│   ├── pilot-readiness.md       # Pilot hazırlığı: doğrulananlar, engeller, kabul listesi
│   ├── android-device-testing.md # Android fiziksel cihaz test prosedürü
│   ├── architecture.md
│   └── database-schema.md       # Veritabanı şeması ve ER diyagramı
├── .github/workflows/ci.yml
├── docker-compose.yml
├── .env.example
├── .gitattributes
├── .gitignore
└── README.md
```

## Güvenlik İlkeleri

- Kodda gizli bilgi yoktur; parolalar ve bağlantı bilgileri ortam değişkenlerinden okunur.
  `.env` dosyaları Git'e eklenmez.
- `APP_ENV=production` iken: yer tutucu veritabanı parolaları ve `*` CORS kaynağı reddedilir,
  API dokümantasyonu varsayılan olarak kapatılır.
- Loglara istek gövdesi, sorgu parametreleri ve başlıklar yazılmaz; yalnızca yöntem, yol,
  durum kodu, süre ve istek kimliği loglanır. SQL ifadeleri varsayılan olarak loglanmaz.
- Doğrulama hatalarında gönderilen değerler yanıta geri yansıtılmaz; 500 hatalarında iç
  ayrıntı istemciye gösterilmez (yığın izi yalnızca sunucu loguna yazılır). Hazırlık
  kontrolündeki veritabanı hatalarında yalnızca hata türü loglanır; sürücü mesajı (sunucu
  adresi, kullanıcı adı vb.) loglanmaz.
- Gerçek ilaç verisi yoktur, tıbbi görüntü saklanmaz, kişisel sağlık verisi toplanmaz.
- Backend konteyneri ayrıcalıksız (root olmayan) bir kullanıcıyla çalışır.
- Veritabanı kesintileri `503 database_unavailable` olarak döner; sürücü mesajı yanıtta ve
  logda yer almaz. JSON istek gövdeleri `REQUEST_MAX_BODY_KB` ile sınırlıdır (413).
- `APP_ENV=production` iken `CATALOG_ALLOW_FICTIONAL_PUBLICATION=true` ve `DATABASE_URL`
  içindeki yer tutucu parolalar reddedilir.
- Henüz kimlik doğrulama, hız sınırlama ve TLS yoktur; bu nedenle **herkese açık dağıtım
  engellidir** (gereksinimler: [docs/pilot-readiness.md](docs/pilot-readiness.md#6-güvenlik-ve-gizlilik-incelemesi)).

## Mevcut Sınırlamalar

- Barkod tarama, fotoğrafla tanıma ve asistan uygulanmıştır, ancak veri tabanı boş olduğu için
  gerçek kutular şu anda "bulunamadı / tanınamadı" sonucunu verir ve asistanın yanıtlayacağı
  yayımlanmış belge yoktur.
- Asistan yalnızca küçük, kurgusal bir fikstür setinde değerlendirilmiştir; gerçek belgelerde
  güvenilirlik ölçülmemiştir. Sözcüksel erişim eşanlamlıları yakalamaz; konuşma bağlamı yoktur;
  LLM modu canlı API ile denenmemiştir.
- Fotoğrafla tanıma yalnızca kurgusal sentetik görüntülerde (Docker'da gerçek Tesseract ile)
  değerlendirilmiştir; gerçek ambalajlarda ve fiziksel cihazda doğrulanmamıştır. Bulanık
  eşleştirme yoktur (OCR hatası eşleşmemeye yol açar). Fotoğraf kendi backend'inize gönderilir;
  üretimde HTTPS zorunludur.
- Veritabanı boştur; gerçek ilaç verisi henüz içe aktarılmamıştır (aktarım hattı hazırdır,
  ancak yetkili ve doğrulanabilir bir kaynak dosyası henüz yoktur). Bu nedenle yerel API
  aramaları şu anda boş sonuç döndürür. İlk gerçek pilot için gerekenler:
  [docs/medication-data-onboarding.md](docs/medication-data-onboarding.md#12-ilk-gerçek-veri-pilotu-kontrol-listesi).
- Katalog CLI'sindeki `--actor` değerleri doğrulanmış kimlik değildir; yayımlanmış toplu işler
  otomatik geri alınamaz (belgelenmiş telafi süreci uygulanır).
- Belge içe aktarma yalnızca yerel, metin tabanlı PDF'leri destekler (OCR, kazıma, toplu
  indirme yoktur); bölüm tanıma standart KÜB/KT şablonuna dayanır ve insan incelemesi
  zorunludur. `--actor` doğrulanmış bir kimlik değildir. Ayrıntılar:
  [docs/document-ingestion.md](docs/document-ingestion.md#7-bilinen-sınırlamalar).
- API'de kimlik doğrulama ve hız sınırlama yoktur; yazma uç noktası yoktur.
- Bir resmî belge tek bir ürün varyantına bağlanır. Birden fazla etki gücünü kapsayan tek bir
  KÜB/KT, şimdilik her varyant için ayrı kayıt olarak saklanmalıdır.
- `updated_at` ORM üzerinden yapılan güncellemelerde yenilenir; doğrudan SQL ile yapılan
  güncellemelerde açıkça ayarlanmalıdır.
- Arama, normalize edilmiş adlarda kısmi (alt dize) eşleşmedir; bulanık (fuzzy) arama, eş
  anlamlı ve yazım hatası toleransı yoktur. `LIKE '%terim%'` sorguları indeks kullanmaz;
  büyük veri hacminde `pg_trgm` indeksi gerekebilir.
- Görsel-dil modeli veya bulut görüntü API'si kullanılmaz; asistanın varsayılan modu metin
  üretmez (resmî pasaj alıntısı).
- Hiçbir özellik fiziksel cihazda doğrulanmamıştır; prosedür:
  [docs/android-device-testing.md](docs/android-device-testing.md).
- Belge geri çekme için denetim kaydı bırakan bir CLI komutu yoktur.
- Barkod okuma gerçek bir cihazda **doğrulanmamıştır** (taklit kamera ile Jest testleri ve
  Android JS paketi derlemesiyle doğrulandı). GS1 ayırıcılarının (GS) korunması platforma
  bağlıdır; ayrıntılar: [docs/barcode-scanning.md](docs/barcode-scanning.md#11-platform-sınırlamaları).
  Orijinallik/İTS doğrulaması yoktur.
- Kimlik doğrulama, kullanıcı hesapları ve hız sınırlama (rate limiting) yoktur.
- Docker imajı tek aşamalıdır ve geliştirme odaklıdır; production dağıtım yapılandırması
  (ters vekil sunucu, TLS, gizli bilgi yönetimi) henüz yoktur.

## Planlanan Kilometre Taşları

| # | Kilometre taşı | Durum |
|---|----------------|-------|
| 0 | Proje Altyapısı | ✅ Tamamlandı |
| 1 | İlaç Veritabanı Şeması ve Migrasyonlar | ✅ Tamamlandı |
| 2 | Salt Okunur İlaç API'si | ✅ Tamamlandı |
| 3 | Resmî Belgelerin Kontrollü İçe Aktarımı | ✅ Tamamlandı |
| 4 | Mobil Ön Yüz (Claude Design arayüzleri) | ✅ Tamamlandı |
| 5 | Gerçek Barkod ve GS1 DataMatrix Okuma | ✅ Tamamlandı |
| 6 | Doğrulanmış İlaç Verisi Aktarımı ve GTIN Eşleme (iş akışı; gerçek veri henüz yok) | ✅ Tamamlandı |
| 7 | Fotoğrafla Tanıma Temeli (OCR + muhafazakâr aday eşleştirme) | ✅ Tamamlandı |
| 8 | Kaynağa Dayalı İlaç Asistanı (çıkarımsal RAG; LLM isteğe bağlı) | ✅ Tamamlandı |
| 9 | Entegrasyon Sağlamlaştırması ve Pilot Hazırlığı (dahili teste hazır; pilot değil) | ✅ Tamamlandı |
| — | Resmî KÜB/KT belgelerinin işlenmesi ve ilaç bilgisi ekranları | Planlandı |

Sonraki kilometre taşlarının sıralaması kesinleşmemiştir.
