/**
 * Simulated recognition outcomes (Demo only). No image is analysed: the user explicitly picks
 * a scenario on the analysing screen. Results reference the fictional demo catalogue and are
 * always labelled as demo — never as AI analysis or verification.
 */
import { DEMO_IDS } from '@/data/demo/demoData';

export const RECOGNITION_STATUSES = ['matched', 'needsConfirmation', 'notFound'] as const;
export type DemoRecognitionStatus = (typeof RECOGNITION_STATUSES)[number];

export type DemoCandidate = {
  productId: string;
  name: string;
  ingredient: string;
  form: string;
  strength: string;
};

export const DEMO_MATCH: DemoCandidate = {
  productId: DEMO_IDS.kurgulin500,
  name: 'Kurgulin 500 mg Film Kaplı Tablet',
  ingredient: 'Fiktivol',
  form: 'Film kaplı tablet',
  strength: '500 mg',
};

export const DEMO_CANDIDATES: DemoCandidate[] = [
  DEMO_MATCH,
  {
    productId: DEMO_IDS.kurgulin250,
    name: 'Kurgulin 250 mg Film Kaplı Tablet',
    ingredient: 'Fiktivol',
    form: 'Film kaplı tablet',
    strength: '250 mg',
  },
  {
    productId: DEMO_IDS.kurgulinSyrup,
    name: 'Kurgulin 125 mg/5 ml Şurup',
    ingredient: 'Fiktivol',
    form: 'Şurup',
    strength: '125 mg/5 ml',
  },
];

export const NOT_FOUND_REASONS = [
  'Görüntü bulanık veya ışık yansıması var',
  'İlaç adı ve güç bilgisi görünmüyor',
  'Ürün henüz veri tabanımızda olmayabilir',
];
