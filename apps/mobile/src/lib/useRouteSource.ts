import { parseDataMode } from '@/data/catalog';
import { firstParam } from '@/lib/params';
import { useSettings } from '@/settings/SettingsProvider';
import type { DataMode } from '@/settings/SettingsProvider';

/**
 * Data source of a detail screen: the explicit `source` route parameter (so demo records are
 * never looked up in the real API and vice versa), falling back to the current data mode.
 * Returns null for an invalid explicit value.
 */
export function useRouteSource(value: string | string[] | undefined): DataMode | null {
  const { settings } = useSettings();
  const raw = firstParam(value);
  if (raw === undefined) return settings.dataMode;
  return parseDataMode(raw);
}
