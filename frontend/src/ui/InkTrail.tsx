import { useEffect, useRef, useState } from 'react';
import { log } from '../core/logger';
import { useApp } from '../core/store';
import { interaction, onInput } from '../input';
import { activeStrokeNames, strokeLabel, subscribeBindings } from '../input/bindings';
import type { StrokeName } from '../input/types';
import s from './InkTrail.module.css';

/**
 * The pen leaves ink while a screen is listening for air-drawn strokes (item 5).
 *
 * Drawing in the air with nothing to see is drawing with your eyes shut: you
 * cannot tell how big the circle was, whether it closed, or whether the camera
 * saw all of it. So the last moments of the pen's path are drawn, fading, and
 * the result is shown where you drew it: the shape's symbol in green when it
 * was recognised, and a hint when it nearly was.
 *
 * Only on screens that listen for a pen shape - in the viewer, once ✎ is on -
 * so the ink never appears where drawing would do nothing.
 */
const TRAIL_MS = 1600;
const RESULT_MS = 1400;

export const STROKE_LOOK: Record<StrokeName, { symbol: string; word: string }> = {
  circle: { symbol: '◯', word: 'circle' },
  check: { symbol: '✓', word: 'tick' },
  cross: { symbol: '✗', word: 'cross' },
  question: { symbol: '?', word: 'question mark' },
  sweep_left: { symbol: '←', word: 'sweep left' },
  sweep_right: { symbol: '→', word: 'sweep right' },
};

/** Does this screen listen for shapes drawn with the pen? Sweeps are the hand's, and leave no ink. */
function drawsWithPen(): boolean {
  return activeStrokeNames().some((name) => !name.startsWith('sweep'));
}

export function InkTrail() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [listening, setListening] = useState(drawsWithPen);
  const [result, setResult] = useState<{ text: string; ok: boolean; x: number; y: number; at: number } | null>(null);
  const flashUntil = useRef(0);
  const showToast = useApp((st) => st.showToast);

  useEffect(() => subscribeBindings(() => setListening(drawsWithPen())), []);

  // What the recognizer made of it, and the session log, whatever the screen.
  useEffect(
    () =>
      onInput((e) => {
        if (e.kind !== 'action') return;
        log({ event: 'stroke', name: e.name, source: e.source, score: e.score, accepted: e.accepted !== false });
        const label = strokeLabel(e.name);
        if (!label) return; // not one this screen uses
        const look = STROKE_LOOK[e.name];
        const c = interaction.cursorState;
        if (e.accepted === false) {
          showToast(
            e.source === 'hand'
              ? `Almost: that looked a little like a ${look.word}. Sweep your open hand further and quicker, level with the floor.`
              : `Almost: that looked a little like a ${look.symbol} ${look.word}. Draw it bigger and in one go, then hold the pen still.`,
          );
          return;
        }
        flashUntil.current = performance.now() + RESULT_MS;
        setResult({ text: `${look.symbol}  ${label}`, ok: true, x: c.x, y: c.y, at: performance.now() });
      }),
    [showToast],
  );

  useEffect(() => {
    if (!result) return;
    const id = window.setTimeout(() => setResult(null), RESULT_MS);
    return () => window.clearTimeout(id);
  }, [result]);

  useEffect(() => {
    if (!listening) return;
    const el = canvas.current;
    const ctx = el?.getContext('2d');
    if (!el || !ctx) return;
    const trail: { x: number; y: number; t: number }[] = [];
    const off = interaction.subscribe((c) => {
      if (!c.visible) trail.length = 0;
      else trail.push({ x: c.x, y: c.y, t: performance.now() });
    });
    let raf = 0;
    const draw = () => {
      const now = performance.now();
      if (el.width !== window.innerWidth || el.height !== window.innerHeight) {
        el.width = window.innerWidth;
        el.height = window.innerHeight;
      }
      while (trail.length && now - trail[0]!.t > TRAIL_MS) trail.shift();
      ctx.clearRect(0, 0, el.width, el.height);
      const ok = now < flashUntil.current;
      ctx.lineCap = ctx.lineJoin = 'round';
      for (let i = 1; i < trail.length; i++) {
        const a = trail[i - 1]!;
        const b = trail[i]!;
        const fade = 1 - (now - b.t) / TRAIL_MS;
        ctx.strokeStyle = ok ? `rgba(34, 197, 94, ${fade})` : `rgba(45, 212, 191, ${0.85 * fade})`;
        ctx.lineWidth = 3 + 5 * fade;
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
      }
      raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
    return () => {
      off();
      cancelAnimationFrame(raf);
      ctx.clearRect(0, 0, el.width, el.height);
    };
  }, [listening]);

  return (
    <>
      {listening && <canvas ref={canvas} className={s.ink} aria-hidden data-testid="ink" />}
      {result && (
        <div className={s.result} style={{ left: result.x, top: result.y }} role="status" data-testid="stroke-result">
          {result.text}
        </div>
      )}
    </>
  );
}
