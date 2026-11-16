/**
 * GS1 GTIN validation, mirroring the backend (app/services/medications/identifiers.py):
 * GTIN-8/12/13/14, digits only, valid mod-10 check digit, canonicalized to 14 digits.
 * Client-side validation gives instant feedback; the backend validates again.
 */
export type GtinResult = { ok: true; value: string } | { ok: false; message: string };

export function gtinCheckDigit(body: string): number {
  const digits = body.split('').reverse();
  const total = digits.reduce((sum, digit, index) => sum + Number(digit) * (index % 2 === 0 ? 3 : 1), 0);
  return (10 - (total % 10)) % 10;
}

export function normalizeGtin(input: string): GtinResult {
  const value = input.trim();
  if (!/^[0-9]+$/.test(value)) return { ok: false, message: 'GTIN yalnızca rakamlardan oluşmalıdır.' };
  if (![8, 12, 13, 14].includes(value.length)) {
    return { ok: false, message: 'GTIN 8, 12, 13 veya 14 haneli olmalıdır.' };
  }
  if (gtinCheckDigit(value.slice(0, -1)) !== Number(value.slice(-1))) {
    return { ok: false, message: 'GTIN kontrol hanesi geçersiz.' };
  }
  return { ok: true, value: value.padStart(14, '0') };
}
