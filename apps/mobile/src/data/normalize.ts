/**
 * Search-key normalization, consistent with the backend (app/services/medications/
 * normalization.py): Turkish letters folded to ASCII, accents removed, lower-case,
 * whitespace collapsed.
 */
const TURKISH_FOLD: Record<string, string> = {
  İ: 'i',
  I: 'i',
  ı: 'i',
  Ş: 's',
  ş: 's',
  Ğ: 'g',
  ğ: 'g',
  Ü: 'u',
  ü: 'u',
  Ö: 'o',
  ö: 'o',
  Ç: 'c',
  ç: 'c',
};

export function normalizeSearchText(value: string): string {
  const folded = Array.from(value, (char) => TURKISH_FOLD[char] ?? char).join('');
  return folded
    .normalize('NFKD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
    .toLowerCase();
}
