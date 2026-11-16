/**
 * Deterministic DEMO assistant (no LLM, no RAG). It never answers medical questions: it only
 * points to the official document sections where such information is published, refuses
 * personal dosing, and says when it has no reliable basis. Citations are produced only for
 * sections that actually exist in the loaded context documents.
 */
import { normalizeSearchText } from '@/data/normalize';

export type DemoReplyKind = 'answer' | 'refusal' | 'unavailable';

export type SectionRef = {
  documentId: string;
  documentType: 'KUB' | 'KT';
  sectionKey: string;
  heading: string;
};

export type DemoReply = {
  kind: DemoReplyKind;
  text: string;
  /** Section references to cite, in order (filtered to existing sections). */
  wanted: { documentType: 'KUB' | 'KT'; sectionKey: string }[];
};

type Rule = { keywords: string[]; reply: DemoReply };

const RULES: Rule[] = [
  {
    keywords: ['doz', 'kac tane', 'kac kez', 'ne kadar al', 'kac mg', 'gunde kac'],
    reply: {
      kind: 'refusal',
      text:
        'Kişisel doz önerisi veremem. Size uygun kullanımı doktorunuz veya eczacınız belirler. ' +
        'Genel kullanım bilgisi Kullanma Talimatı\'nın "nasıl kullanılır" bölümünde yer alır.',
      wanted: [{ documentType: 'KT', sectionKey: '3' }],
    },
  },
  {
    keywords: ['ne icin', 'ne ise', 'neden kullan', 'endikasyon', 'kullanim amac'],
    reply: {
      kind: 'answer',
      text:
        'Bu bir demo yanıtıdır; gerçek içerik gösterilmez. Kullanım amacı resmi belgelerde ' +
        'Kısa Ürün Bilgisi Bölüm 4.1 (Terapötik endikasyonlar) ve Kullanma Talimatı Bölüm 1\'de yer alır.',
      wanted: [
        { documentType: 'KUB', sectionKey: '4.1' },
        { documentType: 'KT', sectionKey: '1' },
      ],
    },
  },
  {
    keywords: ['yan etki', 'istenmeyen'],
    reply: {
      kind: 'answer',
      text:
        'Bu bir demo yanıtıdır; gerçek içerik gösterilmez. Olası yan etkiler ve sıklıkları ' +
        'Kullanma Talimatı Bölüm 4 ve Kısa Ürün Bilgisi Bölüm 4.8\'de listelenir.',
      wanted: [
        { documentType: 'KT', sectionKey: '4' },
        { documentType: 'KUB', sectionKey: '4.8' },
      ],
    },
  },
  {
    keywords: ['hamile', 'gebelik', 'emzir', 'laktasyon'],
    reply: {
      kind: 'answer',
      text:
        'Bu bir demo yanıtıdır. Gebelik ve emzirme ile ilgili bilgiler Kısa Ürün Bilgisi Bölüm 4.6 ' +
        've Kullanma Talimatı Bölüm 2\'de yer alır. Bu durumda mutlaka doktorunuza danışın.',
      wanted: [
        { documentType: 'KUB', sectionKey: '4.6' },
        { documentType: 'KT', sectionKey: '2' },
      ],
    },
  },
  {
    keywords: ['sakla', 'muhafaza'],
    reply: {
      kind: 'answer',
      text:
        'Bu bir demo yanıtıdır. Saklama koşulları Kullanma Talimatı Bölüm 5 ve Kısa Ürün Bilgisi ' +
        'Bölüm 6.4\'te yer alır.',
      wanted: [
        { documentType: 'KT', sectionKey: '5' },
        { documentType: 'KUB', sectionKey: '6.4' },
      ],
    },
  },
];

const UNAVAILABLE: DemoReply = {
  kind: 'unavailable',
  text: 'Resmi kaynaklarda bu soru için dayanak bulamadım; tahmin yürütmüyorum.',
  wanted: [],
};

export const SUGGESTED_QUESTIONS = [
  'Bu ilaç ne için kullanılır?',
  'En sık görülen yan etkileri nelerdir?',
  'Nasıl saklanmalı?',
  'Günde kaç tane almalıyım?',
];

export function demoReply(question: string): DemoReply {
  const key = normalizeSearchText(question);
  return RULES.find((rule) => rule.keywords.some((keyword) => key.includes(keyword)))?.reply ?? UNAVAILABLE;
}

/** Keeps only references to sections present in the context documents (no invented sources). */
export function resolveCitations(reply: DemoReply, available: SectionRef[]): SectionRef[] {
  return reply.wanted
    .map((wanted) => available.find((ref) => ref.documentType === wanted.documentType && ref.sectionKey === wanted.sectionKey))
    .filter((ref): ref is SectionRef => ref !== undefined);
}
