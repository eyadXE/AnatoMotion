/** L4 input model (SPEC §6.3). Features only ever see these semantic events. */

export type GestureName =
  | 'pinch_tap'
  | 'pinch_hold'
  | 'grab'
  | 'palm_hold'
  | 'swipe_right'
  | 'thumbs_up';

export type GesturePhase = 'start' | 'progress' | 'end' | 'cancel';

export type InputEvent =
  | { kind: 'pointer'; x: number; y: number; src: 'pen' | 'finger'; conf: number }
  | { kind: 'pointerLost' }
  | { kind: 'gesture'; name: GestureName; phase: GesturePhase; progress?: number }
  | { kind: 'continuous'; zoomDelta: number; rotate: { dx: number; dy: number }; scroll: number };

export interface InputAdapter {
  connect(): void;
  disconnect(): void;
  on(cb: (e: InputEvent) => void): () => void;
}
