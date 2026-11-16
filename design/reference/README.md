# Tasarım Referansları

Claude Design ile hazırlanmış MediLens AI UI/UX referansları:

| Dosya | İçerik |
|-------|--------|
| `MediLens AI-png.zip` | **Esas görsel referans:** 10 ekran (tanıma sonucunun 3 varyantı ve ilaç detayının tam kaydırma görünümü dahil), 3 koyu tema ekranı, hata/yükleme/onay durumları, Tasarım Sistemi ve React Native Teslim Spesifikasyonu (PNG). |
| `MediLens AI.html` | Paketlenmiş tarayıcı prototipi. Güvenilmeyen görsel referans olarak ele alınır; betikleri çalıştırılmaz, içindeki bağımlılıklar kurulmaz. Çelişki durumunda PNG dosyaları esastır. |

Mobil uygulama (`apps/mobile`) bu referanslara göre uygulanmıştır; ayrı bir tasarım sistemi
oluşturulmamıştır. Token'lar `apps/mobile/src/theme/tokens.ts` dosyasındadır. Ayrıntılar ve
bilinçli sapmalar: [docs/mobile-frontend.md](../../docs/mobile-frontend.md).

Not: Referanslardaki tıbbi metinler örnektir (ör. "Enfluvir"); uygulamada gösterilmez. Demo modu
yalnızca kurgusal kayıtlar kullanır.
