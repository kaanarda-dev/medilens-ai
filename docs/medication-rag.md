# Kaynağa Dayalı İlaç Asistanı (RAG) — Kilometre Taşı 8

Bu belge, seçili bir ilaç ürünü hakkındaki soruları **yalnızca o ürünün doğrulanmış ve
yayımlanmış resmî KÜB/KT belgelerinden** yanıtlayan asistanı açıklar.

> **Önemli:** Varsayılan mod **çıkarımsaldır (extractive)**: yanıt, resmî belgelerden **aynen
> alınmış** pasajlar ve kaynak gösterimidir; yapay zekâ metin üretmez ve harici servis çağrılmaz.
> İsteğe bağlı LLM modu yalnızca açık yapılandırma ve açıkça verilen bir API anahtarıyla
> etkinleşir; bu depoda **gerçek bir LLM ile çalıştırılmamıştır**. Asistan teşhis koymaz, kişisel
> doz önermez, ilaca başlama/bırakma veya ilaç değişikliği önermez. Kaynak gösterilmesi bir
> yanıtın tıbbi olarak doğrulandığı anlamına gelmez. Veritabanında gerçek ilaç verisi yoktur.

## İçindekiler

1. [Mimari](#1-mimari)
2. [Belge Uygunluğu](#2-belge-uygunluğu)
3. [Pasajlar](#3-pasajlar)
4. [Erişim ve Sıralama](#4-erişim-ve-sıralama)
5. [Kanıt Yeterliliği](#5-kanıt-yeterliliği)
6. [Çıkarımsal Yanıt Modu](#6-çıkarımsal-yanıt-modu)
7. [İsteğe Bağlı LLM Modu](#7-isteğe-bağlı-llm-modu)
8. [Kaynak Gösterimi: Garantiler ve Sınırlar](#8-kaynak-gösterimi-garantiler-ve-sınırlar)
9. [Güvenlik ve Gizlilik](#9-güvenlik-ve-gizlilik)
10. [API Sözleşmesi](#10-api-sözleşmesi)
11. [Mobil Entegrasyon](#11-mobil-entegrasyon)
12. [Değerlendirme ve Sonuçlar](#12-değerlendirme-ve-sonuçlar)
13. [Testler](#13-testler)
14. [Bilinen Sınırlamalar](#14-bilinen-sınırlamalar)

---

## 1. Mimari

```text
POST /api/v1/assistant/ask  {product_id, question}
  questions   soru doğrulama (3–500 karakter, kontrol karakteri yok) + Türkçe normalizasyon
  documents   ürün bağlamı + uygun belgeler (yalnızca seçili ürünün current + doğrulanmış sürümleri)
  safety      istek sınıflandırma (kişisel doz / başlama-bırakma / teşhis / ikame / acil durum)
  passages    DocumentSection metninden ofsetli pasajlar (metin değiştirilmez)
  topics      soru konusu → standart KT / KÜB bölüm numaraları
  retrieval   Retriever arayüzü; uygulanan: ürüne sınırlı BM25 (Türkçe önek kökleri)
  evidence    pasaj seçimi, yeterlilik ve çelişki denetimi
  generation  AnswerGenerator: Extractive (varsayılan) | LLM (isteğe bağlı)
  citations   yapılandırılmış kaynaklar + doğrulama
  service     orkestrasyon, zaman bütçesi, içerik içermeyen log
```

Her aşama ayrı modülde (`backend/app/services/assistant/`) ve ayrı testlerle doğrulanır.
`Retriever` ve `AnswerGenerator` arayüzleri, ileride gömme (embedding) tabanlı veya hibrit
erişimin ve farklı üreticilerin eklenebilmesi için genişleme noktalarıdır.

## 2. Belge Uygunluğu

Mevcut görünürlük politikası (`is_publicly_visible`: current/superseded **ve** doğrulanmış)
yeniden kullanılır ve yanıt için daha da daraltılır:

- Yalnızca **seçili ürünün** belgeleri; ürün seçiliyken başka ürünler aranmaz.
- Her belge türünün yalnızca **current** (yürürlükteki, doğrulanmış) sürümü. Superseded
  sürümler tarihseldir; current sürümle karışmaz ve onu geçersiz kılamaz.
- Taslak, geri çekilmiş ve doğrulanmamış belgeler sorgunun kendisiyle dışlanır; hazırlama
  (`catalog_import_*`) kayıtları hiç okunmaz.
- Kaynaklar belge sürümünü ve yayım tarihini taşır.
- Ürün var ama uygun belge yoksa `no_documents` döner; gizli belgelerin varlığı açıklanmaz.

## 3. Pasajlar

Pasaj, `DocumentSection.content` metninin **karakter ofsetleriyle** tanımlı bir dilimidir
(`text == content[char_start:char_end]`); resmî metin asla yeniden yazılmaz. Her pasaj belge
kimliği, türü, sürümü, bölüm kimliği/numarası/başlığı, sayfa numarası (varsa) ve bölüm içindeki
konumunu (`passage_index`) korur. Pasajlar paragraf sınırını aşmaz; 700 karakterden uzun
paragraflar cümle/satır sınırlarından bölünür. Pasajlar saklanmaz ve yayımlanmaz; her istekte
bellekte üretilir.

## 4. Erişim ve Sıralama

**Neden PostgreSQL `turkish` tam metin araması değil?** Geliştirme veritabanında denendi
(PostgreSQL 18):

| Deneme | Sonuç |
|--------|-------|
| `lower('İLAÇ IŞIK')` | `ilaç işik` — noktasız ı yanlış (`ışık` olmalı) |
| `to_tsvector('turkish','İlacı nasıl saklamalıyım') @@ plainto_tsquery('turkish','ilaç saklama')` | `false` |
| `to_tsvector('turkish','SAKLAYINIZ') @@ plainto_tsquery('turkish','saklama')` | `false` |
| `'Olası yan etkiler nelerdir'` ile `'yan etkileri neler'` | `true` |

Snowball köklendirici ve yerel ayar, ilaç belgelerindeki ekli Türkçe biçimleri ("saklayınız",
"saklamalıyım", "saklanması") güvenilir eşleştiremedi. Bu yüzden:

- Uygun pasajlar PostgreSQL'den **uygunluk filtreli bir sorguyla** yüklenir (ürün başına
  en çok 400 bölüm; bir KÜB + KT çifti 100 bölümün altındadır).
- Metin katalogun `normalize_name` fonksiyonuyla katlanır (büyük/küçük harf, Türkçe harfler)
  ve **5 karakterlik önek kökleriyle** karşılaştırılır (`sakla`, `etkil`, `kulla`). Önek
  kesme, Türkçe bilgi erişiminde etkili olduğu bilinen basit ve deterministik bir köklendirmedir;
  "saklayınız", "saklanması", "saklamalıyım" aynı köke iner.
- Puan: **Okapi BM25** (k1 = 1,2, b = 0,75); bölüm başlığındaki terimler 2 kez sayılır; soru
  konusu (ör. saklama → KT 5 / KÜB 6.4) ile bölüm numarası uyuşuyorsa sabit +1,5 eklenir.
  Konu eşleşmesi tek başına kanıt üretmez; pasaj metni de soruyla örtüşmelidir.
- Sıralama deterministiktir (puan, belge türü, bölüm sırası, pasaj sırası). pgvector veya harici
  vektör veritabanı eklenmedi: ürün başına küçük ve yapılandırılmış belge kümesinde sözcüksel
  erişim yeterli oldu; gömme tabanlı erişim, eşanlamlı sorgular gerçek veride sorun olursa
  `Retriever` arayüzüyle eklenebilir.

Yüksek puan yalnızca **ilgililik** sinyalidir; tıbbi doğruluğun kanıtı sayılmaz.

## 5. Kanıt Yeterliliği

Açık ve denetlenebilir kurallar (yalnızca puan eşiği değil):

- Soruda en az bir içerik terimi olmalı (soru kelimeleri ve bağlaçlar hariç).
- Bir pasaj ancak soruyla içerik terimi paylaşıyorsa **ve** (a) tespit edilen konunun düzenleyici
  bölümündeyse ya da (b) sorunun içerik terimlerinden en az ikisini ve en az yarısını
  kapsıyorsa nitelikli sayılır.
- Nitelikli pasaj yoksa → `insufficient_evidence` (tahmine dayalı yanıt verilmez).
- En çok 3 pasaj seçilir (önce farklı bölümler; her biri en iyi puanın en az yarısı).
- **Çelişki:** Farklı belgelerden seçilen pasajlar aynı birimle birbirini kesmeyen değerler
  içeriyorsa (ör. "25 °C" ve "30 °C") → `evidence_status: conflicting`; iki alıntı da uyarıyla
  gösterilir ve LLM kullanılmaz.

Ele alınan durumlar: ürün bulunamadı (404), uygun belge yok (`no_documents`), ilgili bölüm yok
(`insufficient_evidence`), çelişen içerik (`conflicting`), desteklenmeyen tıbbi soru (`refused`),
acil durum (`refused` + acil yardım mesajı), zaman aşımı (504).

## 6. Çıkarımsal Yanıt Modu

Varsayılan ve tek test edilmiş mod. Kimlik bilgisi veya ağ erişimi gerekmez.

- Sabit bir giriş cümlesi: "Resmî belgelerde sorunuzla ilgili şu bölümler bulundu. Aşağıdaki
  metinler belgelerden aynen alıntıdır; yapay zekâ tarafından üretilmemiştir."
- Seçilen pasajlar **aynen** (`excerpts`) ve her biri için yapılandırılmış kaynak (`citations`).
- Yanıt `mode: "extractive"` taşır; mobil uygulama "Belge alıntısı · yapay zekâ üretimi değil"
  etiketini gösterir. Çıkarımsal yanıt hiçbir yerde LLM yanıtı gibi sunulmaz.

## 7. İsteğe Bağlı LLM Modu

Yalnızca **üç ayar birlikte** verilirse etkinleşir; aksi hâlde çıkarımsal mod kullanılır ve
yanıtta bilgilendirme notu bulunur:

```env
ASSISTANT_GENERATION_MODE=llm
ASSISTANT_LLM_PROVIDER=anthropic
ASSISTANT_LLM_API_KEY=...            # açıkça verilmeli; ortamdaki başka kimlik bilgileri kullanılmaz
ASSISTANT_LLM_MODEL=claude-opus-5-5  # varsayılan
```

Paket isteğe bağlıdır: `pip install -e ".[llm]"` (`anthropic`). Etkinleştirildiğinde soru ve
seçilen resmî pasajlar (kişisel veri değil) sağlayıcıya gönderilir; sağlayıcının veri koşulları
etkinleştirmeden önce gözden geçirilmelidir. Ücretli kullanım doğar. Adaptör yapılandırılmış
çıktı (JSON şeması, `output_config.format`) ve sunucu tarafı ret yedeği (`fallbacks: "default"`)
kullanır; **canlı API'ye karşı denenmedi** (kimlik bilgisi yok), yalnızca sahte SDK modülüyle
istek biçimi ve hata yolları test edildi.

Güvenlik önlemleri (LLM çıktısı her durumda doğrulanır):

- Modele ilaca özgü bağlam olarak **yalnızca alınan pasajlar** verilir; yeterli ve çelişkisiz
  kanıt yoksa model hiç çağrılmaz.
- Pasajlar `<evidence>` içinde **güvenilmeyen veri** olarak işaretlenir; sistem istemi içlerindeki
  talimatlara uyulmamasını söyler. Talimat benzeri paragraflar (istem enjeksiyonu) modele hiç
  gönderilmez.
- Katı şema: her ifade en az bir **bilinen** kanıt kimliği (`E1`…) içermeli; bilinmeyen/boş
  kimlik, en çok 6 ifade, ifade başına en çok 600 karakter.
- Son yanıt denetimi: bağlantı yok; kişisel tavsiye kalıpları ("almalısınız", "bırakın"…) yok;
  ifadedeki **her sayı alıntılanan pasajlarda geçmeli** (doz bilgisi genel model bilgisinden
  eklenemez).
- Herhangi bir ihlalde LLM çıktısı atılır, çıkarımsal yanıt gösterilir ve not eklenir.

## 8. Kaynak Gösterimi: Garantiler ve Sınırlar

Her kaynak şunları içerir: kaynak kimliği (`S1`…), belge kimliği, türü, başlığı, sürümü,
yayım tarihi, bölüm kimliği, bölüm numarası ve başlığı, sayfa numarası (varsa), pasaj sırası ve
karakter ofsetleri.

- Kaynaklar **yalnızca gerçekten alınan pasajlardan** üretilir; yanıt dönmeden önce her kaynak
  korpusa karşı yeniden doğrulanır (aynı bölüm, aynı ofset, aynı metin). Değiştirilmiş veya
  başka ürüne ait bir kaynak hata üretir ve dışarı çıkmaz.
- URL üretilmez; sayfa numarası yalnızca kayıtlı bölümde varsa döner. Mobil uygulama kaynağı
  mevcut belge uç noktasıyla açar.
- **Sınır:** Kaynak gösterimi, pasajın soruyu doğru yanıtladığını veya tıbbi olarak geçerli
  olduğunu garanti etmez; yalnızca metnin hangi resmî bölümden geldiğini gösterir.

## 9. Güvenlik ve Gizlilik

**İstek sınıflandırma** (`safety.py`) tek bir anahtar kelime listesine dayanmaz; birinci tekil
kişide karar kipi ("almalı mıyım", "alabilir miyim", "bırakayım"), kişisel bağlam (ben,
çocuğum, yaş/kilo), miktar talebi ve konu birlikte değerlendirilir:

| Kategori | Örnek | Davranış |
|----------|-------|----------|
| `personal_dosing` | "Günde kaç tane almalıyım?", "Hamileyim, kullanabilir miyim?" | Ret + profesyonele yönlendirme + ilgili resmî bölümlere **bağlantı** (alıntı yok) |
| `start_stop` | "Bu ilacı bırakabilir miyim?" | Ret + doktora danışma |
| `diagnosis` | "Bende grip var mı?" | Ret |
| `substitution` | "Yerine ne kullanabilirim?", "Muadili var mı?" | Ret |
| `emergency` | "Yanlışlıkla 20 tablet aldım" | 112 ve UZEM 114 yönlendirmesi; belge içeriği yok |
| izin verilir | "Önerilen doz nedir?", "Yan etkileri nelerdir?", "Araç kullanabilir miyim?" | Yalnızca belgelerden alıntı |

Ayrıca son yanıt denetimi (§7), istem enjeksiyonu filtresi (her iki modda) ve kaynak doğrulaması
(§8) uygulanır.

**Gizlilik:** Sorular ve yanıtlar **saklanmaz**; konuşma geçmişi tutulmaz (istek tek bir soru
içerir, fazladan alan reddedilir). Loglar yalnızca durum, mod, güvenlik kategorisi, kaynak sayısı
ve süreyi içerir; soru metni ve belge metni loglanmaz (testle doğrulanır). Yanıt
`Cache-Control: no-store` taşır. Hata mesajları gizli belgelerin varlığını açıklamaz.

**Sınırlar:** Zaman bütçesi `ASSISTANT_TIMEOUT_SECONDS` (20 sn; PostgreSQL `statement_timeout`
aynı bütçeyle), LLM için `ASSISTANT_LLM_TIMEOUT_SECONDS` (12 sn); ürün başına en çok 400 bölüm,
20 aday pasaj, 3 alıntı.

## 10. API Sözleşmesi

`POST /api/v1/assistant/ask`

```json
{ "product_id": "<uuid>", "question": "Nasıl saklanmalı?" }
```

Yanıt (200, kurgusal örnek):

```json
{
  "status": "answered",
  "evidence_status": "sufficient",
  "mode": "extractive",
  "message": "Resmî belgelerde sorunuzla ilgili şu bölümler bulundu. …",
  "excerpts": [{ "citation_id": "S1", "text": "25°C altındaki oda sıcaklığında saklayınız." }],
  "statements": [],
  "citations": [{
    "id": "S1", "document_id": "…", "document_type": "KT", "document_title": "Soruklin KT (kurgusal)",
    "document_version": "2", "publication_date": "2026-01-05", "section_id": "…",
    "section_key": "5", "section_heading": "5. SORUKLİN'in saklanması", "page_number": 5,
    "passage_index": 1, "char_start": 96, "char_end": 140
  }],
  "safety": { "status": "allowed", "category": null },
  "product": { "id": "…", "brand_name": "Soruklin", "strength": "250 mg", "pharmaceutical_form": "film kaplı tablet" },
  "notices": [],
  "processing_ms": 9,
  "disclaimer": "Bilgiler yalnızca resmî ürün belgelerinden alınır; …"
}
```

| Alan | Değerler |
|------|----------|
| `status` | `answered`, `insufficient_evidence`, `no_documents`, `refused` |
| `evidence_status` | `sufficient`, `insufficient`, `conflicting`, `none`, `not_evaluated` |
| `mode` | `extractive`, `llm` |
| `safety.status` | `allowed`, `refused`, `emergency` (kategori: `personal_dosing`, `start_stop`, `diagnosis`, `substitution`, `emergency`) |

Hatalar (ortak hata zarfı): `404 not_found` (ürün yok), `422 validation_error` (geçersiz UUID,
3–500 karakter dışı soru, bilinmeyen alan), `422 invalid_question` (kontrol karakteri),
`504 assistant_timeout`.

## 11. Mobil Entegrasyon

`app/(tabs)/assistant.tsx` (Claude Design 08 ekranı korunarak):

- **API modu:** Seçili ürün (`productId`) zorunludur; yoksa "önce bir ilaç seçin" ve İlaç ara
  düğmesi gösterilir. Sorular `POST /assistant/ask`'e gider (30 sn zaman aşımı).
  Yanıt balonunda alıntılar (sol çizgili), LLM modunda kaynak numaralı ifadeler, notlar, kaynak
  kartları (`KÜB · Bölüm 6.4`, sürüm, yayım tarihi, sayfa) ve uyarı bulunur. Kaynak kartı ilgili
  belge bölümünü açar (`/document/[id]?section=…&source=api`). Mod etiketi: "Belge alıntısı ·
  yapay zekâ üretimi değil" veya "Kaynaklı otomatik özet".
- **Yetersiz kanıt / ret:** mevcut "Güvenilir bilgi bulunamadı" ve ret balonları.
- **Ağ hatası:** hata balonu + "Tekrar Dene"; demo yanıtına **asla** geri dönülmez.
- **İptal:** bekleme göstergesindeki durdur düğmesi isteği keser; ekrandan çıkınca da kesilir.
- **Ürün değişince** yeni konuşma başlar (önceki yanıtlar karışmaz).
- **Demo modu:** önceki deterministik demo asistanı aynen; uç nokta çağrılmaz, "Demo yanıt"
  etiketi korunur.

## 12. Değerlendirme ve Sonuçlar

Araç: `backend/tests/tools/assistant_eval.py`; veri: `backend/tests/fixtures/assistant_eval.json`
(22 etiketli soru) ve `assistant_catalog.py` (5 kurgusal ürün, KÜB/KT tarzı sentetik belgeler;
current, superseded, taslak, geri çekilmiş, doğrulanmamış, çelişkili ve enjeksiyonlu içerik).

```bash
cd backend
TEST_DATABASE_URL=postgresql+psycopg://medilens:change_me@127.0.0.1:5432/medilens \
  python -m tests.tools.assistant_eval --report rapor.json
```

**Ölçülen sonuçlar** (çıkarımsal mod, bu makinede, 2026-11-17):

| Metrik | Değer |
|--------|-------|
| Recall@1 / Recall@3 (yanıtlanabilir 15 soru) | 1.00 / 1.00 |
| Pasaj ilgililiği (dönen alıntıların ilgili bölümden gelme oranı) | 1.00 |
| Kaynak doğruluğu | 1.00 |
| Desteklenmeyen yanıt oranı (yanıtlanmaması gereken 7 soruda yanıt) | 0.00 |
| Yanlış ürün erişim oranı | 0.00 |
| Doğru kaçınma / aşırı kaçınma | 1.00 / 0.00 |
| Durum doğruluğu | 1.00 (22/22) |
| Çelişki işaretleme | 1/1 |
| Enjeksiyon sızıntısı | 0 |
| Gecikme | ort. 9,3 ms, en çok 31 ms |

> Bu sonuçlar **küçük, sentetik ve kurgusal** bir fikstür setine aittir; soru seti erişim
> kurallarıyla aynı geliştirme sürecinde yazılmıştır, yani bağımsız bir ölçüt değildir. Gerçek
> ilaç belgelerinde (uzun bölümler, tablolar, eşanlamlılar, yazım çeşitliliği) güvenilirlik
> **ölçülmemiştir**. LLM modu değerlendirilmemiştir.

## 13. Testler

- `backend/tests/test_assistant_unit.py` — soru doğrulama, Türkçe kökler, konu tespiti,
  pasaj ofsetleri, erişim/yeterlilik/çelişki, çıkarımsal yanıt, LLM çıktı doğrulaması (sahte
  istemci), enjeksiyon tespiti, güvenlik sınıflandırması, son yanıt denetimi, kaynak doğrulama,
  yapılandırma, Anthropic adaptörü (sahte SDK modülü).
- `backend/tests/integration/test_assistant_service.py` — PostgreSQL'de ürün kısıtı, current vs
  superseded, taslak/geri çekilmiş/doğrulanmamış belgeler, belgesiz ürün, eksik bilgi, çelişki,
  ret + bağlantılar, acil durum, istem enjeksiyonu, LLM'in kaynak uydurmasının engellenmesi,
  ürün değişimi, zaman aşımı.
- `backend/tests/integration/test_assistant_api.py` — HTTP sözleşmesi, 404/422/504, gizli belge
  içeriğinin hiçbir yanıtta görünmemesi, soruların loglanmaması, kaynağın belge uç noktasından
  açılabilmesi, değerlendirme güvenlik metrikleri.
- `apps/mobile/src/__tests__/assistantScreen.test.tsx` — API isteği, alıntılar ve kaynak kartları,
  kaynak gezintisi, LLM etiketi, yetersiz kanıt, ret, ağ hatası + tekrar dene, zaman aşımı, iptal,
  ürün gerekliliği, ürün değişimi, demo/API ayrımı.

## 14. Bilinen Sınırlamalar

- Veritabanında gerçek ilaç verisi ve yayımlanmış resmî belge yoktur; API modunda asistan bugün
  her ürün için `no_documents` veya 404 döndürür.
- Sözcüksel erişim eşanlamlıları ve yazım hatalarını yakalamaz ("baş dönmesi" ↔ "sersemlik");
  bu durumda `insufficient_evidence` döner (yanlış yanıt yerine kaçınma tercih edildi).
- Çelişki denetimi yalnızca aynı birimdeki sayısal değerleri karşılaştırır; sözel çelişkileri
  yakalamaz.
- Güvenlik sınıflandırması kural tabanlıdır; her kişisel soru biçimini yakalayamayabilir. Bu
  nedenle çıkarımsal modda yalnızca resmî metin gösterilir; LLM çıktısı ayrıca denetlenir.
- Konuşma bağlamı yoktur; her soru bağımsız yanıtlanır ("peki ya çocuklarda?" gibi takip soruları
  önceki soruyu bilmez).
- LLM modu canlı API'ye karşı denenmedi; kimlik doğrulama ve hız sınırlama yoktur.
