import { useEffect, useRef } from 'react';
import { drawHeatmap, type Heatmap, type HeatmapData } from '../core/heatmap';
import s from './shell.module.css';

const LABELS: Record<string, string> = {
  model: 'the 3D model',
  panel: 'the reading panel',
  legend: 'the gesture legend',
  topbar: 'the top bar',
};

/**
 * An attention heatmap, with the numbers the report quotes (Phase IV item 8).
 *
 * The picture is the familiar red-yellow overlay; the line underneath is what
 * is actually useful - "62 % of attention on the 3D model, 24 % on the reading
 * panel, 3 % on the gesture legend" is evidence about the design, where the
 * picture alone is decoration.
 */
export function HeatmapView({
  data,
  width = 320,
  height = 180,
  caption,
}: {
  data: HeatmapData | Heatmap | null | undefined;
  width?: number;
  height?: number;
  caption?: string;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    if (canvas.current && data) drawHeatmap(canvas.current, data);
  }, [data]);

  if (!data) return <p className={s.heatmapEmpty}>No attention recorded.</p>;

  const regions = 'regions' in data ? data.regions : {};
  const total = Object.values(regions ?? {}).reduce((a, b) => a + b, 0);
  const shares = Object.entries(regions ?? {})
    .map(([name, seconds]) => [name, total > 0 ? seconds / total : 0] as const)
    .sort((a, b) => b[1] - a[1]);

  return (
    <figure className={s.heatmap}>
      <canvas ref={canvas} width={width} height={height} className={s.heatmapCanvas} />
      <figcaption className={s.heatmapCaption}>
        {caption && <b>{caption} </b>}
        {shares.length > 0
          ? shares
              .slice(0, 3)
              .map(([name, share]) => `${Math.round(share * 100)}% on ${LABELS[name] ?? name}`)
              .join(' · ')
          : 'No attention recorded yet.'}
      </figcaption>
    </figure>
  );
}
