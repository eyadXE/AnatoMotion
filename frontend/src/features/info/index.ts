import type { ComponentType } from 'react';
import type { FeatureModule } from '../../core/registry';
import { ClinicalTab, FunctionTab, OverviewTab, StructureTab } from './tabs';

const c = (x: unknown) => x as ComponentType<Record<string, unknown>>;

/** Registers the four info tabs in the `viewer.info.tabs` slot. "Ask AI" (Phase II) adds a fifth here. */
export const infoModule: FeatureModule = {
  id: 'info',
  panels: [
    { slot: 'viewer.info.tabs', id: 'overview', label: 'Overview', order: 1, component: c(OverviewTab) },
    { slot: 'viewer.info.tabs', id: 'structure', label: 'Structure', order: 2, component: c(StructureTab) },
    { slot: 'viewer.info.tabs', id: 'function', label: 'Function', order: 3, component: c(FunctionTab) },
    { slot: 'viewer.info.tabs', id: 'clinical', label: 'Clinical', order: 4, component: c(ClinicalTab) },
  ],
};
