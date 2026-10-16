/**
 * Feature module registry (SPEC §6.4). Each feature folder exports one
 * FeatureModule; adding a feature = a folder + one line in features/index.ts.
 */
import type { ComponentType } from 'react';
import type { RouteName } from './store';

export interface RouteDef {
  name: RouteName;
  component: ComponentType;
}

export interface PanelDef {
  slot: SlotName;
  id: string;
  label: string;
  order?: number;
  component: ComponentType<Record<string, unknown>>;
}

export type SlotName = 'viewer.info.tabs' | 'viewer.toolbar' | 'home.menu' | 'pause.menu' | 'settings.sections';

export interface AppContext {
  // Kept minimal on purpose (SPEC §6.4). Features import the store, logger and content modules directly.
  version: 1;
}

export interface FeatureModule {
  id: string;
  routes?: RouteDef[];
  panels?: PanelDef[];
  init?(ctx: AppContext): void | Promise<void>;
}

const modules: FeatureModule[] = [];

export function registerModules(list: FeatureModule[]): void {
  for (const m of list) {
    if (modules.some((x) => x.id === m.id)) continue;
    modules.push(m);
    void m.init?.({ version: 1 });
  }
}

export function routeComponent(name: RouteName): ComponentType | null {
  for (const m of modules) {
    const r = m.routes?.find((x) => x.name === name);
    if (r) return r.component;
  }
  return null;
}

export function slot(name: SlotName): PanelDef[] {
  return modules
    .flatMap((m) => m.panels ?? [])
    .filter((p) => p.slot === name)
    .sort((a, b) => (a.order ?? 0) - (b.order ?? 0));
}
