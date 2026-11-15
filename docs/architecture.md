# Mimari Notları

Bu belge, Kilometre Taşı 1 itibarıyla **mevcut** altyapıyı açıklar. Veritabanı şemasının
ayrıntıları için: [database-schema.md](database-schema.md).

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
Exception handlers        HTTPException / doğrulama hataları → ortak hata zarfı
  │
  ▼
api/v1 router  ──▶  (gelecekte) services/*  ──▶  repository  ──▶  db (Session)  ──▶  PostgreSQL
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
