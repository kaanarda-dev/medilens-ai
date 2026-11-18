# MediLens AI — Mobil Ön Yüz (Kilometre Taşı 4)

Bu belge `apps/mobile` altındaki Expo (React Native + TypeScript + Expo Router) uygulamasının
mevcut durumunu açıklar.

> **Önemli:** Demo modundaki içerik her yerde "Demo" etiketiyle gösterilir. İlaç arama,
> ilaç/ürün ayrıntısı, resmi belge görüntüleme, **kaynağa dayalı asistan** (Kilometre Taşı 8,
> [medication-rag.md](medication-rag.md)),
> **gerçek kamera ile barkod okuma** (Kilometre Taşı 5, [barcode-scanning.md](barcode-scanning.md))
> ve **fotoğrafla tanıma** (Kilometre Taşı 7: OCR + katalog eşleştirmesi, kullanıcı onayı;
> [photo-recognition.md](photo-recognition.md)) gerçek MediLens API'si ile çalışır; demo modunda
> tanıma etiketli kurgusal senaryodur. Uygulama teşhis koymaz, tedavi veya doz önermez.

## 1. Tasarım Referansları

Arayüz, Claude Design ile hazırlanmış referanslardan uygulanmıştır:

| Dosya | İçerik | Kullanım |
|-------|--------|----------|
| `design/reference/MediLens AI-png.zip` | 18 PNG: 10 ekran (sonuç ekranının 3 varyantı dahil), 3 koyu tema ekranı, durumlar (hata/yükleme/onay), **Tasarım Sistemi**, **React Native Teslim Spesifikasyonu** | **Esas görsel referans** |
| `design/reference/MediLens AI.html` | Paketlenmiş tarayıcı prototipi (sıkıştırılmış betik paketi) | Yalnızca metin olarak incelendi; güvenilmeyen içerik olduğu için **çalıştırılmadı** ve içindeki bağımlılıklar kurulmadı |

Tasarım token'ları (renkler, tipografi, boşluk, köşe yarıçapı, hareket süreleri) Teslim
Spesifikasyonu'ndaki `theme.ts` bölümünden birebir aktarılmıştır (`src/theme/tokens.ts`).

Referanslarda eksik/okunamayan kısım: Teslim Spesifikasyonu PNG'sinin sağ sütunundaki
"Geri: iOS kaydırma hareketi + başlıktaki 44 px geri düğmesi; Android donanım…" cümlesi görselin
sağ kenarında kesiktir; Android geri davranışı Expo Router varsayılanı ile bırakılmıştır.

## 2. Ekranlar

| # | Ekran | Yol (Expo Router) | Veri |
|---|-------|-------------------|------|
| 01 | Karşılama | `/onboarding` (ilk açılışta) | — |
| 02 | Ana Sayfa | `/` (sekme) | — |
| 03 | Kamera Tarayıcı | `/scan` (sekme, tam ekran) | **Gerçek** kamera + galeri; önizleme `/scan/preview` (KT 7) |
| 04 | Tanıma Sürüyor | `/scan/analyzing` | API modunda **gerçek** yükleme + OCR (iptal edilebilir); demo modunda / parametresiz senaryo seçici |
| 05 | Tanıma Sonucu (eşleşme / onay gerekli / tanınamadı) | `/scan/result?session=…` (gerçek) · `/scan/result?status=matched\|needsConfirmation\|notFound` (demo) | Gerçek sonuçlar kullanıcı onayı ister; demo kurgusal (KT 7, [photo-recognition.md](photo-recognition.md)) |
| 06 | İlaç Bilgisi (ürün ayrıntısı) | `/product/[id]?source=api\|demo` | API veya Demo |
| — | İlaç (marka) ayrıntısı ve varyantlar | `/medication/[id]?source=api\|demo` | API veya Demo |
| — | Resmi belge bölümleri | `/document/[id]?source=…&section=…` | API veya Demo |
| 07 | Barkod Tarayıcı | `/barcode` (tam ekran modal) | **Gerçek** kamera (GS1 DataMatrix, EAN-13) + elle GTIN araması; etiketli demo eylemi (KT 5) |
| 08 | AI Asistan | `/assistant?productId=…&source=…` (sekme) | API modunda **gerçek** kaynaklı alıntılar (KT 8); demo modunda demo yanıtlar |
| 09 | İlaç Ara | `/search` | API veya Demo |
| 10 | Ayarlar | `/settings` | Yerel tercihler |
| — | Gizlilik / Tıbbi uyarı / Hakkında | `/info/[topic]` | Statik |

## 3. Navigasyon

- **Kök Stack** (`src/app/_layout.tsx`): sekme grubu + ikincil ekranlar; barkod ekranı tam
  ekran modal olarak açılır. "Hareketi azalt" açıkken geçişler sade solma (fade) olur.
- **Alt sekmeler** (`src/app/(tabs)/_layout.tsx`): tasarımdaki **Ana Sayfa · Tara · Asistan**
  çubuğu (`BottomTabBar`). Kamera sekmesinde çubuk gizlenir (tam ekran).
- **Geri:** Başlıklardaki 44 px geri düğmesi; geçmiş yoksa ana sayfaya döner (`goBackOr`).
- **Bağlam korunur:** Ürün ayrıntısındaki "Bu İlaç Hakkında Soru Sor" düğmesi asistanı
  `productId` ve `source` ile açar; asistan bağlam çipini gösterir, × ile kaldırılır.
- **Parametre doğrulama:** `id` değerleri UUID olmalıdır; `source` yalnızca `api`/`demo`,
  `status` yalnızca tanımlı tanıma durumları, `topic` yalnızca tanımlı konular olabilir.
  Geçersiz derin bağlantılarda "Geçersiz bağlantı" ekranı gösterilir; API'ye istek gitmez.

## 4. Tasarım Token Sistemi

`src/theme/tokens.ts`:

- **Renkler:** açık ve koyu tema ayrı paletlerdir (koyu tema bir ters çevirme değildir);
  `bg`, `text`, `border`, `accent`, `status` (success / warning / error: fg, bg, border),
  ayrıca ana sayfa kahraman kartı ve kamera ekranı yüzeyleri.
- **Tipografi:** Inter (`@expo-google-fonts/inter`) — display 30/36, h1 26/32, h2 20/26,
  title 17/22, body 16/24, bodySm 15/22, caption 13/18, overline 12/16. Tüm metinler sistem
  yazı boyutuyla büyür (`maxFontSizeMultiplier` 1,6).
- **Boşluk:** 4–48 (8 pt ızgara); ekran kenarı 20, kart içi 16.
- **Köşe:** 10 / 14 / 18 / 24 / sheet 28 / tam.
- **Dokunma hedefleri:** en az 44 pt; birincil düğmeler 52–56 pt.
- **Hareket:** 150 / 220 ms, tarama döngüsü 2,8 sn; "Hareketi azalt" (sistem ayarı veya
  uygulama ayarı) açıkken döngüler durur.
- **Yüksek kontrast:** ikincil metin birincil metin rengini, kenarlıklar güçlü kenarlık rengini
  kullanır (yalnızca mevcut token'lar).

Bileşenler (`src/components/`) yalnızca token kullanır; tema klasörü dışında sabit hex değer
yoktur. Başlıca bileşenler: `AppText`, `AppButton`, `IconButton`, `AppCard`, `AppHeader`,
`Screen`, `SearchInput`, `MedicationCard`, `MedicationDetailHeader`, `Chip`, `SourceReference`,
`WarningCard`, `RecognitionStatus`, `CameraOverlay`, `ChatBubble`, `InfoAccordion`,
`LoadingState` / `Skeleton` / `ProgressBar`, `StateView` / `EmptyState` / `ErrorState`,
`ConfirmDialog` (diyalog ve alt sayfa), `Segmented`, `SettingsRow`, `BottomTabBar`,
`DemoBadge` / `DemoBox`, `BrandMark` ve vektör illüstrasyonlar.

## 5. API Entegrasyonu

- **Tipler** (`src/api/types.ts`): backend'in OpenAPI şemasından (`/api/v1/openapi.json`,
  `app/schemas/catalog.py`) birebir alınmıştır.
- **Servis** (`src/api/medilensApi.ts`): mevcut HTTP istemcisi (`src/lib/http.ts`) ve ortam
  değişkeniyle belirlenen adres (`EXPO_PUBLIC_API_BASE_URL`, `src/config/api.ts`) kullanılır.

| Fonksiyon | Uç nokta |
|-----------|----------|
| `searchMedicines(query, offset, limit)` | `GET /api/v1/medicines` |
| `getMedicine(id)` | `GET /api/v1/medicines/{id}` |
| `getProduct(id)` | `GET /api/v1/products/{id}` |
| `getProductByGtin(gtin)` | `GET /api/v1/products/by-gtin/{gtin}` |
| `getProductDocuments(id, type?)` | `GET /api/v1/products/{id}/documents` |
| `getDocumentSections(id)` | `GET /api/v1/documents/{id}/sections` |

- **Arama:** 300 ms gecikmeli (debounce) istek, eski isteklerin yanıtları yok sayılır,
  "Daha fazla göster" ile sayfalama (20'şer), yükleme / boş / ağ hatası (tekrar dene) durumları.
- **Ürün ayrıntısı:** Akordeon içerikleri yalnızca ürünün **güncel KT belgesinin** bölümlerinden,
  **aynen** alınır (Bölüm 1 → "Ne İşe Yarar?", 2 → "Kimler Kullanabilir?", 4 → "Olası Yan
  Etkiler", 3 → "Kullanma Talimatı", 5 → "Saklama"). Her bölüm, belge ve sayfa kaynağını gösterir.
  Yayımlanmış belge yoksa kullanım, yan etki veya uyarı bilgisi **gösterilmez**; bunun yerine
  açık bir bilgilendirme kartı çıkar. "Resmi Belgeler" tüm sürümleri (güncel / önceki) listeler,
  "Kaynaklar" resmi kaynak adresini açar.
- **Boş veri tabanı:** API modunda kayıt yoksa boş durumlar gösterilir; **demo verisi asla
  sessizce yerine konmaz.**

## 6. Demo Modu

Ayarlar → **Veri kaynağı: API / Demo**.

- **Demo kataloğu** (`src/data/demo/`): Kurgulin, Demokombin, Şifalin gibi tamamen **kurgusal**
  kayıtlar; GTIN'ler açık ticarette kullanılmayan GS1 `20` önekli, kaynak adresleri ayrılmış
  `.invalid` alan adlıdır; belge metinleri yer tutucudur ve tıbbi iddia içermez.
- Demo kataloğu API ile **aynı arayüzü** uygular (`CatalogSource`), ancak `mode: 'demo'` taşır
  ve ağ isteği yapmaz. Üretim API servisi demo modülünü hiçbir zaman içe aktarmaz.
- Ayrıntı ekranları veri kaynağını rota parametresiyle (`source`) taşır; böylece bir demo kaydı
  asla gerçek API'de, gerçek kayıt da demo kataloğunda aranmaz.
- Demo içerik gösteren her ekranda **"Demo"** rozeti ve gerektiğinde "Örnek içerik" uyarısı
  bulunur.
- **Tanıma (demo modu):** Fotoğraf gönderilmez ve analiz edilmez; kullanıcı "Eşleşme / Onay
  gerekli / Tanınamadı" senaryosunu seçer. Sonuçlar "Demo · simüle tanıma" olarak etiketlenir;
  hiçbir zaman yapay zekâ analizi veya doğrulama gibi gösterilmez. API modunda gerçek OCR ve
  katalog eşleştirmesi kullanılır (KT 7, [photo-recognition.md](photo-recognition.md)).
- **Barkod (KT 5):** Gerçek kamera GS1 DataMatrix ve EAN-13 okur; GTIN, etkin veri kaynağında
  (API veya demo kataloğu) aranır. "Demo: kurgusal ürün kodunu okut" kamera kullanmadan demo
  kataloğundaki kurgusal kaydı gösterir. Sonuçlar "kod çözüldü", "katalogda bulundu" ve
  "orijinallik doğrulanmadı" bilgilerini ayrı satırlarda gösterir; İTS sorgusu yapılmaz.
  Ayrıntılar: [barcode-scanning.md](barcode-scanning.md).
- **Asistan (demo modu):** Yanıtlar sabittir ve "Demo yanıt" etiketlidir (API modu: KT 8,
  [medication-rag.md](medication-rag.md)): tıbbi soruları
  yanıtlamaz, yalnızca bilginin resmi belgede hangi bölümde yer aldığını söyler; kişisel doz
  sorularını reddeder; dayanak yoksa "Güvenilir bilgi bulunamadı" der. Kaynak çipleri yalnızca
  bağlamdaki belgelerde **gerçekten bulunan** bölümler için gösterilir. Hata durumu demo
  düğmesiyle denenebilir.

## 7. Tema ve Erişilebilirlik Ayarları

| Ayar | Davranış |
|------|----------|
| Tema: Açık / Koyu / Sistem | Sistem seçeneği cihazın görünüm ayarını izler |
| Metin boyutu | Cihaz yazı boyutunu izler (en fazla ×1,6) |
| Hareketi azalt | Tarama çizgisi, iskelet nabzı ve döngüler durur; geçişler solmaya döner |
| Yüksek kontrast | Metin ve kenarlıklar belirginleşir |
| Veri kaynağı | API (varsayılan) veya Demo |

Tercihler cihazda saklanır (AsyncStorage). Hesap, kişisel veya sağlık verisi tutulmaz;
galeriden seçilen fotoğraf yalnızca cihazda önizlenir, gönderilmez veya saklanmaz.

Erişilebilirlik: tüm simge düğmelerinde Türkçe `accessibilityLabel`, dekoratif illüstrasyonlar
ekran okuyucudan gizli, durumlar renkle değil simge + metinle anlatılır, sonuç ve hata mesajları
canlı bölge (live region) olarak duyurulur, en az 44 pt dokunma hedefleri.

## 8. Geliştirme Komutları

```bash
cd apps/mobile
npm install
cp .env.example .env          # EXPO_PUBLIC_API_BASE_URL
npm start                     # Expo geliştirme sunucusu (a: Android, i: iOS, w: web)
npm run typecheck             # TypeScript (tsc --noEmit)
npm run lint                  # ESLint (eslint-config-expo)
npm test                      # Jest (jest-expo + Testing Library)
npx expo-doctor               # Expo uyumluluk kontrolü
npx expo export --platform android   # Android paket derleme kontrolü
```

Backend'i yerelde çalıştırmak için kök README'deki Docker talimatlarına bakın. API modunda
veri tabanı boşsa aramalar boş sonuç döndürür; arayüzü denemek için Demo modunu kullanın.

## 9. Testler

`src/__tests__/` altında, gerçek `src/app` dizini Expo Router test aracı (`renderRouter`) ile
render edilir. Ağ istekleri her testte **açıkça** taklit edilir (taklit edilmeyen istek testi
başarısız kılar). Kapsam: ekran render'ı, navigasyon ve sekmeler, geçersiz derin bağlantılar,
tema değiştirme ve kalıcılık, erişilebilirlik ayarları, debounce'lu arama, API başarı / boş
veri tabanı / ağ hatası ve tekrar deneme, sayfalama, demo modu ayrımı (ağ isteği yapılmaz),
ürün ve ilaç ayrıntısı, belge bölümlerinin sırası, 404 durumları, tanıma demo senaryoları,
barkod GTIN doğrulama ve API sorgusu, gerçek kamera akışı (taklit kamera ile; bkz.
[barcode-scanning.md](barcode-scanning.md#10-testler)), asistan yanıtları / doz reddi / hata ve tekrar deneme,
erişilebilirlik etiketleri; ayrıca GTIN, normalizasyon, parametre doğrulama, API servisi ve
tema token'ları için birim testleri. Asistan ve tanıma ekranlarında sunucu hataları (500/503)
tekrar denenebilir hata olarak gösterilir; demo yanıtı veya aday gösterilmez.

**Kararlılık (KT 9):** Ekran test dosyaları `preloadAppRoutes()` ile rota modüllerini dosya
yüklenirken önceden yükler. Aksi hâlde soğuk Babel önbelleğinde (ilk çalıştırma, bağımlılık
güncellemesi, CI) tüm rota ağacının dönüştürülmesi ilk testin 30 sn süresine yazılıyor ve her
dosyanın ilk testi zaman aşımına uğruyordu. Zaman aşımları artırılmadı. Fiziksel cihaz
prosedürü: [android-device-testing.md](android-device-testing.md).

## 10. Bilinen Sınırlamalar

- Gerçek cihaz veya simülatörde test yapılmadı; doğrulama Jest testleri, Android paket derlemesi
  ve web sürümünün ekran görüntüleriyle yapıldı (web, yerel görünümden küçük farklar gösterebilir).
- LLM/RAG yoktur. Fotoğrafla tanıma (KT 7) yalnızca OCR + katalog eşleştirmesidir; gerçek
  ambalajlarda ve cihazda doğrulanmamıştır.
- Ana sayfadaki profil simgesi yerine **Ayarlar** (dişli) simgesi kullanıldı: kullanıcı hesabı
  olmadığı için profil simgesi yanıltıcı olurdu.
- Ürün ayrıntısında tasarımda olmayan bir **"Ürün bilgileri"** kartı (etken madde miktarları,
  ambalaj, durum, GTIN) vardır; gerçek API verisini göstermek için eklendi.
- Ayarlarda tasarımda olmayan **"Veri kaynağı"** bölümü vardır (API/Demo ayrımı için gerekli).
- Tanıma ekranındaki alt başlık "Ürün bilgileri doğrulanıyor." yerine "Demo · gerçek görüntü
  analizi yapılmıyor." olarak değiştirildi; sonuç kartındaki "AI TANIMASI" etiketi "Demo · simüle
  tanıma" oldu (simülasyon yapay zekâ analizi gibi gösterilmemeli).
- Tasarımdaki "Acil durum" uyarı kartı uygulanmadı: bu metin resmi belgeden gelmelidir;
  uygulama tıbbi uyarı metni üretmez.
- Tasarım el kitabında önerilen `@gorhom/bottom-sheet` yerine React Native `Modal` kullanıldı
  (ek native bağımlılıklardan kaçınmak için).
- "Dil" yalnızca Türkçedir; satır bilgi amaçlıdır.

## 11. Demo İşlevlerin Gerçek Servislerle Değiştirilmesi

| Demo | Değiştirme yolu |
|------|-----------------|
| Kamera görüntüsü | ✅ Kilometre Taşı 7'de uygulandı (gerçek `CameraView` + galeri) |
| Tanıma sonucu | ✅ Kilometre Taşı 7'de uygulandı (OCR + muhafazakâr eşleştirme; [photo-recognition.md](photo-recognition.md)) |
| Barkod okuma | ✅ Kilometre Taşı 5'te uygulandı ([barcode-scanning.md](barcode-scanning.md)) |
| Asistan | ✅ Kilometre Taşı 8'de uygulandı (`POST /assistant/ask`; [medication-rag.md](medication-rag.md)) |
| Demo kataloğu | Değişmesi gerekmez; ayrı bir mod olarak kalabilir veya kaldırılabilir |
