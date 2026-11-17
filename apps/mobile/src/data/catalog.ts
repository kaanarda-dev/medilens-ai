/**
 * Catalogue data source selection.
 *
 * - 'api'  → the real backend (src/api/medilensApi.ts). Empty databases produce empty
 *            results; mock data is never substituted.
 * - 'demo' → the fictional in-memory catalogue (src/data/demo/), always labelled as demo.
 */
import { createContext, useContext } from 'react';

import { medilensApi } from '@/api/medilensApi';
import type { MedilensApi } from '@/api/medilensApi';
import { demoCatalog } from '@/data/demo/demoCatalog';
import type { DataMode } from '@/settings/SettingsProvider';

/** Catalogue reads only; the assistant endpoint is API-only and never part of the demo source. */
export type CatalogSource = Omit<MedilensApi, 'askAssistant'> & { mode: DataMode };

export const apiCatalog: CatalogSource = { ...medilensApi, mode: 'api' };

export type CatalogSources = Record<DataMode, CatalogSource>;

/** Tests replace the sources with explicit mocks through this context. */
export const CatalogContext = createContext<CatalogSources>({ api: apiCatalog, demo: demoCatalog });

export function useCatalog(mode: DataMode): CatalogSource {
  return useContext(CatalogContext)[mode];
}

export function parseDataMode(value: unknown): DataMode | null {
  return value === 'api' || value === 'demo' ? value : null;
}
