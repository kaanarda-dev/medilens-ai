/**
 * FICTIONAL demonstration catalogue (Demo mode only).
 *
 * Everything here is invented: brand names, ingredients, documents and texts. GTINs use the
 * GS1 restricted-circulation prefix "20" (never assigned to real products) and URLs use the
 * reserved ".invalid" domain. Section texts are placeholders and contain no medical claims.
 * This module must never be imported by production API services.
 */
import type {
  DocumentMetadata,
  DocumentSectionItem,
  MedicationDetailResponse,
  ProductDetailResponse,
} from '@/api/types';

export const DEMO_PLACEHOLDER =
  'Örnek içerik. Bu metin kurgusaldır ve resmi bir belgeden alınmamıştır. ' +
  '[Resmi belgedeki metin burada gösterilecek.]';

const MANUFACTURER = 'Kurgusal İlaç Laboratuvarları (kurgusal)';

export const DEMO_IDS = {
  kurgulin: 'd0000000-0000-4000-8000-000000000001',
  demokombin: 'd0000000-0000-4000-8000-000000000002',
  sifalin: 'd0000000-0000-4000-8000-000000000003',
  kurgulin250: 'd0000000-0000-4000-8000-000000000101',
  kurgulin500: 'd0000000-0000-4000-8000-000000000102',
  kurgulinSyrup: 'd0000000-0000-4000-8000-000000000103',
  demokombinTablet: 'd0000000-0000-4000-8000-000000000201',
  sifalinCream: 'd0000000-0000-4000-8000-000000000301',
  fiktivol: 'd0000000-0000-4000-8000-000000001001',
  demozin: 'd0000000-0000-4000-8000-000000001002',
  ornekamid: 'd0000000-0000-4000-8000-000000001003',
  kurgulamin: 'd0000000-0000-4000-8000-000000001004',
  kubCurrent: 'd0000000-0000-4000-8000-000000002001',
  kubPrevious: 'd0000000-0000-4000-8000-000000002002',
  ktCurrent: 'd0000000-0000-4000-8000-000000002003',
} as const;

/** GTIN-14 of "Kurgulin 500 mg" (restricted-circulation prefix; fictional). */
export const DEMO_GTIN = '02000000000008';

export const demoMedications: MedicationDetailResponse[] = [
  {
    id: DEMO_IDS.kurgulin,
    brand_name: 'Kurgulin',
    manufacturer: MANUFACTURER,
    products: [
      {
        id: DEMO_IDS.kurgulin250,
        strength: '250 mg',
        pharmaceutical_form: 'film kaplı tablet',
        package_description: '20 film kaplı tablet',
        status: 'active',
        active_ingredients: ['Fiktivol'],
      },
      {
        id: DEMO_IDS.kurgulin500,
        strength: '500 mg',
        pharmaceutical_form: 'film kaplı tablet',
        package_description: '20 film kaplı tablet',
        status: 'active',
        active_ingredients: ['Fiktivol'],
      },
      {
        id: DEMO_IDS.kurgulinSyrup,
        strength: '125 mg/5 ml',
        pharmaceutical_form: 'şurup',
        package_description: '100 ml şişe',
        status: 'discontinued',
        active_ingredients: ['Fiktivol'],
      },
    ],
  },
  {
    id: DEMO_IDS.demokombin,
    brand_name: 'Demokombin',
    manufacturer: null,
    products: [
      {
        id: DEMO_IDS.demokombinTablet,
        strength: '200 mg + 50 mg',
        pharmaceutical_form: 'tablet',
        package_description: null,
        status: 'active',
        active_ingredients: ['Demozin', 'Örnekamid'],
      },
    ],
  },
  {
    id: DEMO_IDS.sifalin,
    brand_name: 'Şifalin',
    manufacturer: null,
    products: [
      {
        id: DEMO_IDS.sifalinCream,
        strength: '%2',
        pharmaceutical_form: 'krem',
        package_description: '30 g tüp',
        status: 'active',
        active_ingredients: ['Kurgulamin'],
      },
    ],
  },
];

const kubCurrent: DocumentMetadata = {
  id: DEMO_IDS.kubCurrent,
  document_type: 'KUB',
  title: 'Kurgulin 500 mg Film Kaplı Tablet KÜB (kurgusal)',
  document_version: '2',
  publication_date: '2025-03-01',
  verified_at: '2025-03-05T09:00:00Z',
  status: 'current',
  source_url: 'https://example.invalid/kurgusal/kurgulin-500-kub-v2.pdf',
};

const ktCurrent: DocumentMetadata = {
  id: DEMO_IDS.ktCurrent,
  document_type: 'KT',
  title: 'Kurgulin 500 mg Film Kaplı Tablet KT (kurgusal)',
  document_version: '1',
  publication_date: '2025-03-01',
  verified_at: '2025-03-05T09:00:00Z',
  status: 'current',
  source_url: 'https://example.invalid/kurgusal/kurgulin-500-kt-v1.pdf',
};

const kubPrevious: DocumentMetadata = {
  id: DEMO_IDS.kubPrevious,
  document_type: 'KUB',
  title: 'Kurgulin 500 mg Film Kaplı Tablet KÜB (kurgusal)',
  document_version: '1',
  publication_date: '2024-01-10',
  verified_at: '2024-02-02T09:00:00Z',
  status: 'superseded',
  source_url: 'https://example.invalid/kurgusal/kurgulin-500-kub-v1.pdf',
};

function ingredient(id: string, name: string, amount: string | null, unit: string | null, basis: string | null) {
  return { id, name, amount, unit, concentration_basis: basis };
}

export const demoProducts: ProductDetailResponse[] = [
  {
    id: DEMO_IDS.kurgulin250,
    medication_id: DEMO_IDS.kurgulin,
    brand_name: 'Kurgulin',
    manufacturer: MANUFACTURER,
    strength: '250 mg',
    pharmaceutical_form: 'film kaplı tablet',
    package_description: '20 film kaplı tablet',
    status: 'active',
    active_ingredients: [ingredient(DEMO_IDS.fiktivol, 'Fiktivol', '250', 'mg', '1 film kaplı tablet')],
    identifiers: [],
    documents: [],
  },
  {
    id: DEMO_IDS.kurgulin500,
    medication_id: DEMO_IDS.kurgulin,
    brand_name: 'Kurgulin',
    manufacturer: MANUFACTURER,
    strength: '500 mg',
    pharmaceutical_form: 'film kaplı tablet',
    package_description: '20 film kaplı tablet',
    status: 'active',
    active_ingredients: [ingredient(DEMO_IDS.fiktivol, 'Fiktivol', '500', 'mg', '1 film kaplı tablet')],
    identifiers: [{ identifier_type: 'gtin', identifier_value: DEMO_GTIN }],
    documents: [ktCurrent, kubCurrent, kubPrevious],
  },
  {
    id: DEMO_IDS.kurgulinSyrup,
    medication_id: DEMO_IDS.kurgulin,
    brand_name: 'Kurgulin',
    manufacturer: MANUFACTURER,
    strength: '125 mg/5 ml',
    pharmaceutical_form: 'şurup',
    package_description: '100 ml şişe',
    status: 'discontinued',
    active_ingredients: [ingredient(DEMO_IDS.fiktivol, 'Fiktivol', '125', 'mg', '5 ml')],
    identifiers: [],
    documents: [],
  },
  {
    id: DEMO_IDS.demokombinTablet,
    medication_id: DEMO_IDS.demokombin,
    brand_name: 'Demokombin',
    manufacturer: null,
    strength: '200 mg + 50 mg',
    pharmaceutical_form: 'tablet',
    package_description: null,
    status: 'active',
    active_ingredients: [
      ingredient(DEMO_IDS.demozin, 'Demozin', '200', 'mg', '1 tablet'),
      ingredient(DEMO_IDS.ornekamid, 'Örnekamid', '50', 'mg', '1 tablet'),
    ],
    identifiers: [],
    documents: [],
  },
  {
    id: DEMO_IDS.sifalinCream,
    medication_id: DEMO_IDS.sifalin,
    brand_name: 'Şifalin',
    manufacturer: null,
    strength: '%2',
    pharmaceutical_form: 'krem',
    package_description: '30 g tüp',
    status: 'active',
    active_ingredients: [ingredient(DEMO_IDS.kurgulamin, 'Kurgulamin', null, null, null)],
    identifiers: [],
    documents: [],
  },
];

function sections(headings: [string, string][]): DocumentSectionItem[] {
  return headings.map(([key, heading], index) => ({
    section_key: key,
    heading,
    content: DEMO_PLACEHOLDER,
    page_number: index < 3 ? 1 : 2,
    section_order: index,
  }));
}

/** Section headings follow the public KT / KÜB templates; texts are placeholders. */
export const demoSections: Record<string, DocumentSectionItem[]> = {
  [DEMO_IDS.ktCurrent]: sections([
    ['1', '1. KURGULİN nedir ve ne için kullanılır?'],
    ['2', "2. KURGULİN'i kullanmadan önce dikkat edilmesi gerekenler"],
    ['3', '3. KURGULİN nasıl kullanılır?'],
    ['4', '4. Olası yan etkiler nelerdir?'],
    ['5', "5. KURGULİN'in saklanması"],
  ]),
  [DEMO_IDS.kubCurrent]: sections([
    ['1', '1. BEŞERİ TIBBİ ÜRÜNÜN ADI'],
    ['2', '2. KALİTATİF VE KANTİTATİF BİLEŞİM'],
    ['3', '3. FARMASÖTİK FORM'],
    ['4.1', '4.1 Terapötik endikasyonlar'],
    ['4.2', '4.2 Pozoloji ve uygulama şekli'],
    ['4.6', '4.6 Gebelik ve laktasyon'],
    ['4.8', '4.8 İstenmeyen etkiler'],
    ['6.4', '6.4 Saklamaya yönelik özel tedbirler'],
  ]),
  [DEMO_IDS.kubPrevious]: sections([
    ['1', '1. BEŞERİ TIBBİ ÜRÜNÜN ADI'],
    ['4.1', '4.1 Terapötik endikasyonlar'],
  ]),
};

export const demoDocuments: DocumentMetadata[] = [kubCurrent, kubPrevious, ktCurrent];
