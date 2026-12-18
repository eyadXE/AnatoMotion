import { describe, expect, it } from 'vitest';
import { GRID_H, GRID_W, Heatmap } from './heatmap';
import type { FaceMsg } from '../input/protocol';

function faceMsg(x: number, y: number, region: string | null = 'model'): FaceMsg {
  return {
    v: 1, type: 'face', ts: 0, present: true, expression: 'engaged', confidence: 0,
    perclos: 0, gaze: { x, y, region, onScreen: x >= 0 && x <= 1 && y >= 0 && y <= 1 }, gazeCalibrated: true,
  };
}

describe('accumulating attention', () => {
  it('starts empty', () => {
    const h = new Heatmap();
    expect(h.totalSeconds).toBe(0);
    expect(h.samples).toBe(0);
    expect(h.shares()).toEqual({});
  });

  it('adds time where the gaze was', () => {
    const h = new Heatmap();
    for (let i = 0; i < 10; i++) h.add(0.25, 0.5, 0.1, 'model');
    expect(h.totalSeconds).toBeCloseTo(1, 5);
    const index = Math.floor(0.5 * GRID_H) * GRID_W + Math.floor(0.25 * GRID_W);
    expect(h.grid[index]).toBeCloseTo(1, 5);
  });

  it('ignores points off the screen', () => {
    const h = new Heatmap();
    h.add(1.5, 0.5, 0.1);
    h.add(0.5, -0.1, 0.1);
    h.add(0.5, 0.5, 0);
    expect(h.samples).toBe(0);
  });

  it('keeps the corners inside the grid', () => {
    const h = new Heatmap();
    h.add(0, 0, 1);
    h.add(1, 1, 1);
    expect(h.grid[0]).toBe(1);
    expect(h.grid[GRID_W * GRID_H - 1]).toBe(1);
  });

  it('reports the region shares the report quotes', () => {
    const h = new Heatmap();
    for (let i = 0; i < 60; i++) h.add(0.3, 0.5, 0.1, 'model');
    for (let i = 0; i < 30; i++) h.add(0.8, 0.5, 0.1, 'panel');
    for (let i = 0; i < 10; i++) h.add(0.5, 0.95, 0.1, 'legend');
    const shares = h.shares();
    expect(shares.model).toBeCloseTo(0.6, 2);
    expect(shares.panel).toBeCloseTo(0.3, 2);
    expect(shares.legend).toBeCloseTo(0.1, 2);
  });

  it('counts time per anatomical part', () => {
    const h = new Heatmap();
    h.add(0.3, 0.5, 2, 'model', 'mitral_valve');
    h.add(0.3, 0.5, 1, 'model', 'aortic_valve');
    expect(h.toJSON().parts).toEqual({ mitral_valve: 2, aortic_valve: 1 });
  });

  it('takes the dwell from the gap between face messages', () => {
    const h = new Heatmap();
    h.observe(faceMsg(0.3, 0.5));
    h.observe(faceMsg(0.3, 0.5));
    expect(h.samples).toBe(2);
    expect(h.totalSeconds).toBeGreaterThan(0);
  });

  it('ignores a face message with no gaze in it', () => {
    const h = new Heatmap();
    h.observe({ ...faceMsg(0, 0), gaze: null });
    expect(h.samples).toBe(0);
  });

  it('serialises to a plain object and resets', () => {
    const h = new Heatmap();
    h.add(0.3, 0.4, 2, 'model', 'mitral_valve');
    const json = h.toJSON();
    expect(json.width).toBe(GRID_W);
    expect(json.height).toBe(GRID_H);
    expect(json.grid).toHaveLength(GRID_W * GRID_H);
    expect(json.samples).toBe(1);

    h.reset();
    expect(h.totalSeconds).toBe(0);
    expect(h.samples).toBe(0);
    expect(h.shares()).toEqual({});
  });

  it('caps a long gap so one pause does not dominate the map', () => {
    const h = new Heatmap();
    h.observe(faceMsg(0.3, 0.5));
    const before = h.totalSeconds;
    h.observe(faceMsg(0.3, 0.5));
    expect(h.totalSeconds - before).toBeLessThanOrEqual(0.5);
  });
});
