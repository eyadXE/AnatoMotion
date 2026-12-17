/** L7 content: organ manifests and part info (SPEC §8.1). Data-driven, no hard-coded organs. */

export type BodySystem =
  | 'cardiovascular'
  | 'nervous'
  | 'respiratory'
  | 'digestive'
  | 'urinary'
  | 'musculoskeletal';

export const SYSTEM_LABEL: Record<BodySystem, string> = {
  cardiovascular: 'Cardiovascular',
  nervous: 'Nervous',
  respiratory: 'Respiratory',
  digestive: 'Digestive',
  urinary: 'Urinary',
  musculoskeletal: 'Musculoskeletal',
};

export const SYSTEM_COLOR_VAR: Record<BodySystem, string> = {
  cardiovascular: '--sys-cardio',
  nervous: '--sys-nervous',
  respiratory: '--sys-resp',
  digestive: '--sys-digest',
  urinary: '--sys-urinary',
  musculoskeletal: '--sys-musculo',
};

export interface Organ {
  id: string;
  name: string;
  system: BodySystem;
  model: string | null; // null = placeholder mode
  placeholder?: string; // procedural placeholder id when `model` is missing
  thumb: string;
  defaultCamera: { distance: number; yaw: number; pitch: number };
  overview: string;
  /** Longest real-world dimension, in metres. Used by the AR view (item 3) to
   *  draw the organ at life size: a real heart is about 12 cm. */
  realSizeM?: number;
}

export interface InfoContent {
  name: string;
  latin?: string;
  system: BodySystem;
  overview: string;
  structure: string[];
  function: string[];
  clinical: string[];
  sources: string[];
  reviewedBy: string | null;
}

export interface OrganOverview extends InfoContent {
  parts: string[];
}

export interface Part extends InfoContent {
  id: string;
  meshNames: string[];
  related: string[];
  /** Outer layer that hides inner parts; drawn see-through in "Show inside" view. */
  shell?: boolean;
}

export interface OrganContent {
  organ: Organ;
  overview: OrganOverview;
  parts: Part[];
  byMesh: Map<string, Part>;
}

const BASE = `${import.meta.env.BASE_URL}content/`;
const cache = new Map<string, Promise<OrganContent>>();
let organsPromise: Promise<Organ[]> | null = null;

async function json<T>(path: string): Promise<T> {
  const res = await fetch(BASE + path);
  if (!res.ok) throw new Error(`content ${path}: HTTP ${res.status}`);
  return (await res.json()) as T;
}

export function contentUrl(path: string): string {
  return BASE + path;
}

export function loadOrgans(): Promise<Organ[]> {
  organsPromise ??= json<Organ[]>('organs.json');
  return organsPromise;
}

export function loadOrgan(id: string): Promise<OrganContent> {
  let p = cache.get(id);
  if (!p) {
    p = (async () => {
      const organs = await loadOrgans();
      const organ = organs.find((o) => o.id === id);
      if (!organ) throw new Error(`unknown organ ${id}`);
      const overview = await json<OrganOverview>(organ.overview);
      const parts = await Promise.all(overview.parts.map((pid) => json<Part>(`parts/${organ.id}/${pid}.json`)));
      const byMesh = new Map<string, Part>();
      for (const part of parts) for (const m of part.meshNames) byMesh.set(m, part);
      return { organ, overview, parts, byMesh };
    })();
    cache.set(id, p);
  }
  return p;
}
