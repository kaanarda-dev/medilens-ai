/**
 * Route / deep-link parameter validation. Invalid values are rejected rather than passed to
 * the API (screens show an "invalid link" state).
 */
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function firstParam(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

export function parseUuid(value: string | string[] | undefined): string | null {
  const candidate = firstParam(value);
  return candidate && UUID.test(candidate) ? candidate.toLowerCase() : null;
}

export function parseEnum<T extends string>(value: string | string[] | undefined, allowed: readonly T[]): T | null {
  const candidate = firstParam(value);
  return candidate && (allowed as readonly string[]).includes(candidate) ? (candidate as T) : null;
}

/** Formats ISO dates as DD.MM.YYYY (Turkish convention) without time-zone shifts. */
export function formatDate(value: string | null | undefined): string | null {
  if (!value) return null;
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
  return match ? `${match[3]}.${match[2]}.${match[1]}` : null;
}

export function hostOf(url: string): string | null {
  const match = /^https?:\/\/([^/?#]+)/i.exec(url);
  return match ? match[1] : null;
}
