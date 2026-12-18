/** L4 input model (SPEC §6.3). Features only ever see these semantic events. */

export type GestureName =
  | 'pinch_tap'
  | 'pinch_hold'
  | 'grab'
  | 'thumbs_up'
  /** G7 (Phase IV item 2): open, fist, open - the gesture route to your modules. */
  | 'hand_pump'
  /** G8: hold up this many fingers to pick that option. Thumb folded in. */
  | 'fingers_1'
  | 'fingers_2'
  | 'fingers_3'
  | 'fingers_4';

export type GesturePhase = 'start' | 'progress' | 'end' | 'cancel';

/**
 * Strokes drawn in the air and recognised by $1 (Phase IV item 5).
 * `pen` strokes are drawn with the tracked object, `hand` strokes with the
 * skeleton.
 */
export type StrokeName = 'circle' | 'check' | 'cross' | 'question' | 'sweep_right' | 'sweep_left';

export type InputEvent =
  | { kind: 'pointer'; x: number; y: number; src: 'pen' | 'finger'; conf: number }
  | { kind: 'pointerLost' }
  | { kind: 'gesture'; name: GestureName; phase: GesturePhase; progress?: number }
  | { kind: 'continuous'; zoomDelta: number; rotate: { dx: number; dy: number }; scroll: number }
  | { kind: 'action'; name: StrokeName; source: 'pen' | 'hand'; score: number };

export interface InputAdapter {
  connect(): void;
  disconnect(): void;
  on(cb: (e: InputEvent) => void): () => void;
}
