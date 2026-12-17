/**
 * Attention heatmap accumulation in the browser (Phase IV item 8).
 *
 * Gaze points arrive about ten times a second. They are added into a coarse
 * grid here rather than streamed anywhere: what gets saved at the end of a
 * session is the grid, not a recording of where someone looked moment by
 * moment. That is both much smaller and much less intrusive.
 *
 * The grid is deliberately coarse (64 x 36). Webcam gaze is good to roughly a
 * hand's width on screen, and a finer grid would imply an accuracy that does
 * not exist.
 */
import type { FaceMsg } from '../input/protocol';

export const GRID_W = 64;
export const GRID_H = 36;

export interface HeatmapData {
  width: number;
  height: number;
  grid: number[];
  regions: Record<string, number>;
  parts: Record<string, number>;
  samples: number;
}

/** Transparent → blue → green → yellow → red. */
const RAMP: [number, [number, number, number, number]][] = [
  [0.0, [0, 0, 0, 0]],
  [0.25, [49, 130, 189, 90]],
  [0.5, [49, 189, 128, 150]],
  [0.75, [250, 204, 21, 200]],
  [1.0, [244, 63, 94, 235]],
];

export class Heatmap {
  readonly grid = new Float64Array(GRID_W * GRID_H);
  readonly regions: Record<string, number> = {};
  readonly parts: Record<string, number> = {};
  samples = 0;
  private lastAt: number | null = null;

  /** Add one gaze sample. `part` is the structure under the gaze, if any. */
  add(x: number, y: number, dt: number, region?: string | null, part?: string | null): void {
    if (!(x >= 0 && x <= 1 && y >= 0 && y <= 1) || dt <= 0) return;
    const col = Math.min(GRID_W - 1, Math.floor(x * GRID_W));
    const row = Math.min(GRID_H - 1, Math.floor(y * GRID_H));
    const index = row * GRID_W + col;
    this.grid[index] = (this.grid[index] ?? 0) + dt;
    this.samples += 1;
    if (region) this.regions[region] = (this.regions[region] ?? 0) + dt;
    if (part) this.parts[part] = (this.parts[part] ?? 0) + dt;
  }

  /** Feed a face message; the time since the previous one is the dwell. */
  observe(msg: FaceMsg, part?: string | null): void {
    const now = performance.now();
    const dt = this.lastAt === null ? 0.1 : Math.min(0.5, (now - this.lastAt) / 1000);
    this.lastAt = now;
    if (msg.gaze) this.add(msg.gaze.x, msg.gaze.y, dt, msg.gaze.region, part);
  }

  reset(): void {
    this.grid.fill(0);
    for (const k of Object.keys(this.regions)) delete this.regions[k];
    for (const k of Object.keys(this.parts)) delete this.parts[k];
    this.samples = 0;
    this.lastAt = null;
  }

  get totalSeconds(): number {
    let total = 0;
    for (const v of this.grid) total += v;
    return total;
  }

  /** Fraction of attention per region — the number the report quotes. */
  shares(): Record<string, number> {
    const total = Object.values(this.regions).reduce((a, b) => a + b, 0);
    if (total <= 0) return {};
    return Object.fromEntries(
      Object.entries(this.regions).map(([k, v]) => [k, Math.round((v / total) * 1000) / 1000]),
    );
  }

  toJSON(): HeatmapData {
    return {
      width: GRID_W,
      height: GRID_H,
      grid: Array.from(this.grid, (v) => Math.round(v * 1000) / 1000),
      regions: { ...this.regions },
      parts: { ...this.parts },
      samples: this.samples,
    };
  }
}

/** Gaussian blur, separable: rows then columns. */
function blur(grid: ArrayLike<number>, sigma = 1.6): Float64Array {
  const radius = Math.max(1, Math.ceil(sigma * 3));
  const kernel: number[] = [];
  let sum = 0;
  for (let i = -radius; i <= radius; i++) {
    const v = Math.exp(-(i * i) / (2 * sigma * sigma));
    kernel.push(v);
    sum += v;
  }
  for (let i = 0; i < kernel.length; i++) kernel[i] = (kernel[i] ?? 0) / sum;

  const pass1 = new Float64Array(GRID_W * GRID_H);
  for (let r = 0; r < GRID_H; r++) {
    for (let c = 0; c < GRID_W; c++) {
      let acc = 0;
      for (let k = -radius; k <= radius; k++) {
        const cc = Math.min(GRID_W - 1, Math.max(0, c + k));
        acc += (grid[r * GRID_W + cc] ?? 0) * (kernel[k + radius] ?? 0);
      }
      pass1[r * GRID_W + c] = acc;
    }
  }
  const pass2 = new Float64Array(GRID_W * GRID_H);
  for (let r = 0; r < GRID_H; r++) {
    for (let c = 0; c < GRID_W; c++) {
      let acc = 0;
      for (let k = -radius; k <= radius; k++) {
        const rr = Math.min(GRID_H - 1, Math.max(0, r + k));
        acc += (pass1[rr * GRID_W + c] ?? 0) * (kernel[k + radius] ?? 0);
      }
      pass2[r * GRID_W + c] = acc;
    }
  }
  return pass2;
}

function rampColor(t: number): [number, number, number, number] {
  for (let i = 1; i < RAMP.length; i++) {
    const [stop, color] = RAMP[i]!;
    const [prevStop, prevColor] = RAMP[i - 1]!;
    if (t <= stop) {
      const f = stop === prevStop ? 0 : (t - prevStop) / (stop - prevStop);
      return [0, 1, 2, 3].map((c) => Math.round((prevColor[c] ?? 0) + ((color[c] ?? 0) - (prevColor[c] ?? 0)) * f)) as [
        number,
        number,
        number,
        number,
      ];
    }
  }
  return RAMP[RAMP.length - 1]![1];
}

/** Draw a heatmap into a canvas, scaled up and smoothed. */
export function drawHeatmap(canvas: HTMLCanvasElement, data: HeatmapData | Heatmap): void {
  const grid = data instanceof Heatmap ? data.grid : Float64Array.from(data.grid ?? []);
  const ctx = canvas.getContext('2d');
  if (!ctx || grid.length !== GRID_W * GRID_H) return;

  const smoothed = blur(grid);
  let peak = 0;
  for (const v of smoothed) peak = Math.max(peak, v);

  const image = ctx.createImageData(GRID_W, GRID_H);
  for (let i = 0; i < GRID_W * GRID_H; i++) {
    const [r, g, b, a] = rampColor(peak > 0 ? (smoothed[i] ?? 0) / peak : 0);
    image.data[i * 4] = r;
    image.data[i * 4 + 1] = g;
    image.data[i * 4 + 2] = b;
    image.data[i * 4 + 3] = a;
  }

  // Draw the small grid, then scale it up smoothly to the canvas size.
  const small = document.createElement('canvas');
  small.width = GRID_W;
  small.height = GRID_H;
  small.getContext('2d')?.putImageData(image, 0, 0);
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.imageSmoothingEnabled = true;
  ctx.drawImage(small, 0, 0, canvas.width, canvas.height);
}

/** The session's heatmap. One per page load, reset when a session starts. */
export const sessionHeatmap = new Heatmap();
