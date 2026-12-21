import { beforeEach, describe, expect, it, vi } from 'vitest';
import { COOLDOWN_MS, InteractionManager, type Rect, type SelectMethod } from './InteractionManager';

const rect = (left: number, top: number, w: number, h: number): Rect => ({ left, top, right: left + w, bottom: top + h });

describe('InteractionManager', () => {
  let t: number;
  let im: InteractionManager;
  const advance = (ms: number, step = 16) => {
    for (let i = 0; i < ms; i += step) {
      t += step;
      im.tick();
    }
  };

  beforeEach(() => {
    t = 1000;
    im = new InteractionManager(() => t);
    im.dwellMs = 800;
  });

  it('dwell-selects after dwellMs on the same target', () => {
    const onSelect = vi.fn();
    im.register({ id: 'a', onSelect }, () => rect(100, 100, 200, 120));
    im.pointer(150, 150);
    advance(700);
    expect(onSelect).not.toHaveBeenCalled();
    expect(im.cursorState.mode).toBe('dwelling');
    advance(150);
    expect(onSelect).toHaveBeenCalledWith('dwell', null);
  });

  it('restarts the dwell when the cursor drifts more than 18 px', () => {
    const onSelect = vi.fn();
    im.register({ id: 'a', onSelect }, () => rect(0, 0, 400, 400));
    im.pointer(100, 100);
    advance(600);
    im.pointer(130, 100); // 30 px drift
    advance(600);
    expect(onSelect).not.toHaveBeenCalled();
    advance(250);
    expect(onSelect).toHaveBeenCalledTimes(1);
  });

  it('needs the cursor to leave the target before dwelling it again (no Midas touch)', () => {
    const onSelect = vi.fn();
    im.register({ id: 'a', onSelect }, () => rect(100, 100, 200, 120));
    im.pointer(150, 150);
    advance(900);
    advance(3000);
    expect(onSelect).toHaveBeenCalledTimes(1);
    im.pointer(600, 600); // leave
    advance(50);
    im.pointer(150, 150); // come back
    advance(900);
    expect(onSelect).toHaveBeenCalledTimes(2);
  });

  it('does not choose whatever appears under a pen that has not moved', () => {
    // Every quiz question brings new answer buttons. A pen resting where the
    // last answer was used to answer the next question, and the one after it.
    const first = vi.fn();
    const next = vi.fn();
    const remove = im.register({ id: 'answer', onSelect: first }, () => rect(100, 100, 400, 120));
    im.pointer(150, 150);
    advance(900);
    expect(first).toHaveBeenCalledTimes(1);

    remove(); // the next question, with a new button in the same place
    advance(50);
    im.register({ id: 'answer', onSelect: next }, () => rect(100, 100, 400, 120));
    im.pointer(156, 154); // a hand is never perfectly still
    advance(5000);
    expect(next).not.toHaveBeenCalled();

    im.pointer(300, 150); // pointing at it on purpose
    advance(50);
    advance(900);
    expect(next).toHaveBeenCalledTimes(1);
  });

  it('applies a 400 ms cooldown after any select', () => {
    const a = vi.fn();
    const b = vi.fn();
    im.register({ id: 'a', onSelect: a }, () => rect(0, 0, 100, 100));
    im.register({ id: 'b', onSelect: b }, () => rect(200, 0, 100, 100));
    im.pointer(50, 50);
    expect(im.pinchTap()).toBe(true);
    im.pointer(250, 50);
    expect(im.pinchTap()).toBe(false); // still cooling down
    t += COOLDOWN_MS;
    expect(im.pinchTap()).toBe(true);
    expect(a).toHaveBeenCalledWith('pinch_tap', null);
    expect(b).toHaveBeenCalledTimes(1);
  });

  it('never selects disabled targets and shows the disabled cursor', () => {
    const onSelect = vi.fn();
    im.register({ id: 'a', onSelect, disabled: true }, () => rect(0, 0, 100, 100));
    im.pointer(50, 50);
    advance(2000);
    expect(im.pinchTap()).toBe(false);
    expect(onSelect).not.toHaveBeenCalled();
    expect(im.cursorState.mode).toBe('disabled');
  });

  it('destructive targets need 1.5x the dwell time', () => {
    const onSelect = vi.fn();
    im.register({ id: 'exit', onSelect, destructive: true }, () => rect(0, 0, 200, 100));
    im.pointer(50, 50);
    advance(1000);
    expect(onSelect).not.toHaveBeenCalled();
    advance(300);
    expect(onSelect).toHaveBeenCalledTimes(1);
  });

  it('pulls the cursor toward a target within 24 px of its edge (magnetism)', () => {
    im.register({ id: 'a', onSelect: vi.fn() }, () => rect(100, 100, 120, 120));
    im.pointer(90, 160); // 10 px left of the edge
    expect(im.cursorState.x).toBeCloseTo(90 + (160 - 90) * 0.3);
    expect(im.cursorState.hoverId).toBe('a');
    im.pointer(50, 160); // 50 px away: no pull
    expect(im.cursorState.x).toBe(50);
    expect(im.cursorState.hoverId).toBeNull();
  });

  it('does not pull toward disabled targets', () => {
    im.register({ id: 'a', disabled: true, onSelect: vi.fn() }, () => rect(100, 100, 120, 120));
    im.pointer(90, 160);
    expect(im.cursorState.x).toBe(90);
  });

  it('resets dwell when tracking is lost, so nothing is selected by accident', () => {
    const onSelect = vi.fn();
    im.register({ id: 'a', onSelect }, () => rect(0, 0, 200, 200));
    im.pointer(50, 50);
    advance(700);
    im.pointerLost();
    advance(500);
    expect(onSelect).not.toHaveBeenCalled();
    expect(im.cursorState.visible).toBe(false);
    im.pointer(50, 50);
    advance(700);
    expect(onSelect).not.toHaveBeenCalled();
  });

  it('only targets on the top modal layer are live', () => {
    const under = vi.fn();
    const modal = vi.fn();
    im.register({ id: 'under', onSelect: under }, () => rect(0, 0, 400, 400));
    const off = im.register({ id: 'dialog', onSelect: modal, layer: 1 }, () => rect(500, 0, 100, 100));
    im.pointer(50, 50);
    expect(im.pinchTap()).toBe(false);
    off();
    t += COOLDOWN_MS;
    im.pointer(51, 50);
    expect(im.pinchTap()).toBe(true);
    expect(under).toHaveBeenCalled();
  });

  it('buttons over a canvas win the hit test even if the canvas registered last', () => {
    const btn = vi.fn();
    im.register({ id: 'zoom-in', onSelect: btn }, () => rect(800, 100, 112, 112));
    im.register({ id: 'canvas', onSelect: vi.fn(), pick: () => 'part' }, () => rect(0, 0, 1000, 800));
    im.pointer(850, 150);
    expect(im.cursorState.hoverId).toBe('zoom-in');
    im.pointer(400, 400);
    expect(im.cursorState.hoverId).toBe('canvas');
  });

  it('thumbs-up confirms only targets that opt in', () => {
    const plain = vi.fn();
    const confirm = vi.fn();
    im.register({ id: 'plain', onSelect: plain }, () => rect(0, 0, 100, 100));
    im.register({ id: 'ok', onSelect: confirm, thumbsUp: true }, () => rect(200, 0, 100, 100));
    im.pointer(50, 50);
    expect(im.thumbsUp()).toBe(false);
    im.pointer(250, 50);
    expect(im.thumbsUp()).toBe(true);
    expect(confirm).toHaveBeenCalledWith('thumbs_up' satisfies SelectMethod, null);
  });

  it('pick targets: sub-target hover with 120 ms hysteresis; empty space only by pinch-tap', () => {
    const onSelect = vi.fn();
    let under: string | null = 'left_ventricle';
    im.register({ id: 'canvas', onSelect, pick: () => under }, () => rect(0, 0, 1000, 800));
    im.pointer(400, 400);
    expect(im.cursorState.hoverSub).toBe('left_ventricle');
    under = 'septum';
    im.pointer(401, 400);
    expect(im.cursorState.hoverSub).toBe('left_ventricle'); // not yet
    advance(130);
    expect(im.cursorState.hoverSub).toBe('septum');
    under = null;
    advance(200);
    expect(im.cursorState.hoverSub).toBeNull();
    advance(2000);
    expect(onSelect).not.toHaveBeenCalled(); // empty space is never dwell-selected
    expect(im.pinchTap()).toBe(true);
    expect(onSelect).toHaveBeenCalledWith('pinch_tap', null);
  });
});
