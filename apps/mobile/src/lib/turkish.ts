/**
 * Turkish-aware upper-casing. `textTransform: 'uppercase'` and `toUpperCase()` follow English
 * rules ("i" → "I"), which turns "Erişilebilirlik" into "ERIŞILEBILIRLIK". Turkish requires
 * "i" → "İ" and "ı" → "I".
 */
export function turkishUpperCase(value: string): string {
  return value.replace(/i/g, 'İ').replace(/ı/g, 'I').toUpperCase();
}
