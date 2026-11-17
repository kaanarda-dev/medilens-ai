# MediLens AI — Salt Okunur İlaç API'si

Bu belge Kilometre Taşı 2 ile eklenen **salt okunur** ilaç API'sini açıklar. Tüm uç noktalar
`/api/v1` altındadır ve yalnızca `GET` isteklerini kabul eder.

> Bu API veritabanındaki kayıtlar hakkında bilgi verir; **tıbbi tavsiye, tanı, doz önerisi
> veya tedavi yönlendirmesi sunmaz.** Örneklerdeki tüm kayıtlar kurgusaldır (Kurgulin,
> Demokombin, Fiktivol vb.) ve gerçek ilaçlara veya resmî belgelere karşılık gelmez.

Etkileşimli dokümantasyon (geliştirme ortamında): <http://localhost:8000/docs> ·
OpenAPI şeması: `/api/v1/openapi.json`

## Uç Noktalar

| Yöntem | Yol | Açıklama |
|--------|-----|----------|
| GET | `/api/v1/medicines` | İlaç arama (marka veya etkin madde), sayfalı |
| GET | `/api/v1/medicines/{medication_id}` | İlaç (marka) ayrıntısı ve ürün varyantları |
| GET | `/api/v1/products/{product_id}` | Ürün varyantı ayrıntısı |
| GET | `/api/v1/products/by-gtin/{gtin}` | GTIN (barkod numarası) ile ürün arama |
| GET | `/api/v1/products/{product_id}/documents` | Ürünün herkese açık resmî belge sürümleri (meta veri) |
| GET | `/api/v1/documents/{document_id}/sections` | Herkese açık bir belgenin bölümleri |
| POST | `/api/v1/recognition/image` | Fotoğrafla tanıma: ham JPEG/PNG gövde → OCR gözlemleri + katalog adayları (ayrıntılar: [photo-recognition.md](photo-recognition.md)) |
| POST | `/api/v1/assistant/ask` | Kaynağa dayalı asistan: `{product_id, question}` → seçili ürünün current/doğrulanmış belgelerinden alıntılar + kaynaklar; ret, yetersiz kanıt ve çelişki durumları (ayrıntılar: [medication-rag.md](medication-rag.md)) |

Kimlikler (`medication_id`, `product_id`, `document_id`) UUID'dir; geçersiz bir UUID `422`
döndürür.

---

## 1. İlaç Arama — `GET /api/v1/medicines`

| Parametre | Tür | Varsayılan | Kural |
|-----------|-----|-----------|-------|
| `query` | metin | — | En fazla 100 karakter. Boş veya yalnızca boşluksa tüm ilaçlar listelenir |
| `limit` | tam sayı | `20` | `1`–`50` |
| `offset` | tam sayı | `0` | `0`–`10000` |

**Eşleştirme kuralları**

- Marka adlarında **ve** etkin madde adlarında arama yapılır.
- **Kısmi eşleşme:** `gulin` → Kurgulin.
- **Büyük/küçük harf duyarsız** ve **Türkçe karakter katlamalı** (mevcut
  `normalization` modülü ile aynı kural): `ŞİFA`, `şifa`, `sifa` → Şifalin; `ORNEK` →
  Örnekamid içeren ürünler.
- `%` ve `_` karakterleri joker değil, düz metin olarak aranır.
- Bir ilacın birden fazla etkin maddesi eşleşse bile ilaç sonuçta **yalnızca bir kez** yer
  alır.
- Bulanık (fuzzy) arama yoktur.

**Sıralama (deterministik):** tam marka eşleşmesi → marka başlangıcı eşleşmesi → marka
içinde geçen eşleşme → yalnızca etkin madde eşleşmesi; ardından marka adı, üretici ve kimlik.
`query` verilmezse marka adına göre alfabetik sıralanır.

**Sayfalama:** `total` tüm sayfalardaki eşleşme sayısıdır. `offset` değeri `total`'i aşarsa
`items` boş döner (hata değildir).

```http
GET /api/v1/medicines?query=kurgu&limit=2&offset=0
```

```json
{
  "items": [
    {
      "id": "0b8f6f5e-3c1a-4c2e-9d1e-6a1f2b3c4d5e",
      "brand_name": "Kurgulin",
      "manufacturer": "Kurgusal İlaç Laboratuvarları (fictional)"
    },
    {
      "id": "3e2d1c0b-9a8f-4e7d-8c6b-5a4f3e2d1c0b",
      "brand_name": "Kurgu%Test",
      "manufacturer": null
    }
  ],
  "total": 3,
  "limit": 2,
  "offset": 0
}
```

Sonuç yoksa: `{"items": [], "total": 0, "limit": 20, "offset": 0}` (HTTP 200).

## 2. İlaç Ayrıntısı — `GET /api/v1/medicines/{medication_id}`

```json
{
  "id": "0b8f6f5e-3c1a-4c2e-9d1e-6a1f2b3c4d5e",
  "brand_name": "Kurgulin",
  "manufacturer": "Kurgusal İlaç Laboratuvarları (fictional)",
  "products": [
    {
      "id": "5d7e9f10-2a3b-4c5d-8e9f-0a1b2c3d4e5f",
      "strength": "500 mg",
      "pharmaceutical_form": "film kaplı tablet",
      "package_description": "20 film kaplı tablet",
      "status": "active",
      "active_ingredients": ["Fiktivol"]
    },
    {
      "id": "7f8e9d0c-1b2a-4c3d-9e8f-7a6b5c4d3e2f",
      "strength": "125 mg/5 ml",
      "pharmaceutical_form": "şurup",
      "package_description": "100 ml şişe",
      "status": "discontinued",
      "active_ingredients": ["Fiktivol"]
    }
  ]
}
```

Varyantlar farmasötik form, etki gücü, ambalaj ve kimliğe göre sıralanır. Etkin madde adları
alfabetik sıradadır. Ürünü olmayan bir ilaç için `products` boş listedir. Bulunamazsa `404`.

## 3. Ürün Ayrıntısı — `GET /api/v1/products/{product_id}`

```json
{
  "id": "5d7e9f10-2a3b-4c5d-8e9f-0a1b2c3d4e5f",
  "medication_id": "0b8f6f5e-3c1a-4c2e-9d1e-6a1f2b3c4d5e",
  "brand_name": "Kurgulin",
  "manufacturer": "Kurgusal İlaç Laboratuvarları (fictional)",
  "strength": "500 mg",
  "pharmaceutical_form": "film kaplı tablet",
  "package_description": "20 film kaplı tablet",
  "status": "active",
  "active_ingredients": [
    {
      "id": "1c2d3e4f-5a6b-4c7d-8e9f-0a1b2c3d4e5f",
      "name": "Fiktivol",
      "amount": "500",
      "unit": "mg",
      "concentration_basis": "1 film kaplı tablet"
    }
  ],
  "identifiers": [{"identifier_type": "gtin", "identifier_value": "02000000000008"}],
  "documents": [
    {
      "id": "9a8b7c6d-5e4f-4a3b-9c2d-1e0f9a8b7c6d",
      "document_type": "KUB",
      "title": "Kurgulin 500 mg Film Kaplı Tablet KÜB (kurgusal)",
      "document_version": "2",
      "publication_date": "2025-03-01",
      "verified_at": "2025-03-05T09:00:00Z",
      "status": "current",
      "source_url": "https://example.invalid/kurgusal/kurgulin-500-kub-v2.pdf"
    }
  ]
}
```

- `strength` resmî ifadedir ve **olduğu gibi** döner (ör. `200 mg + 50 mg`, `%2`); API bu
  ifadeyi yorumlamaz veya dönüştürmez.
- `amount` kesinliği korumak için **metin** olarak döner (`"500"`, `"0.5"`); kayıtlı değilse
  `amount`, `unit` ve `concentration_basis` `null` olur.
- `documents` yalnızca [herkese açık](#resmî-belge-görünürlük-politikası) belge sürümlerini
  içerir.

## 4. GTIN ile Ürün Arama — `GET /api/v1/products/by-gtin/{gtin}`

- Kabul edilen biçimler: GTIN-8, GTIN-12, GTIN-13 (EAN-13) ve GTIN-14; yalnızca rakam.
- GS1 kontrol basamağı doğrulanır.
- Değer, mevcut `identifiers` modülüyle **14 haneye** (GTIN-14) tamamlanır ve saklanan
  tanımlayıcıyla **tam eşleşme** aranır: `2000000000008` ve `02000000000008` aynı ürünü
  bulur.
- Yanıt, ürün ayrıntısı uç noktasıyla aynı yapıdadır.

| Durum | Yanıt |
|-------|-------|
| Geçerli ve kayıtlı GTIN | `200` + ürün ayrıntısı |
| Geçerli ama kayıtlı olmayan GTIN | `404` `not_found` |
| Hatalı GTIN (harf, yanlış uzunluk, yanlış kontrol basamağı) | `422` `validation_error` |

> **Önemli:** GTIN araması yalnızca MediLens katalog kaydını bulur. Ambalajın **orijinal
> olduğunu doğrulamaz** ve Türkiye'nin **İlaç Takip Sistemi'ni (İTS) sorgulamaz.** Barkod
> tarama (kamera) bu API'nin parçası değildir.

## 5. Ürün Belgeleri — `GET /api/v1/products/{product_id}/documents`

| Parametre | Tür | Kural |
|-----------|-----|-------|
| `document_type` | `KUB` \| `KT` | İsteğe bağlı filtre; başka değer `422` döndürür |

```json
{
  "product_id": "5d7e9f10-2a3b-4c5d-8e9f-0a1b2c3d4e5f",
  "items": [
    {
      "id": "9a8b7c6d-5e4f-4a3b-9c2d-1e0f9a8b7c6d",
      "document_type": "KUB",
      "title": "Kurgulin 500 mg Film Kaplı Tablet KÜB (kurgusal)",
      "document_version": "2",
      "publication_date": "2025-03-01",
      "verified_at": "2025-03-05T09:00:00Z",
      "status": "current",
      "source_url": "https://example.invalid/kurgusal/kurgulin-500-kub-v2.pdf"
    },
    {
      "id": "4b5c6d7e-8f9a-4b0c-8d1e-2f3a4b5c6d7e",
      "document_type": "KUB",
      "title": "Kurgulin 500 mg Film Kaplı Tablet KÜB (kurgusal)",
      "document_version": "1",
      "publication_date": "2024-01-10",
      "verified_at": "2024-02-02T09:00:00Z",
      "status": "superseded",
      "source_url": "https://example.invalid/kurgusal/kurgulin-500-kub-v1.pdf"
    }
  ]
}
```

- Belge **içeriği döndürülmez** (yalnızca meta veri). Checksum, indirme zamanı gibi iç
  alanlar gösterilmez.
- Sıralama: belge türü; her türde önce `current` sürüm, sonra yayım tarihine göre (yeniden
  eskiye), ardından oluşturulma zamanı ve kimlik.
- Ürünün herkese açık belgesi yoksa `items` boş listedir; ürün yoksa `404`.

## 6. Belge Bölümleri — `GET /api/v1/documents/{document_id}/sections`

```json
{
  "document_id": "9a8b7c6d-5e4f-4a3b-9c2d-1e0f9a8b7c6d",
  "document_type": "KUB",
  "title": "Kurgulin 500 mg Film Kaplı Tablet KÜB (kurgusal)",
  "status": "current",
  "items": [
    {
      "section_key": "1",
      "heading": "KÜB v2 — Bölüm 1 (kurgusal)",
      "content": "KURGUSAL TEST İÇERİĞİDİR. Gerçek bir ilaca veya belgeye ait değildir.",
      "page_number": 1,
      "section_order": 0
    }
  ]
}
```

Bölümler `section_order`, ardından kimliğe göre sıralanır. İçerik saklandığı gibi döner;
yapay zekâ özeti üretilmez. Belge yoksa **veya herkese açık değilse** aynı `404` yanıtı döner.

---

## Resmî Belge Görünürlük Politikası

Muhafazakâr kural (`app/services/medications/visibility.py`): bir belge sürümü public API'de
yalnızca şu iki koşul **birlikte** sağlanırsa gösterilir:

1. Durumu `current` (yürürlükteki doğrulanmış sürüm) veya `superseded` (daha önce
   doğrulanmış, yerini yeni sürüme bırakmış tarihî sürüm) olmalı, **ve**
2. `verified_at` (resmî kaynakla doğrulanma zamanı) dolu olmalı.

| Durum | `verified_at` | Public API |
|-------|---------------|-----------|
| `current` | dolu | ✅ Gösterilir |
| `superseded` | dolu | ✅ Tarihî sürüm olarak gösterilir |
| `superseded` | boş | ❌ Gizli |
| `draft` | herhangi | ❌ Gizli (doğrulanmamış) |
| `withdrawn` | herhangi | ❌ Gizli (artık geçerli değil) |

Gizli bir belgenin bölümleri istendiğinde, var olmayan bir belgeyle **birebir aynı** `404`
yanıtı döner; böylece gizli belgelerin varlığı sızdırılmaz.

## Hata Yanıtları

Tüm hatalar ortak zarf biçimindedir ve `X-Request-ID` başlığıyla aynı `request_id` değerini
içerir:

```json
{"error": {"code": "not_found", "message": "Product not found.", "request_id": "b92f4f5f..."}}
```

| HTTP | `code` | Ne zaman |
|------|--------|----------|
| 404 | `not_found` | Kayıt yok veya herkese açık değil (`Medication not found.`, `Product not found.`, `Document not found.`) |
| 405 | `method_not_allowed` | `GET` dışındaki yöntemler |
| 422 | `validation_error` | Geçersiz UUID, `limit`/`offset` aralık dışı, `query` çok uzun, hatalı GTIN, geçersiz `document_type` |
| 413 | `request_too_large` | JSON istek gövdesi `REQUEST_MAX_BODY_KB` sınırını aşıyor (fotoğraf yüklemesinin kendi sınırı vardır: `image_too_large`) |
| 400 | `invalid_content_length` | Geçersiz `Content-Length` başlığı |
| 500 | `internal_error` | Beklenmeyen hata (ayrıntı istemciye gösterilmez) |
| 503 | `database_unavailable` | Veritabanına ulaşılamıyor veya sorgu iptal edildi; `Retry-After: 5` başlığı döner, sürücü mesajı gösterilmez |

Doğrulama hatası örneği (gönderilen değer yanıta yansıtılmaz):

```json
{
  "error": {
    "code": "validation_error",
    "message": "Request validation failed.",
    "request_id": "7b309cdf...",
    "details": [
      {"loc": ["path", "gtin"], "msg": "Value error, GTIN check digit is invalid.", "type": "value_error"}
    ]
  }
}
```

## Uygulama Ayrıntıları

| Konu | Uygulama |
|------|----------|
| Katmanlar | `routes/*` (HTTP) → `MedicationCatalog` servisi (görünürlük politikası) → repository (SQLAlchemy) |
| Oturumlar | `get_read_only_db` bağımlılığı: istek başına oturum, PostgreSQL'de `SET TRANSACTION READ ONLY`, her durumda kapatılır (havuza iade) |
| Test edilebilirlik | `app.dependency_overrides[get_read_only_db]` ile oturum değiştirilebilir |
| Yanıtlar | Açık Pydantic yanıt şemaları (`app/schemas/catalog.py`); ORM nesneleri doğrudan döndürülmez |
| SQL güvenliği | Kullanıcı girdisi yalnızca bağlı parametre olarak gönderilir; `LIKE` joker karakterleri kaçışlanır |
| Loglama | Erişim loglarında yalnızca yol yazılır; arama terimi (query string) loglanmaz |
| Sorgu sayısı | İstek başına sabit: arama 3, ilaç ayrıntısı 5, ürün/GTIN ayrıntısı 6, belge listesi 3, bölümler 3 SQL ifadesi (salt okunur işlem bildirimi dahil); sonuç veya varyant sayısıyla artmaz |

**İndeksler:** Bu kilometre taşında yeni migrasyon eklenmedi. Ayrıntı ve ilişki sorguları
mevcut birincil anahtar, benzersiz kısıt ve yabancı anahtar indekslerini kullanır. Kısmi
arama (`LIKE '%terim%'`) B-tree indeksi kullanamaz; mevcut ölçekte (binlerce marka) sıralı
tarama yeterlidir. Veri hacmi arttığında `pg_trgm` GIN indeksi ayrı bir migrasyonla
eklenebilir.

## Yerel Test

```bash
docker compose up -d db
cd backend
# macOS/Linux
TEST_DATABASE_URL=postgresql+psycopg://medilens:change_me@127.0.0.1:5432/medilens pytest
# Windows PowerShell
$env:TEST_DATABASE_URL="postgresql+psycopg://medilens:change_me@127.0.0.1:5432/medilens"; pytest
```

API testleri, kurgusal kayıtlarla bir kez doldurulup kaydedilen **geçici bir PostgreSQL
veritabanında** (`medilens_test_api_*`) gerçek bağımlılıklarla çalışır ve sonunda bu
veritabanı silinir. Geliştirme veritabanı boş olduğu için yerel API'ye yapılan aramalar
şu anda boş sonuç döndürür.
