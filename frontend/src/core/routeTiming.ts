/**
 * How long it took to reach a module, and by which route (Phase IV item 2).
 *
 * Two routes lead to the same place, and the experiment compares them:
 *
 * * **gesture** - open, close and open your hand; the modules list appears;
 *   point at the one you want. Several steps.
 * * **object** - hold the organ's card up to the camera; that module opens
 *   straight away. One step.
 *
 * Both write a `route_open` event carrying the elapsed milliseconds, so the
 * comparison can be read out of the session log instead of timed with a
 * stopwatch. `pointer` is the ordinary route - buttons - and is logged too, as
 * the baseline both are being compared against.
 */
import { log } from './logger';

export type RouteMethod = 'gesture' | 'object' | 'pointer';

let startedAt: number | null = null;
let method: RouteMethod = 'pointer';

/** The user has begun heading for a module, this way. */
export function beginRoute(how: RouteMethod): void {
  startedAt = performance.now();
  method = how;
  log({ event: 'route_start', method: how });
}

/**
 * A module has opened. Reports the time since the route began.
 *
 * If no route was started - the user wandered in from somewhere else - the
 * elapsed time is meaningless, so it is reported as 0 and marked `pointer`
 * rather than attributed to whichever route happened to run last.
 */
export function completeRoute(module: string): void {
  const ms = startedAt === null ? 0 : Math.round(performance.now() - startedAt);
  log({ event: 'route_open', method: startedAt === null ? 'pointer' : method, module, ms });
  startedAt = null;
}

/** The route was abandoned (went back, signed out). */
export function cancelRoute(): void {
  startedAt = null;
}
