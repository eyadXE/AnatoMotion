import { beforeEach, describe, expect, it, vi } from 'vitest';
import * as logger from './logger';
import { beginRoute, cancelRoute, completeRoute } from './routeTiming';

/**
 * These events are the measurement for item 2: how long it takes to reach a
 * module by gesture versus by showing an object. If they are wrong or missing,
 * the comparison cannot be made at all.
 */
describe('timing the two routes to a module', () => {
  let logged: Record<string, unknown>[];

  beforeEach(() => {
    logged = [];
    vi.spyOn(logger, 'log').mockImplementation((e) => void logged.push(e as Record<string, unknown>));
    cancelRoute();
  });

  it('records which route was taken, and how long it took', () => {
    beginRoute('gesture');
    completeRoute('heart');
    expect(logged[0]).toMatchObject({ event: 'route_start', method: 'gesture' });
    expect(logged[1]).toMatchObject({ event: 'route_open', method: 'gesture', module: 'heart' });
    expect(logged[1]!.ms).toBeGreaterThanOrEqual(0);
  });

  it('keeps the two routes apart', () => {
    beginRoute('object');
    completeRoute('brain');
    expect(logged[1]).toMatchObject({ method: 'object', module: 'brain' });
  });

  it('measures from the start of the route, not from the page load', () => {
    const now = vi.spyOn(performance, 'now');
    now.mockReturnValue(1000);
    beginRoute('gesture');
    now.mockReturnValue(3500);
    completeRoute('lungs');
    expect(logged[1]!.ms).toBe(2500);
    now.mockRestore();
  });

  it('does not attribute a wandering user to the last route used', () => {
    // Someone who arrives at a module without starting a route has no elapsed
    // time worth reporting, and crediting it to "gesture" would be a lie.
    beginRoute('gesture');
    cancelRoute();
    completeRoute('kidney');
    const open = logged.find((e) => e.event === 'route_open')!;
    expect(open).toMatchObject({ method: 'pointer', module: 'kidney', ms: 0 });
  });

  it('does not carry a finished route into the next one', () => {
    beginRoute('gesture');
    completeRoute('heart');
    completeRoute('liver');
    const opens = logged.filter((e) => e.event === 'route_open');
    expect(opens[1]).toMatchObject({ method: 'pointer', ms: 0 });
  });
});
