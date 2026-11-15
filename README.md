# MediLens AI

MediLens AI, Türkiye'deki kullanıcıların ilaçları tanımlamasına ve resmî ilaç bilgilerini
anlamasına yardımcı olmayı hedefleyen, Türkçe, yapay zekâ destekli bir mobil uygulamadır.

> **Önemli:** MediLens AI bir **ilaç bilgilendirme** uygulamasıdır. Tanı koymaz, tedavi
> önermez ve hekim ya da eczacı görüşünün yerine geçmez.

> **Proje durumu:** Kilometre Taşı 0 (Proje Altyapısı) tamamlandı. Şu anda yalnızca teknik
> altyapı mevcuttur; aşağıda listelenen MVP özelliklerinin **hiçbiri henüz uygulanmamıştır**.

---

## İçindekiler

- [MVP Özellikleri (Planlanan)](#mvp-özellikleri-planlanan)
- [Teknoloji Yığını](#teknoloji-yığını)
- [Mimari](#mimari)
- [Kurulum Gereksinimleri](#kurulum-gereksinimleri)
- [Yerel Geliştirme Ortamı Kurulumu](#yerel-geliştirme-ortamı-kurulumu)
- [Docker Talimatları](#docker-talimatları)
- [Backend'i Başlatma (Docker Olmadan)](#backendi-başlatma-docker-olmadan)
- [Expo Uygulamasını Başlatma](#expo-uygulamasını-başlatma)
- [Ortam Değişkenleri](#ortam-değişkenleri)
- [API Uç Noktaları](#api-uç-noktaları)
- [Test ve Kalite Komutları](#test-ve-kalite-komutları)
- [Sürekli Entegrasyon (CI)](#sürekli-entegrasyon-ci)
- [Proje Yapısı](#proje-yapısı)
- [Güvenlik İlkeleri](#güvenlik-ilkeleri)
- [Mevcut Sınırlamalar](#mevcut-sınırlamalar)
- [Planlanan Kilometre Taşları](#planlanan-kilometre-taşları)

---

## MVP Özellikleri (Planlanan)

| # | Özellik | Açıklama | Durum |
|---|---------|----------|-------|
| 1 | Fotoğrafla ilaç tanıma | İlaç ambalajının fotoğrafından ilacı tanımlama | Planlandı |
| 2 | Barkodla tanıma | GS1 DataMatrix ve EAN barkodlarını okuyup doğrulanmış kayıtlarla eşleştirme | Planlandı |
| 3 | Resmî ilaç bilgileri | Resmî KÜB/KT belgelerine dayanan, anlaşılır ilaç bilgisi sunma | Planlandı |
| 4 | Yapay zekâ ilaç asistanı | Kaynak gösteren, RAG (retrieval-augmented generation) tabanlı soru-cevap | Planlandı |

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
- **`backend/app/models`, `backend/app/schemas`** — ORM modelleri (henüz tablo yok) ve
  Pydantic şemaları.
- **`backend/app/services/*`** — İş yeteneklerine göre ayrılmış modüller (`medications`,
  `recognition`, `barcode`, `rag`). Şu anda yalnızca boş yer tutuculardır.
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
git clone <repo-url> medilens-ai
cd medilens-ai

# Ortam değişkenleri dosyasını oluşturun ve gerekirse düzenleyin
cp .env.example .env
```

`.env` dosyası Git tarafından yok sayılır. `.env.example` içindeki `POSTGRES_PASSWORD=change_me`
değeri yalnızca yerel geliştirme içindir; `APP_ENV=production` iken uygulama bu değerle
**başlamayı reddeder**.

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

# Veritabanı migrasyonlarını çalıştır (şimdilik migrasyon yok; komut hazır)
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
- API portu (varsayılan `8000`, `API_PORT`) tüm ağ arayüzlerine açılır; böylece aynı ağdaki
  bir telefon Expo Go ile backend'e erişebilir.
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

# 3) Migrasyonlar (şimdilik migrasyon yok)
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

Şu anda uygulamada yalnızca **"MediLens AI"** başlığını ve geliştirmenin sürdüğünü belirten
bir mesajı gösteren yer tutucu bir ana ekran bulunur.

`EXPO_PUBLIC_API_BASE_URL` değerleri:

| Ortam | Değer |
|-------|-------|
| iOS simülatörü / web | `http://localhost:8000` |
| Android emülatörü | `http://10.0.2.2:8000` |
| Fiziksel cihaz (Expo Go) | `http://<bilgisayarınızın-yerel-IP-adresi>:8000` |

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
| GET | `/docs`, `/redoc` | OpenAPI dokümantasyonu (production'da varsayılan olarak kapalı) |
| GET | `/api/v1/openapi.json` | OpenAPI şeması |

Tüm hatalar tek tip bir zarf ile döner ve iç ayrıntılar (istisna mesajları, gönderilen
değerler) istemciye gösterilmez:

```json
{"error": {"code": "not_found", "message": "Not Found", "request_id": "3f2c..."}}
```

Her yanıtta bir `X-Request-ID` başlığı bulunur; aynı kimlik loglarda da yer alır.

## Test ve Kalite Komutları

Backend (`backend/` dizininde, sanal ortam etkinken):

```bash
pytest                    # Birim testleri (PostgreSQL gerekmez; SQLite bellek içi kullanılır)
ruff check .              # Lint
ruff format --check .     # Biçim kontrolü (düzeltmek için: ruff format .)
```

PostgreSQL entegrasyon testleri `TEST_DATABASE_URL` tanımlıysa aynı `pytest` çalıştırmasına
dahil edilir; tanımlı değilse atlanır:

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
```

Docker:

```bash
docker compose config --quiet   # Compose dosyasını doğrular (.env gerekir)
```

Test kapsamı: uygulama başlatma/kapatma, sağlık ve hazırlık uç noktaları (veritabanı erişilebilir
ve erişilemez durumlar), yapılandırma yükleme ve doğrulama, hata yanıtları (404, 405, 422, 500),
CORS, istek kimliği ve yapılandırılmış loglama.

## Sürekli Entegrasyon (CI)

[.github/workflows/ci.yml](.github/workflows/ci.yml), `main` dalına her push'ta ve her pull
request'te çalışır:

1. **backend** — Ruff lint ve format kontrolü, PostgreSQL servis konteyneriyle
   `alembic upgrade head` + `alembic check`, ardından tek bir `pytest` çalıştırması
   (birim + entegrasyon testleri).
2. **mobile** — `npm ci` ve TypeScript doğrulaması.
3. **docker** — `docker compose config` doğrulaması ve backend imajının derlenmesi.

## Proje Yapısı

```text
medilens-ai/
├── apps/
│   └── mobile/                  # Expo (React Native + TypeScript) uygulaması
│       ├── src/
│       │   ├── app/             # Expo Router ekranları (dosya tabanlı yönlendirme)
│       │   │   ├── _layout.tsx  # Kök Stack navigasyonu
│       │   │   └── index.tsx    # Yer tutucu ana ekran
│       │   ├── config/api.ts    # API yapılandırması (EXPO_PUBLIC_API_BASE_URL)
│       │   └── lib/http.ts      # Yeniden kullanılabilir HTTP istemcisi
│       ├── assets/              # Expo varsayılan ikonları
│       ├── app.json             # Expo yapılandırması
│       ├── AGENTS.md            # Expo'nun geliştirme yönergeleri (şablondan)
│       ├── .env.example
│       └── package.json
├── backend/
│   ├── app/
│   │   ├── api/v1/              # /api/v1 yönlendirmesi ve uç noktalar (routes/health.py)
│   │   ├── core/                # config, logging, middleware, errors, request_context
│   │   ├── db/                  # SQLAlchemy Base ve oturum yönetimi
│   │   ├── models/              # ORM modelleri (henüz yok)
│   │   ├── schemas/             # Pydantic şemaları (health, errors)
│   │   ├── services/            # medications, recognition, barcode, rag (yer tutucu)
│   │   └── main.py              # Uygulama fabrikası: create_app()
│   ├── alembic/                 # Migrasyon ortamı (versions/ henüz boş)
│   ├── alembic.ini
│   ├── tests/                   # Pytest testleri (integration/ PostgreSQL gerektirir)
│   ├── Dockerfile
│   └── pyproject.toml           # Bağımlılıklar + Ruff + Pytest yapılandırması
├── design/
│   └── reference/               # Claude Design referansları (sonraki kilometre taşında)
├── docs/
│   └── architecture.md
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
- Henüz kimlik doğrulama yoktur (bilinçli olarak sonraki aşamalara bırakılmıştır).

## Mevcut Sınırlamalar

- MVP özelliklerinin hiçbiri uygulanmamıştır (tanıma, barkod, ilaç bilgisi, yapay zekâ asistanı).
- Veritabanı şeması ve migrasyon yoktur; `alembic/versions/` boştur.
- Mobil uygulama yalnızca yer tutucu bir ana ekrandan oluşur; Claude Design tasarımları henüz
  uygulanmamıştır.
- Kimlik doğrulama, kullanıcı hesapları ve hız sınırlama (rate limiting) yoktur.
- Docker imajı tek aşamalıdır ve geliştirme odaklıdır; production dağıtım yapılandırması
  (ters vekil sunucu, TLS, gizli bilgi yönetimi) henüz yoktur.
- Mobil tarafta henüz otomatik test ve lint yapılandırması yoktur (yalnızca TypeScript
  doğrulaması).

## Planlanan Kilometre Taşları

| # | Kilometre taşı | Durum |
|---|----------------|-------|
| 0 | Proje Altyapısı | ✅ Tamamlandı |
| 1 | İlaç Veritabanı Şeması ve Migrasyonlar | Sıradaki |
| — | Claude Design arayüzlerinin uygulanması | Planlandı |
| — | Barkodla tanıma (GS1 DataMatrix / EAN) | Planlandı |
| — | Resmî KÜB/KT belgelerinin işlenmesi ve ilaç bilgisi ekranları | Planlandı |
| — | Fotoğrafla ilaç tanıma | Planlandı |
| — | RAG tabanlı yapay zekâ ilaç asistanı | Planlandı |

1. kilometre taşından sonraki sıralama kesinleşmemiştir.
