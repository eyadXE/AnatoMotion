/**
 * L4 InteractionManager (SPEC §4, §6.3): hit-testing, hover, dwell, cooldown,
 * magnetism and select dispatch for every on-screen target.
 *
 * - P2 dwell: cursor on the same target for `dwellMs` with < 18 px drift.
 * - G1 pinch-tap: instant select of the hovered target.
 * - G6 thumbs-up: confirms the hovered target if it allows it (dialogs, calibration).
 * - After any select: 400 ms cooldown, and the cursor must leave that target
 *   before it can dwell-select it again (no "Midas touch"). It must also have
 *   *moved*: whatever a selection brings up under a resting pen - the next quiz
 *   question, a dialog - is not chosen until the person points at it.
 * - Magnetism: within 24 px of a target edge the cursor eases 30 % toward its centre.
 * - Pointer lost: hover and dwell reset, so nothing is selected by accident.
 * - Layers: while a modal (pause, confirm) is open only its targets are live.
 * - Pick targets (the 3D canvas) resolve a sub-target (a part) under the cursor,
 *   with 120 ms hysteresis so labels don't flicker.
 */

export type SelectMethod = 'dwell' | 'pinch_tap' | 'thumbs_up';

export interface Rect {
  left: number;
  top: number;
  right: number;
  bottom: number;
}

export interface TargetOptions {
  id: string;
  onSelect?: (method: SelectMethod, sub: string | null) => void;
  onHover?: (hovering: boolean, sub: string | null) => void;
  disabled?: boolean;
  /** Overrides the global dwell time; Infinity = no dwell (pinch-tap only). */
  dwellMs?: number;
  /** Destructive actions need 1.5x the dwell time. */
  destructive?: boolean;
  magnetism?: boolean;
  /** Thumbs-up confirms this target while hovered. */
  thumbsUp?: boolean;
  /** Modal layer: only targets on the highest registered layer are live. */
  layer?: number;
  /** Sub-target resolver for canvases: returns a part id under (x, y), or null. */
  pick?: (x: number, y: number) => string | null;
  /** For pick targets: allow dwell on sub-targets (default true). Empty space is never dwell-selected. */
  dwellSubs?: boolean;
}

export type CursorMode = 'idle' | 'over' | 'dwelling' | 'disabled';

export interface CursorState {
  x: number;
  y: number;
  visible: boolean;
  mode: CursorMode;
  progress: number; // 0..1 dwell progress
  hoverId: string | null;
  hoverSub: string | null;
}

export interface SelectEvent {
  targetId: string;
  sub: string | null;
  method: SelectMethod;
  dwellMs: number;
}

interface Entry {
  opts: TargetOptions;
  rect: () => Rect | null;
}

export const DRIFT_PX = 18;
export const COOLDOWN_MS = 400;
/** How far the cursor must travel after a select before holding still counts again. */
export const REARM_PX = 48;
export const MAGNET_PX = 24;
export const MAGNET_STRENGTH = 0.3;
export const PICK_HYSTERESIS_MS = 120;

const key = (id: string, sub: string | null) => (sub === null ? id : `${id}::${sub}`);

export class InteractionManager {
  dwellMs = 800;
  private targets = new Map<string, Entry>();
  private raw: { x: number; y: number } | null = null;
  private cursor = { x: 0, y: 0 };
  private hover: { id: string; sub: string | null } | null = null;
  private pendingSub: { sub: string | null; since: number } | null = null;
  private dwellStart: number | null = null;
  private dwellOrigin = { x: 0, y: 0 };
  private dwellElapsed = 0;
  private lastTick = 0;
  private cooldownUntil = 0;
  private mustLeave: string | null = null; // key of the last selected target
  private restingAt: { x: number; y: number } | null = null; // where the last select happened
  private listeners = new Set<(s: CursorState) => void>();
  private selectListeners = new Set<(e: SelectEvent) => void>();
  private state: CursorState = { x: 0, y: 0, visible: false, mode: 'idle', progress: 0, hoverId: null, hoverSub: null };

  constructor(private readonly now: () => number = () => performance.now()) {}

  // ---- registration ------------------------------------------------------

  register(opts: TargetOptions, rect: () => Rect | null): () => void {
    this.targets.set(opts.id, { opts, rect });
    return () => {
      const cur = this.targets.get(opts.id);
      if (cur && cur.rect === rect) this.targets.delete(opts.id);
      if (this.hover?.id === opts.id) this.setHover(null);
    };
  }

  update(id: string, opts: TargetOptions): void {
    const e = this.targets.get(id);
    if (e) e.opts = opts;
  }

  subscribe(cb: (s: CursorState) => void): () => void {
    this.listeners.add(cb);
    cb(this.state);
    return () => this.listeners.delete(cb);
  }

  onSelect(cb: (e: SelectEvent) => void): () => void {
    this.selectListeners.add(cb);
    return () => this.selectListeners.delete(cb);
  }

  get cursorState(): CursorState {
    return this.state;
  }

  // ---- input ---------------------------------------------------------------

  pointer(x: number, y: number): void {
    this.raw = { x, y };
    this.tick();
  }

  pointerLost(): void {
    this.raw = null;
    this.setHover(null);
    this.emit();
  }

  /** NDH pinch-tap: instant select of whatever is hovered (also empty space on pick targets). */
  pinchTap(): boolean {
    return this.selectHovered('pinch_tap', true);
  }

  /** NDH thumbs-up: confirms the hovered target if it opted in. */
  thumbsUp(): boolean {
    const e = this.hover && this.targets.get(this.hover.id);
    if (!e?.opts.thumbsUp) return false;
    return this.selectHovered('thumbs_up', false);
  }

  /** Advance hover and dwell. Call on every pointer update and every animation frame. */
  tick(): void {
    const t = this.now();
    const dt = this.lastTick ? t - this.lastTick : 0;
    this.lastTick = t;
    if (!this.raw) {
      this.emit();
      return;
    }
    const { x, y } = this.applyMagnetism(this.raw.x, this.raw.y);
    this.cursor = { x, y };
    if (this.restingAt && Math.hypot(x - this.restingAt.x, y - this.restingAt.y) > REARM_PX) this.restingAt = null;
    const hit = this.hitTest(x, y, t);
    this.setHover(hit);
    this.advanceDwell(t, dt);
    this.emit();
  }

  // ---- internals -------------------------------------------------------------

  private liveTargets(): Entry[] {
    let top = 0;
    for (const e of this.targets.values()) top = Math.max(top, e.opts.layer ?? 0);
    return [...this.targets.values()].filter((e) => (e.opts.layer ?? 0) === top);
  }

  private applyMagnetism(x: number, y: number): { x: number; y: number } {
    let best: { cx: number; cy: number; d: number } | null = null;
    for (const e of this.liveTargets()) {
      if (e.opts.magnetism === false || e.opts.pick || e.opts.disabled) continue;
      const r = e.rect();
      if (!r) continue;
      if (x >= r.left && x <= r.right && y >= r.top && y <= r.bottom) return { x, y }; // already inside one
      const dx = Math.max(r.left - x, 0, x - r.right);
      const dy = Math.max(r.top - y, 0, y - r.bottom);
      const d = Math.hypot(dx, dy);
      if (d <= MAGNET_PX && (!best || d < best.d)) best = { cx: (r.left + r.right) / 2, cy: (r.top + r.bottom) / 2, d };
    }
    if (!best) return { x, y };
    return { x: x + (best.cx - x) * MAGNET_STRENGTH, y: y + (best.cy - y) * MAGNET_STRENGTH };
  }

  private hitTest(x: number, y: number, t: number): { id: string; sub: string | null } | null {
    // Plain targets (buttons, also those drawn over a canvas) win over pick targets
    // (the canvas itself); among plain targets, later registrations sit on top.
    const live = this.liveTargets().reverse();
    live.sort((a, b) => Number(!!a.opts.pick) - Number(!!b.opts.pick));
    for (const e of live) {
      const r = e.rect();
      if (!r || x < r.left || x > r.right || y < r.top || y > r.bottom) continue;
      if (!e.opts.pick) return { id: e.opts.id, sub: null };
      const sub = e.opts.pick(x, y);
      // hysteresis: a new sub-target must be stable for 120 ms before hover moves to it
      const current = this.hover?.id === e.opts.id ? this.hover.sub : undefined;
      if (current !== undefined && sub !== current) {
        if (!this.pendingSub || this.pendingSub.sub !== sub) this.pendingSub = { sub, since: t };
        if (t - this.pendingSub.since < PICK_HYSTERESIS_MS) return { id: e.opts.id, sub: current };
      }
      this.pendingSub = null;
      return { id: e.opts.id, sub };
    }
    return null;
  }

  private setHover(next: { id: string; sub: string | null } | null): void {
    const prevKey = this.hover ? key(this.hover.id, this.hover.sub) : null;
    const nextKey = next ? key(next.id, next.sub) : null;
    if (prevKey === nextKey) return;
    if (this.hover) this.targets.get(this.hover.id)?.opts.onHover?.(false, this.hover.sub);
    this.hover = next;
    if (this.mustLeave && this.mustLeave !== nextKey) this.mustLeave = null;
    this.resetDwell();
    if (next) this.targets.get(next.id)?.opts.onHover?.(true, next.sub);
  }

  private dwellTimeFor(e: Entry): number {
    const base = e.opts.dwellMs ?? this.dwellMs;
    return e.opts.destructive ? base * 1.5 : base;
  }

  private canDwell(e: Entry, t: number): boolean {
    if (e.opts.disabled || !e.opts.onSelect) return false;
    if (!Number.isFinite(this.dwellTimeFor(e))) return false;
    if (e.opts.pick && (this.hover?.sub === null || e.opts.dwellSubs === false)) return false;
    if (t < this.cooldownUntil || this.restingAt) return false;
    if (this.hover && this.mustLeave === key(this.hover.id, this.hover.sub)) return false;
    return true;
  }

  private resetDwell(): void {
    this.dwellStart = null;
    this.dwellElapsed = 0;
    this.dwellOrigin = { ...this.cursor };
  }

  private advanceDwell(t: number, dt: number): void {
    const e = this.hover && this.targets.get(this.hover.id);
    if (!e || !this.canDwell(e, t)) {
      this.dwellStart = null;
      this.dwellElapsed = 0;
      return;
    }
    if (Math.hypot(this.cursor.x - this.dwellOrigin.x, this.cursor.y - this.dwellOrigin.y) > DRIFT_PX) {
      this.dwellOrigin = { ...this.cursor };
      this.dwellElapsed = 0;
      this.dwellStart = t;
      return;
    }
    if (this.dwellStart === null) {
      this.dwellStart = t;
      this.dwellOrigin = { ...this.cursor };
    } else {
      this.dwellElapsed += dt;
    }
    if (this.dwellElapsed >= this.dwellTimeFor(e)) this.selectHovered('dwell', false);
  }

  private selectHovered(method: SelectMethod, allowEmpty: boolean): boolean {
    const t = this.now();
    if (!this.hover || !this.raw) return false;
    const e = this.targets.get(this.hover.id);
    if (!e || e.opts.disabled || !e.opts.onSelect) return false;
    if (t < this.cooldownUntil) return false;
    if (e.opts.pick && this.hover.sub === null && !allowEmpty) return false;
    const dwellMs = method === 'dwell' ? this.dwellTimeFor(e) : 0;
    const { id, sub } = this.hover;
    this.cooldownUntil = t + COOLDOWN_MS;
    this.mustLeave = key(id, sub);
    this.restingAt = { ...this.cursor };
    this.dwellStart = null;
    this.dwellElapsed = 0;
    e.opts.onSelect(method, sub);
    for (const cb of this.selectListeners) cb({ targetId: id, sub, method, dwellMs });
    return true;
  }

  private emit(): void {
    const e = this.hover && this.targets.get(this.hover.id);
    let mode: CursorMode = 'idle';
    let progress = 0;
    if (e) {
      if (e.opts.disabled) mode = 'disabled';
      else if (e.opts.pick && this.hover?.sub === null) mode = 'idle';
      else {
        const total = this.dwellTimeFor(e);
        progress = Number.isFinite(total) && total > 0 ? Math.min(1, this.dwellElapsed / total) : 0;
        mode = progress > 0 ? 'dwelling' : 'over';
      }
    }
    const next: CursorState = {
      x: this.cursor.x,
      y: this.cursor.y,
      visible: this.raw !== null,
      mode,
      progress,
      hoverId: this.hover?.id ?? null,
      hoverSub: this.hover?.sub ?? null,
    };
    const s = this.state;
    if (
      s.x === next.x && s.y === next.y && s.visible === next.visible && s.mode === next.mode &&
      s.progress === next.progress && s.hoverId === next.hoverId && s.hoverSub === next.hoverSub
    ) return;
    this.state = next;
    for (const cb of this.listeners) cb(next);
  }
}

export const interaction = new InteractionManager();
