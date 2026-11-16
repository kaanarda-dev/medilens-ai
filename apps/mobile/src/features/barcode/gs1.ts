/**
 * GS1 barcode parsing for medication packages.
 *
 * Supported inputs:
 * - EAN-13 symbols (13 digits, mod-10 check digit) → GTIN-14 by left-padding with "0".
 * - GS1 DataMatrix element strings containing AI (01) GTIN, optionally (17) expiry,
 *   (10) batch/lot and (21) serial number, in any order.
 *
 * Scanner output representations handled (see docs/barcode-scanning.md):
 * - FNC1 field separators transmitted as ASCII GS (U+001D), which is how ML Kit (Android) and
 *   AVFoundation (iOS) report them.
 * - An optional leading GS (FNC1 in first position) and an optional AIM symbology identifier
 *   prefix (`]d2` GS1 DataMatrix, `]C1` GS1-128, `]Q3` GS1 QR).
 *
 * Boundary rules follow the GS1 General Specifications: element strings whose AI starts with a
 * "predefined length" prefix have a fixed length; every other element string is variable length
 * and ends at the next GS or at the end of the data. Nothing is guessed: a variable field longer
 * than its maximum, or a GTIN that only appears inside another field, is reported as ambiguous.
 *
 * Privacy: callers must only keep the GTIN. Use `extractGtin()` in application code; it discards
 * the expiry, batch and serial values immediately. Never log the input.
 */
import { gtinCheckDigit } from '@/data/gtin';

export const GS = '\u001d';

/** Total element-string length (AI + value) for AIs with a predefined length, by first 2 digits. */
const PREDEFINED_LENGTH: Record<string, number> = {
  '00': 20, '01': 16, '02': 16, '03': 16, '04': 18,
  '11': 8, '12': 8, '13': 8, '14': 8, '15': 8, '16': 8, '17': 8, '18': 8, '19': 8,
  '20': 4,
  '31': 10, '32': 10, '33': 10, '34': 10, '35': 10, '36': 10,
  '41': 16,
};

/** GS1 AI encodable character set 82 (used by AI 10 and AI 21). */
const CSET82 = /^[!"%&'()*+,\-./0-9:;<=>?A-Z_a-z]+$/;
const VARIABLE_MAX = 20;
const MAX_PAYLOAD = 512;

export type Gs1ErrorReason =
  | 'empty'
  | 'malformed' // structure violates GS1 rules (bad AI, bad characters, bad date, duplicate AI)
  | 'truncated' // a fixed-length element is cut off
  | 'ambiguous' // boundaries cannot be determined without guessing (e.g. missing separator)
  | 'check_digit' // the GTIN check digit is wrong
  | 'no_gtin' // valid GS1 data without AI (01)
  | 'unsupported'; // not GS1 data / not a supported symbology

export type Gs1Elements = {
  gtin: string;
  expiry?: string;
  batch?: string;
  serial?: string;
  /** AIs present that this module does not interpret (e.g. 11, 714). Values are not kept. */
  otherAis: string[];
};

export type Gs1ParseResult = { ok: true; elements: Gs1Elements } | { ok: false; reason: Gs1ErrorReason };

function isValidGtin14(value: string): boolean {
  return /^[0-9]{14}$/.test(value) && gtinCheckDigit(value.slice(0, -1)) === Number(value[13]);
}

function isValidYymmdd(value: string): boolean {
  if (!/^[0-9]{6}$/.test(value)) return false;
  const month = Number(value.slice(2, 4));
  const day = Number(value.slice(4, 6));
  // Day "00" is allowed by GS1 and means the last day of the month.
  return month >= 1 && month <= 12 && day <= 31;
}

const SYMBOLOGY_IDS = [']d2', ']C1', ']Q3'];

/**
 * Parses a GS1 element string (as delivered by a camera scanner) into its elements.
 * Returns a reason instead of guessing when the structure is not unambiguous.
 */
export function parseGs1ElementString(input: string): Gs1ParseResult {
  if (!input) return { ok: false, reason: 'empty' };
  if (input.length > MAX_PAYLOAD) return { ok: false, reason: 'unsupported' };

  let data = input;
  let markers = false;
  if (data.startsWith(']')) {
    const prefix = data.slice(0, 3);
    if (!SYMBOLOGY_IDS.includes(prefix)) return { ok: false, reason: 'unsupported' };
    data = data.slice(3);
    markers = true;
  }
  if (data.startsWith(GS)) {
    data = data.slice(1);
    markers = true;
  }
  if (data.includes(GS)) markers = true;
  // Without any GS1 marker the data must at least start like an element string (two digits).
  if (!markers && !/^[0-9]{2}/.test(data)) return { ok: false, reason: 'unsupported' };
  if (!data) return { ok: false, reason: 'empty' };

  let gtin: string | undefined;
  let gtinCheckFailed = false;
  let expiry: string | undefined;
  let batch: string | undefined;
  let serial: string | undefined;
  const otherAis: string[] = [];
  const variableValues: string[] = [];
  const seen = new Set<string>();

  let pos = 0;
  while (pos < data.length) {
    const prefix = data.slice(pos, pos + 2);
    if (!/^[0-9]{2}$/.test(prefix)) return { ok: false, reason: prefix.length < 2 ? 'truncated' : 'malformed' };

    const fixedLength = PREDEFINED_LENGTH[prefix];
    let element: string;
    if (fixedLength !== undefined) {
      element = data.slice(pos, pos + fixedLength);
      if (element.includes(GS)) return { ok: false, reason: 'truncated' };
      if (element.length < fixedLength) return { ok: false, reason: 'truncated' };
      pos += fixedLength;
      // An (unnecessary) separator after a fixed-length element is tolerated.
      if (data[pos] === GS) pos += 1;
    } else {
      const end = data.indexOf(GS, pos);
      element = data.slice(pos, end === -1 ? data.length : end);
      // A trailing GS after the last element is tolerated.
      pos = end === -1 ? data.length : end + 1;
    }

    const ai = element.slice(0, 2);
    const value = element.slice(2);
    if (seen.has(ai) && (ai === '01' || ai === '10' || ai === '17' || ai === '21')) {
      return { ok: false, reason: 'malformed' };
    }
    seen.add(ai);

    switch (ai) {
      case '01':
        if (!/^[0-9]{14}$/.test(value)) return { ok: false, reason: 'malformed' };
        if (isValidGtin14(value)) gtin = value;
        else gtinCheckFailed = true;
        break;
      case '17':
        if (!isValidYymmdd(value)) return { ok: false, reason: 'malformed' };
        expiry = value;
        break;
      case '10':
      case '21':
        if (!value) return { ok: false, reason: 'malformed' };
        variableValues.push(value);
        // Longer than allowed → a separator is missing; boundaries would have to be guessed.
        if (value.length > VARIABLE_MAX) return { ok: false, reason: 'ambiguous' };
        if (!CSET82.test(value)) return { ok: false, reason: 'malformed' };
        if (ai === '10') batch = value;
        else serial = value;
        break;
      default:
        if (fixedLength !== undefined) {
          if (!/^[0-9]+$/.test(value)) return { ok: false, reason: 'malformed' };
        } else {
          variableValues.push(value);
        }
        otherAis.push(ai);
    }
  }

  if (gtinCheckFailed) return { ok: false, reason: 'check_digit' };
  if (!gtin) {
    // A valid "(01)+GTIN" hidden inside a variable field means a separator was lost.
    const hidden = variableValues.some((value) =>
      Array.from(value.matchAll(/01([0-9]{14})/g)).some((match) => isValidGtin14(match[1])),
    );
    return { ok: false, reason: hidden ? 'ambiguous' : 'no_gtin' };
  }
  return { ok: true, elements: { gtin, expiry, batch, serial, otherAis } };
}

/** Barcode formats the scanner enables (expo-camera `BarcodeType` names). */
export const SUPPORTED_BARCODE_TYPES = ['datamatrix', 'ean13'] as const;
export type SupportedBarcodeType = (typeof SUPPORTED_BARCODE_TYPES)[number];

export type ScanInput = {
  /** Barcode type reported by the scanner, e.g. "datamatrix" or "ean13". */
  type: string;
  /** Decoded value (expo-camera `data`). */
  data: string;
  /** Android only: ML Kit raw value, which preserves GS separators. Preferred when present. */
  raw?: string;
};

export type GtinExtraction =
  | { ok: true; gtin: string; format: SupportedBarcodeType }
  | { ok: false; reason: Gs1ErrorReason };

function normalizeType(type: string): string {
  return type.toLowerCase().replace(/[^a-z0-9]/g, '');
}

export function parseEan13(value: string): GtinExtraction {
  if (!/^[0-9]{13}$/.test(value)) {
    return { ok: false, reason: /^[0-9]+$/.test(value) && value.length < 13 ? 'truncated' : 'malformed' };
  }
  if (gtinCheckDigit(value.slice(0, 12)) !== Number(value[12])) return { ok: false, reason: 'check_digit' };
  return { ok: true, gtin: `0${value}`, format: 'ean13' };
}

/**
 * Turns one scanner callback into a canonical GTIN-14 — and nothing else. Expiry, batch and
 * serial values are dropped here so they never reach state, logs or the network.
 */
export function extractGtin(scan: ScanInput): GtinExtraction {
  const type = normalizeType(scan.type);
  if (type === 'ean13' || type === 'orggs1ean13') return parseEan13(scan.data.trim());
  if (type === 'datamatrix' || type === 'orgisodatamatrix') {
    const payload = scan.raw && scan.raw !== 'null' ? scan.raw : scan.data;
    const parsed = parseGs1ElementString(payload);
    return parsed.ok ? { ok: true, gtin: parsed.elements.gtin, format: 'datamatrix' } : parsed;
  }
  return { ok: false, reason: 'unsupported' };
}

/** User-facing Turkish explanation for an extraction failure (never echoes the payload). */
export function describeScanError(reason: Gs1ErrorReason): string {
  switch (reason) {
    case 'check_digit':
      return 'Kodun kontrol hanesi geçersiz. Kod hatalı basılmış veya yanlış okunmuş olabilir.';
    case 'truncated':
      return 'Kod eksik okundu. Kodu çerçevenin ortasına alıp tekrar deneyin.';
    case 'ambiguous':
      return 'Kodun alanları güvenilir biçimde ayrılamadı. Tahmin yürütmemek için kod kullanılmadı.';
    case 'no_gtin':
      return 'Kod okundu ancak ürün numarası (GTIN) içermiyor.';
    case 'unsupported':
      return 'Bu kod türü desteklenmiyor. Yalnızca GS1 Karekod (DataMatrix) ve EAN-13 barkodları okunur.';
    case 'empty':
    case 'malformed':
    default:
      return 'Kod yorumlanamadı. GS1 yapısına uymuyor.';
  }
}
