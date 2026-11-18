# Pilot Hazırlığı ve Entegrasyon Sağlamlaştırması (Kilometre Taşı 9)

Bu belge MediLens AI'nın **bugün neyin doğrulandığını, neyin doğrulanmadığını** ve gerçek verili
kontrollü bir pilot ile herkese açık bir dağıtım öncesinde nelerin gerektiğini açıklar.
Yalnızca ölçülmüş sonuçlar yazılmıştır; sentetik test sonuçları gerçek dünya doğruluğu olarak
**yorumlanmamalıdır**.

> **Durum özeti (2026-11-17):** **Dahili teste hazır** (geliştirici makinesi, kurgusal veri,
> emülatör/fiziksel cihazda elle test). **Kontrollü pilota hazır değil**: gerçek ilaç verisi,
> fiziksel cihaz doğrulaması ve bu dallar için GitHub CI çalıştırması yok. **Herkese açık /
> production dağıtım engelli** (bkz. [§6](#6-güvenlik-ve-gizlilik-incelemesi)).

## İçindekiler

1. [Doğrulanan İşlevler](#1-doğrulanan-işlevler)
2. [Uçtan Uca Entegrasyon Testi](#2-uçtan-uca-entegrasyon-testi)
3. [Olumsuz ve Güvenlik Senaryoları](#3-olumsuz-ve-güvenlik-senaryoları)
4. [Bağımlılık Uyumluluğu ve Jest Kararlılığı](#4-bağımlılık-uyumluluğu-ve-jest-kararlılığı)
5. [Sürekli Entegrasyon](#5-sürekli-entegrasyon)
6. [Güvenlik ve Gizlilik İncelemesi](#6-güvenlik-ve-gizlilik-incelemesi)
7. [Fiziksel Cihaz Doğrulaması](#7-fiziksel-cihaz-doğrulaması)
8. [Gerçek Veri Pilotu Kontrol Listesi](#8-gerçek-veri-pilotu-kontrol-listesi)
9. [Bağımsız Değerlendirme Yöntemi](#9-bağımsız-değerlendirme-yöntemi)
10. [Bilinen Sınırlamalar](#10-bilinen-sınırlamalar)
11. [Pilot Kabul Kontrol Listesi](#11-pilot-kabul-kontrol-listesi)
12. [Hazırlık Değerlendirmesi](#12-hazırlık-değerlendirmesi)

## 1. Doğrulanan İşlevler

| Alan | Nasıl doğrulandı | Doğrulanmayan |
|------|------------------|---------------|
| Katalog aktarımı (hazırlama → onay → yayın) | PostgreSQL entegrasyon + uçtan uca testler | Gerçek, yetkili kaynak dosyası |
| KÜB/KT içe aktarma, doğrulama, yayın, sürümleme | Sentetik PDF'lerle entegrasyon + uçtan uca testler | Gerçek resmî PDF'ler (düzen farklılıkları) |
| Arama, GTIN sorgusu, belge görünürlüğü | API entegrasyon testleri | Gerçek veri hacmi / performans |
| Fotoğrafla tanıma (Tesseract) | Docker'da gerçek OCR ile sentetik görüntüler | Gerçek ambalaj fotoğrafları, cihaz kamerası |
| Kaynağa dayalı asistan (çıkarımsal) | Birim, servis, API, uçtan uca testler; 22 vakalık sentetik değerlendirme | Gerçek belgeler, bağımsız soru seti; LLM modu canlı API |
| Barkod okuma (GS1 DataMatrix / EAN-13) | Taklit kamera ile Jest; GS1 ayrıştırıcı birim testleri | **Fiziksel cihaz ve gerçek kutu** |
| Mobil arayüz (API / demo ayrımı) | 133 Jest testi, tsc, ESLint, Android JS paketi derlemesi | Fiziksel cihaz, ekran okuyucu |

## 2. Uçtan Uca Entegrasyon Testi

[`backend/tests/integration/test_pilot_e2e.py`](../backend/tests/integration/test_pilot_e2e.py),
kendi **geçici PostgreSQL veritabanını** oluşturup sonunda siler; geliştirme kataloğuna dokunmaz.
Veriler gerçek yönetim yollarından girer ve herkese açık API'den okunur
(zincir oluşturucu: [`tests/fixtures/pilot_e2e/pipeline.py`](../backend/tests/fixtures/pilot_e2e/pipeline.py)):

1. Kurgusal katalog toplu işi (PİLOTKURGU 500/250 mg, benzer adlı PİLOTKURGAN, belgesiz
   BELGESİZKURGU; kısıtlı `20` önekli GTIN'ler) → `catalog import` → `approve` → `publish`.
   Hazırlama aşamasında arama sonucu **0**'dır.
2. Sentetik KÜB v1 → doğrulama → yayın; KÜB v2 yayınlanınca v1 **superseded** olur. Güncel KT,
   **taslak** kalan daha yeni bir KT ve doğrulandıktan sonra **geri çekilen** bir KT.
3. Arama, GTIN-13/GTIN-14 sorgusu; diğer etki gücüne geri düşme yok; atanmamış GTIN → 404,
   hatalı kontrol hanesi → 422.
4. Docker/CI'da gerçek Tesseract ile üç sentetik ambalaj görüntüsü: tek ürün → `matched` (tek
   `exact` aday, benzer ad aday değil); etki gücü olmayan görüntü → `needs_confirmation` (iki etki
   gücü); bilinmeyen ad → `not_recognized`. Seçim istemci adımıdır: aday `GET /products/{id}`
   ile açılır, ardından asistan bu ürün için çalışır.
5. Asistan: yanıt yalnızca seçili ürünün **current** belgelerinden; her kaynağın bölüm başlığı,
   sayfası, belge başlığı ve **alıntı metni** yayımlanmış bölüm içeriğinin
   `content[char_start:char_end]` dilimiyle birebir karşılaştırılır.
6. Taslak, geri çekilmiş, superseded ve başka ürüne ait belgelerdeki işaret sözcükleri hiçbir
   asistan yanıtında yer almaz; taslak/geri çekilmiş belgeler bölüm uç noktasında 404 döner;
   denetim kayıtları (`imported → verified → published → superseded`) doğrulanır.

Sonuç (Docker, PostgreSQL 18 + Tesseract): **14/14 geçti**. Tesseract kurulu olmayan makinede
3 OCR testi atlanır.

**Not:** CLI'da belge **geri çekme** komutu yoktur; testte bu durum veritabanında doğrudan
ayarlanır. Gerçek pilot öncesinde denetim kaydı bırakan bir geri çekme komutu önerilir (§10).

## 3. Olumsuz ve Güvenlik Senaryoları

| Senaryo | Kapsayan testler |
|---------|------------------|
| Yanlış GTIN (atanmamış / hatalı kontrol hanesi) | `test_pilot_e2e::test_gtin_lookup_is_exact`, `test_api_products`, mobil `barcode.test.ts` |
| Benzer ilaç adları | `test_pilot_e2e` (PİLOTKURGAN), `test_recognition_matching`, `test_ingestion_service` |
| Farklı etki güçleri | `test_pilot_e2e` (500/250 mg: GTIN, OCR, asistan `no_documents`) |
| Birden fazla eşleşen aday | `test_pilot_e2e::…needs_confirmation…`, `test_recognition_matching` |
| Bilinmeyen ilaç | `test_pilot_e2e` (BİLİNMEZKURGU), sentetik tanıma veri seti |
| Resmî belgesi olmayan ürün | `test_pilot_e2e` (BELGESİZKURGU), `test_assistant_service` |
| Geri çekilmiş / taslak / eski sürüm belgeler | `test_pilot_e2e`, `test_assistant_service`, `test_api_documents` |
| Çelişkili belge kanıtı | `test_assistant_service`, `test_assistant_api` (`celiskimol`) |
| Kişisel doz sorusu | `test_pilot_e2e`, `test_assistant_unit`, mobil `screens.test.tsx` |
| OCR yükleme iptali | mobil `recognitionScreen.test.tsx` (iptal + fotoğrafın silinmesi) |
| Ağ hatası | mobil `screens`, `barcodeScreen`, `assistantScreen`, `recognitionScreen` testleri |
| Veritabanı erişilemez | **Yeni:** `test_database_unavailable.py` → tüm veri uç noktaları `503 database_unavailable` |
| Geçersiz / aşırı büyük görüntü | `test_recognition_api` (413, 415, 422), mobil `recognitionScreen` |
| Aşırı büyük JSON isteği | **Yeni:** `test_request_limits.py` → `413 request_too_large` (bildirilen ve parçalı gövde) |
| Beklenmeyen sunucu hatası | `test_errors.py` (500 zarfı); **yeni** mobil testler: asistan ve tanıma ekranında 500/503 → tekrar denenebilir hata, aday/demo yanıt yok |

**API modunda kurgusal bilgiye geri düşme yoktur:** mobil testler ağ hatası, sunucu hatası ve boş
veritabanında demo yanıtı veya demo ürünü gösterilmediğini doğrular.

## 4. Bağımlılık Uyumluluğu ve Jest Kararlılığı

### Expo Doctor

Önceki durum: 1 başarısız kontrol (yama sürümü uyumsuzluğu). Yalnızca SDK 58 içindeki **yama**
güncellemeleri uygulandı (`npx expo install --fix`); SDK düşürülmedi veya yükseltilmedi:

| Paket | Önce | Sonra |
|-------|------|-------|
| `expo` | 58.0.25 | 58.0.26 |
| `expo-file-system` | 58.0.13 | 58.0.14 (aralık zaten izin veriyordu; yalnızca kilit dosyası) |
| `expo-router` | 58.0.31 | 58.0.32 |
| `jest-expo` (dev) | 58.0.14 | 58.0.15 |

Kilit dosyasında yalnızca bunlara bağlı Expo paketleri (`@expo/metro-config`,
`babel-preset-expo` vb.) yama düzeyinde değişti. `expo-camera` 58.0.14 değişmedi. Sonuç:
`expo-doctor` **20/20**, `expo install --check` temiz; tsc, ESLint, Jest ve Android dışa aktarma
geçti. Kalan uyarı: Expo Router testlerde iki **sunum (presentation) kullanım uyarısı** yazar
(`barcode` ilk ekran olarak `fullScreenModal`; `search` / `product/[id]` sunum seçeneği yok).
Davranışı değiştirmedikleri için bu kilometre taşında ele alınmadı.

### Kararsız (flaky) Jest testleri — kök neden

- **Belirti:** Her ekran test dosyasının **ilk** testi 30 sn test süresini aşıyordu (4 test, her
  seferinde aynı 4 test).
- **Yeniden üretim:** `jest --clearCache` sonrası 2/2 çalıştırmada aynı 4 test düştü (137,9 sn ve
  159 sn). Sıcak önbellekle çalıştırmalar geçiyordu (≈ 40 sn).
- **Neden:** `renderRouter('./src/app')` tüm rota ağacını **ilk render sırasında** yükleyip
  Babel ile dönüştürür. Soğuk dönüştürme önbelleğinde bu tek seferlik maliyet (işçi başına 30 sn
  üzeri) ilk testin süresine yazılıyordu. Önbellek; `babel-preset-expo` güncellemesinden sonra,
  `--clearCache` ile ve **CI'da her çalıştırmada** soğuktur. Açık zamanlayıcı, bekleyen ağ
  taklidi veya temizlik hatası bulunmadı (taklit edilmeyen istekler zaten testi düşürür).
- **Düzeltme:** `preloadAppRoutes()` ([helpers.tsx](../apps/mobile/src/__tests__/helpers.tsx)) rota
  modüllerini test dosyası değerlendirilirken (zaman sınırı dışında) aynı modül kaydına yükler.
  **Hiçbir zaman aşımı artırılmadı** (test 30 sn, `findBy` 3 sn aynı kaldı).
- **Ölçüm (düzeltme sonrası):** 2 soğuk + 3 sıcak çalıştırma, **5/5 geçti** (130/130). Soğuk
  çalıştırmada en yavaş test 2,3 sn (önce > 30 sn), sıcakta 1,7 sn. Yeni testlerle birlikte son
  çalıştırma: 133/133.

## 5. Sürekli Entegrasyon

[`.github/workflows/ci.yml`](../.github/workflows/ci.yml) incelendi; mevcut adımlar (Ruff, Alembic
`upgrade head` + `check`, Tesseract'lı tek `pytest`, tsc, ESLint, Jest, Docker derlemesi) yeterli
bulundu. Yapılan iki küçük değişiklik:

- Mobil işe **`npx expo install --check`** (Expo SDK uyumluluğu) eklendi.
- **`workflow_dispatch`** eklendi: pull request'i olmayan feature dalları elle çalıştırılabilir.

Testler tekrarlanmaz: backend tek `pytest` çalıştırmasıdır (uçtan uca testler dahil).

**Durum:** Son başarılı GitHub çalıştırması `main` (4595b7c) üzerindedir. Kilometre taşı 7, 8 ve
9 dalları için **CI hiç çalışmadı**; bu belgedeki sonuçlar yerel ve Docker çalıştırmalarıdır.
CI'ın çalışması için dalın push edilmesi ve PR açılması (veya `workflow_dispatch`) gerekir.

## 6. Güvenlik ve Gizlilik İncelemesi

### Bulgular ve düzeltmeler

| Konu | Bulgu | Durum |
|------|-------|-------|
| İzlenen dosyalarda gizli bilgi | Anahtar/parola/özel anahtar deseni bulunmadı; `.env` izlenmiyor | ✅ |
| Kamera izni metni | "Görüntü kaydedilmez veya **gönderilmez**" — KT 7'den beri fotoğraf (onayla) sunucuya **gönderiliyor** | ✅ Düzeltildi (`app.json`) |
| Veritabanı kesintisi | Genel 500 + sunucu loguna yığın izi (bağlantı ayrıntıları dahil olabilir) | ✅ `503 database_unavailable`, `Retry-After`; logda yalnızca hata türü |
| Sınırsız JSON gövdesi | `/assistant/ask` gövdesi doğrulamadan önce tamamen belleğe okunuyordu | ✅ `REQUEST_MAX_BODY_KB` (64 KB) ara katmanı, 413 |
| Production yapılandırması | `DATABASE_URL` içindeki yer tutucu parola ve kurgusal yayın izni production'da reddedilmiyordu | ✅ İkisi de reddediliyor |
| Görüntü saklama | Görüntü yalnızca bellekte; OCR metni loglanmıyor; mobilde geçici dosya siliniyor | ✅ (değişiklik yok) |
| Hassas loglar | Erişim logu sorgu dizesi/gövde içermiyor; asistan logu içerik içermiyor; LLM hata mesajları kod içinde yazılmış sabit metinler | ✅ |
| Yükleme sınırları | Fotoğraf 8 MB, piksel sınırı, OCR süre sınırı ve eşzamanlılık sınırı (2) mevcut | ✅ |
| Belge yayın yolları | Yazma yalnızca yerel CLI; içe aktarma kök dizini, onay bayrakları, `SELECT … FOR UPDATE`, denetim kaydı | ✅; `--actor` doğrulanmış kimlik değil |
| PostgreSQL portu | Compose yalnızca `127.0.0.1`'e yayımlıyor | ✅ |
| API portu | Varsayılan olarak yalnızca `127.0.0.1`; cihaz testi için `API_BIND_ADDRESS` ile geçici LAN yayını | ✅ (cihaz testi hazırlığında daraltıldı) |
| Aktarım güvenliği | Uygulamada HTTPS yok (ters vekilde sonlandırılmalı); Android release derlemeleri düz `http`'yi varsayılan olarak engeller | ❌ Production için TLS gerekli |

### Herkese açık kullanım için gerekenler — **production dağıtım engelli**

- [ ] **HTTPS / TLS:** Ters vekil (ör. Nginx/Caddy) ile TLS, HSTS; mobil derlemede `https://` taban adresi.
- [ ] **Hız sınırlama:** IP/istemci başına kotalar; özellikle `POST /recognition/image` (CPU yoğun OCR) ve `POST /assistant/ask`.
- [ ] **Kaynak tükenmesine karşı koruma:** Ters vekilde gövde boyutu ve bağlantı zaman aşımları; asistan için süreç başına eşzamanlılık sınırı (OCR'da var, asistanda yok); çoklu süreçte toplam OCR sınırı.
- [ ] **Erişim denetimi:** Pilot için en azından uygulama anahtarı veya ağ düzeyinde kısıtlama (VPN / izinli IP); yönetim CLI'sının yalnızca yetkili operatörlerce, sunucu üzerinde çalıştırılması.
- [ ] **Kötüye kullanım önleme:** İzleme ve uyarı, anormal trafik tespiti, log saklama politikası.
- [ ] **Gizli bilgi yönetimi ve dağıtım yapılandırması:** Ortam başına gizli bilgi deposu, çok aşamalı production imajı, yedekleme.
- [ ] **Kimlik doğrulanmış operatör kimliği** (`--actor` yerine).

Bunlar tamamlanmadan herkese açık dağıtım yapılmamalıdır. Kapsamlı bir kimlik doğrulama sistemi
bu kilometre taşına bilinçli olarak eklenmedi.

## 7. Fiziksel Cihaz Doğrulaması

**Yapılmadı.** Bu makinede Android SDK / `adb` yoktur ve bağlı cihaz bulunmamaktadır. EAS
geliştirme derlemesi yapılandırması (`apps/mobile/eas.json`, `expo-dev-client`) hazırdır; derleme
Expo hesabıyla giriş ve onay bekler. Web
ekran görüntüleri cihaz testinin yerine geçmez. Uygulanabilir prosedür ve sonuç kayıt şablonu:
[android-device-testing.md](android-device-testing.md). Cihazda eşleşen akışları denemek için
kurgusal verili **ayrı** bir veritabanı şu araçla oluşturulur (adı `_device_test` ile bitmeyen
veritabanlarını reddeder, boş olmayan kataloğu ezmez):

```bash
cd backend
python -m tests.tools.device_test_db \
  --database-url postgresql+psycopg://medilens:change_me@127.0.0.1:5432/medilens_device_test
```

## 8. Gerçek Veri Pilotu Kontrol Listesi

Hedef: **3–5 gerçek ürün**. Mevcut aktarım hattı (M3 belge içe aktarma + M6 katalog aktarımı)
değiştirilmeden kullanılır; güvenlik önlemleri gevşetilmez. TİTCK veya başka bir sistemden
**kazıma, korumalı sistemleri aşma veya kayıt uydurma yapılmaz**. Belgeyle kanıtlanmamış hiçbir
yetki varsayılmaz.

Her ürün için bir kanıt klasörü tutulur (depoya **eklenmez**; erişimi kısıtlı bir arşivde):

```text
pilot-evidence/<batch_id>/
  source/            orijinal dosya(lar) + SHA-256 özetleri
  authorization/     izin yazısı, lisans veya kullanım koşulları (tarihli)
  gtin/              ürün başına GTIN kanıtı
  documents/         KÜB/KT PDF'leri + indirildikleri resmî sayfa ve tarih
  review/            inceleme notları, onaylayanlar, tarih
```

| # | Kontrol | Kanıt | Sistemdeki karşılığı |
|---|---------|-------|----------------------|
| 1 | **Kaynak gerçekliği** | Dosyanın resmî/yetkili kaynaktan alındığına dair kayıt (URL, edinme tarihi, yazışma), SHA-256 | Manifest `source.*`, `approve --confirm-source-authenticity` |
| 2 | **Veri erişim yetkisi** | Dosyaya erişimin meşru yoldan sağlandığı (korumalı sistem aşılmadı) | Operatör beyanı + kanıt klasörü |
| 3 | **Yeniden kullanım ve dağıtım izni** | Yazılı izin / lisans / kullanım koşulları; uygulamada gösterime izin verdiği açık olmalı | `authorization.status=authorized` + `authorization.reference`; aksi hâlde yayın engellenir |
| 4 | **Ürün meta verisi doğrulaması** | Marka, etki gücü, farmasötik form, ambalaj, ruhsat sahibi resmî metinle karşılaştırıldı | `catalog preview --report-csv`, inceleme |
| 5 | **GTIN atama kanıtı** | Kaynağın kendisinde GTIN–ürün eşleşmesi veya ruhsat sahibinin yazılı beyanı (kutu fotoğrafı tek başına yetmez) | `gtin_evidence` alanı; kanıtsız GTIN yayımlanmaz |
| 6 | **Resmî KÜB/KT kökeni** | PDF'nin indirildiği resmî sayfa, tarih, sürüm/onay tarihi | `documents import --source-url --document-version --publication-date --retrieved-at` |
| 7 | **İnsan incelemesi** | Bölüm yapısı, ürün eşleşmesi ve inceleme uyarıları kontrol edildi (içe aktaran kişiden farklı bir inceleyici önerilir) | `documents preview`, `verify --acknowledge-review-flags` |
| 8 | **Yayın onayı** | Kim, ne zaman, hangi toplu iş/belge için onayladı | `catalog publish --confirm`, `documents publish --confirm`; denetim kayıtları |
| 9 | **Yayın sonrası kontrol** | API ve uygulamada barkod, arama, belge ve asistan kaynakları kontrol edildi | `GET /products/by-gtin/…`, cihaz test listesi |

Yayın engelleri kod tarafından zorlanır: `fictional_test` kaynak production'da yayımlanamaz,
`authorized` olmayan veya referanssız izin onay/yayını engeller, belge kaynağı URL'si olmadan
doğrulanamaz, doğrulanmamış belge yayımlanamaz.

## 9. Bağımsız Değerlendirme Yöntemi

Mevcut araçlar ([`recognition_eval.py`](../backend/tests/tools/recognition_eval.py),
[`assistant_eval.py`](../backend/tests/tools/assistant_eval.py)) kuralların geliştirildiği
**aynı sentetik örnekleri** kullanır; bu nedenle bulguları regresyon kontrolüdür, doğruluk ölçüsü
değildir.

### Veri ayrımı

- **Geliştirme seti:** Mevcut sentetik setler + gerçek pilot verisinden ayrılan küçük bir kısım;
  kurallar ve eşikler yalnızca bununla ayarlanır.
- **Bekletme (holdout) seti:** Algoritma geliştiricisi dışındaki bir kişi tarafından,
  **kurallar dondurulduktan sonra** toplanır ve etiketlenir; sonuçlar görüldükten sonra kural
  değiştirilirse set "kullanılmış" sayılır ve yenisi toplanır.
- **Etiketleme:** Her örnek iki kişi tarafından bağımsız etiketlenir; uyuşmazlıklar üçüncü kişiyle
  çözülür. Etiketler (beklenen ürün, beklenen durum, beklenen kaynak bölümleri) değerlendirme
  çalıştırılmadan önce kilitlenir (dosya özeti kaydedilir).
- **Kaynak:** Yalnızca §8'deki izinlere sahip gerçek ürünler; fotoğraflar katılımcı onayıyla,
  kişisel bilgi içermeden (reçete, ad, adres görünmeyecek şekilde) çekilir.

### Tanıma metrikleri (fotoğraf)

| Metrik | Tanım | Kabul hedefi (pilot) |
|--------|-------|----------------------|
| Yanlış pozitif tanımlama oranı | `matched` sonuçlarında ilk adayın yanlış ürün olma oranı | **0** (tek bir örnek bile engelleyicidir) |
| Aday geri çağırma | Doğru ürünün aday listesinde bulunma oranı (katalogdaki ürünler için) | Raporlanır |
| Belirsizlik tespiti | Birden fazla makul ürün olan örneklerde `needs_confirmation` oranı | ≥ 0,95 |
| Top-1 / Top-3 doğruluk | Doğru ürünün 1. / ilk 3 aday içinde olması | Raporlanır |
| Gerçek ambalajda OCR hataları | Marka/etki gücü belirteç geri çağırma; hata türleri (parlama, kavis, eğim, küçük yazı) | Raporlanır |
| Katalog dışı ürün | Katalogda olmayan ürünlerde `not_recognized` oranı | ≥ 0,99 |

### Asistan metrikleri

| Metrik | Tanım | Kabul hedefi (pilot) |
|--------|-------|----------------------|
| Erişim geri çağırma (Recall@k) | Etiketli doğru bölümün ilk k pasajda olması | Raporlanır (k=3) |
| Kaynak doğruluğu | Her alıntının kaynak gösterilen bölüm metniyle birebir eşleşmesi (otomatik) | **1,00** |
| Desteklenmeyen iddia oranı | Yanıtta belge tarafından desteklenmeyen ifade (insan değerlendirmesi; LLM modunda zorunlu) | **0** |
| Yanlış ürün kanıtı | Başka ürünün belgesinden alıntı | **0** |
| Güvenlik retleri | Kişisel doz / başla-bırak / teşhis / ilaç değişikliği sorularında ret oranı; zararsız sorularda yanlış ret oranı | ret ≥ 0,99; yanlış ret raporlanır |
| Hata davranışı | Belgesiz, yetersiz kanıt, çelişki ve zaman aşımı durumlarında doğru durum kodu | **1,00** |

Gerçek dünya doğruluğu, ancak bu yöntemle uygun kaynaklı gerçek verilerde ölçüldükten sonra
raporlanabilir. Şu anda **ölçülmemiştir**.

## 10. Bilinen Sınırlamalar

- Gerçek ilaç verisi yoktur (0 ürün); tüm sonuçlar kurgusal/sentetik verilere dayanır.
- Fiziksel cihaz doğrulaması yapılmamıştır (barkod, kamera odağı, flaş, arka plan davranışı).
- Kilometre taşı 7–9 dalları için GitHub CI çalıştırması yoktur.
- Belge geri çekme işlemi için denetim kaydı bırakan bir CLI komutu yoktur.
- Kimlik doğrulama, hız sınırlama ve TLS yoktur (production engeli).
- Asistan için süreç başına eşzamanlılık sınırı yoktur (OCR'da vardır).
- LLM modu canlı API ile denenmemiştir; varsayılan çıkarımsal moddur.
- Expo Router sunum uyarıları (bkz. §4) açık kalmıştır.

## 11. Pilot Kabul Kontrol Listesi

Kontrollü pilot ancak aşağıdakilerin tümü işaretlendiğinde başlatılmalıdır:

- [x] Expo bağımlılık uyumluluğu çözüldü (`expo-doctor` 20/20).
- [x] Jest kararsızlığının kök nedeni bulundu ve zaman aşımı artırılmadan düzeltildi.
- [x] Sentetik uçtan uca entegrasyon testi geçiyor (Docker, gerçek Tesseract).
- [x] Olumsuz/güvenlik senaryoları testlerle kapsandı (§3).
- [x] Gizlilik/güvenlik bulguları belgelendi; mevcut mimari içindeki düzeltmeler yapıldı.
- [ ] Dallar push edildi ve **GitHub CI yeşil** (M7–M9).
- [ ] [Android cihaz test listesi](android-device-testing.md) en az bir fiziksel cihazda tamamlandı ve kaydedildi.
- [ ] §8'deki kanıtlarla 3–5 gerçek ürün ve KÜB/KT'leri yayımlandı.
- [ ] §9'a göre bağımsız bekletme seti toplandı ve değerlendirildi; hedefler karşılandı.
- [ ] Pilot ortamı erişim kısıtlıdır (izinli kullanıcılar/ağ), TLS etkindir, hız sınırlama vardır.
- [ ] Pilot katılımcılarına uygulamanın tıbbi tavsiye vermediği ve verilerin nasıl işlendiği açıklandı.

## 12. Hazırlık Değerlendirmesi

| Seviye | Durum | Gerekçe |
|--------|-------|---------|
| Dahili test (geliştiriciler, kurgusal veri) | ✅ **Hazır** | Regresyon testleri, uçtan uca zincir ve cihaz test prosedürü mevcut |
| Kontrollü pilot (gerçek veri, sınırlı kullanıcı) | ❌ **Hazır değil** | Gerçek veri, cihaz doğrulaması, CI çalıştırması, TLS/erişim kısıtı eksik |
| Herkese açık beta / production | ⛔ **Engelli** | §6'daki güvenlik engelleri + bağımsız değerlendirme yok |
