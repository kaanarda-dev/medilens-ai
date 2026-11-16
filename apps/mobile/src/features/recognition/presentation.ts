/** Turkish labels for recognition results and errors (no numeric scores, no certainty claims). */
import type { MatchEvidence, MatchLevel, RecognitionReason } from '@/api/types';
import { ApiError } from '@/lib/http';

export const NOT_RECOGNIZED_TITLE = 'İlaç güvenilir şekilde tanınamadı.';

export const MATCH_LEVEL_LABELS: Record<MatchLevel, string> = {
  exact: 'Ad, güç ve form okundu',
  partial: 'Kısmi eşleşme',
  weak: 'Zayıf eşleşme',
};

export function reasonTexts(reason: RecognitionReason | null): string[] {
  switch (reason) {
    case 'blank_image':
      return ['Fotoğraf boş veya tek renk görünüyor', 'Ambalajın ön yüzünü çerçeveye alın'];
    case 'no_text':
      return ['Fotoğrafta okunabilir metin bulunamadı', 'Görüntü bulanık veya ışık yansıması olabilir', 'İlaç adı ve güç bilgisi görünmüyor olabilir'];
    case 'no_catalog_match':
    default:
      return ['Okunan metin veri tabanımızdaki bir ürünle güvenle eşleşmedi', 'Ürün henüz veri tabanımızda olmayabilir', 'İlaç adı tam okunamamış olabilir'];
  }
}

export function evidenceLabels(evidence: MatchEvidence): { label: string; seen: boolean }[] {
  const items = [
    { label: 'Marka', seen: evidence.brand },
    { label: 'Güç', seen: evidence.strength },
    { label: 'Form', seen: evidence.pharmaceutical_form },
  ];
  if (evidence.active_ingredients.length) items.push({ label: 'Etken madde', seen: true });
  return items;
}

export function recognitionErrorText(error: unknown): { title: string; description: string; retryable: boolean } {
  if (error instanceof ApiError) {
    switch (error.code) {
      case 'network_error':
        return { title: 'Sunucuya ulaşılamadı', description: 'Bağlantınızı kontrol edip tekrar deneyin.', retryable: true };
      case 'timeout':
      case 'ocr_timeout':
        return { title: 'Okuma zaman aşımına uğradı', description: 'Daha net bir fotoğrafla tekrar deneyin.', retryable: true };
      case 'image_too_large':
        return { title: 'Fotoğraf çok büyük', description: 'Daha düşük çözünürlüklü bir fotoğraf seçin.', retryable: false };
      case 'unsupported_image':
        return { title: 'Desteklenmeyen görüntü biçimi', description: 'Yalnızca JPEG ve PNG fotoğraflar okunabilir.', retryable: false };
      case 'empty_image':
      case 'invalid_image':
      case 'image_too_small':
      case 'image_dimensions_too_large':
        return { title: 'Fotoğraf okunamadı', description: 'Dosya bozuk, çok küçük veya çok büyük olabilir. Yeni bir fotoğraf çekin.', retryable: false };
      case 'ocr_unavailable':
        return { title: 'Metin okuma şu anda kullanılamıyor', description: 'Sunucudaki metin okuma servisi çalışmıyor. Barkod veya adla aramayı deneyin.', retryable: true };
      case 'recognition_busy':
        return { title: 'Servis şu anda meşgul', description: 'Birkaç saniye sonra tekrar deneyin.', retryable: true };
      default:
        break;
    }
  }
  return { title: 'Tanıma tamamlanamadı', description: 'Beklenmeyen bir hata oluştu. Tekrar deneyin.', retryable: true };
}
