import { useEffect, useState } from 'react';
import { useApp } from '../../core/store';
import { GestureButton } from '../../ui/GestureButton';
import s from './Viewer.module.css';
import { useViewer, ZOOM_MAX, ZOOM_MIN } from './viewerStore';

const STEP = 1.25;

/**
 * AR size limits, as a multiple of the organ's real size.
 *
 * Life size is the default and the point: an anatomy class learns something
 * from a heart being 12 cm. But a lecturer showing a room needs it bigger, and
 * a small desk needs it smaller, so the multiplier runs from a quarter to four
 * times and the label always says which it is.
 */
const AR_SCALE_MIN = 0.25;
const AR_SCALE_MAX = 4;
const AR_SCALE_STEP = 1.3;
const clampScale = (v: number) => Math.min(AR_SCALE_MAX, Math.max(AR_SCALE_MIN, Math.round(v * 100) / 100));

/**
 * Dwell-able view tools, duplicating the NDH gestures for users without a free
 * second hand (Flexibility; accessibility). At a zoom limit the button
 * disables and the meter flashes (Error prevention + Feedback).
 */
export function ViewTools({ hasShells }: { hasShells: boolean }) {
  const zoom = useViewer((v) => v.zoom);
  const autoRotate = useViewer((v) => v.autoRotate);
  const inside = useViewer((v) => v.inside);
  const airCommands = useViewer((v) => v.airCommands);
  const arView = useViewer((v) => v.arView);
  const arFlip = useViewer((v) => v.arFlip);
  const arCard = useViewer((v) => v.arCard);
  const arScale = useViewer((v) => v.arScale);
  const limitFlash = useViewer((v) => v.limitFlash);
  const { zoomBy, resetView, set } = useViewer.getState();
  const [flashing, setFlashing] = useState(false);

  useEffect(() => {
    if (!limitFlash) return;
    setFlashing(true);
    const id = setTimeout(() => setFlashing(false), 1000);
    return () => clearTimeout(id);
  }, [limitFlash]);

  const atMax = zoom >= ZOOM_MAX - 1e-6;
  const atMin = zoom <= ZOOM_MIN + 1e-6;
  const level = Math.round(((Math.log(zoom) - Math.log(ZOOM_MIN)) / (Math.log(ZOOM_MAX) - Math.log(ZOOM_MIN))) * 5);

  return (
    <div className={s.tools}>
      <GestureButton id="viewer:zoom-in" className={s.tool} label="+" ariaLabel="Zoom in" disabled={atMax} onSelect={() => zoomBy(STEP)} />
      <GestureButton id="viewer:zoom-out" className={s.tool} label="–" ariaLabel="Zoom out" disabled={atMin} onSelect={() => zoomBy(1 / STEP)} />
      <GestureButton id="viewer:reset" className={s.tool} label="⟲" ariaLabel="Reset view" onSelect={resetView} />
      {/* R12: a teacher has to be able to find this during a lecture, so it
          carries its name rather than only an aria-label. */}
      <GestureButton
        id="viewer:ar"
        className={s.tool}
        label={
          <>
            ◳<span className={s.toolLabel}>AR</span>
          </>
        }
        ariaLabel={arView ? 'AR view on: back to the 3D view' : 'AR view off: show the organ in the room'}
        selected={arView}
        onSelect={() => set({ arView: !arView, arCard: false })}
      />
      {/* The organ stands still in AR, and + – and the fist work on it as they
          do in the 3D view. Following the card is the lively alternative. */}
      {arView && (
        <GestureButton
          id="viewer:ar-card"
          className={s.tool}
          label={
            <>
              ▣<span className={s.toolLabel}>Card</span>
            </>
          }
          ariaLabel={arCard ? 'Following the card: let the organ stand still' : 'Organ standing still: follow an organ card'}
          selected={arCard}
          onSelect={() => set({ arCard: !arCard })}
        />
      )}
      {arView && arCard && (
        <GestureButton
          id="viewer:ar-bigger"
          className={s.tool}
          label="⊕"
          ariaLabel={`Make the organ bigger, now ${arScale.toFixed(1)} times life size`}
          disabled={arScale >= AR_SCALE_MAX - 1e-6}
          onSelect={() => set({ arScale: clampScale(arScale * AR_SCALE_STEP) })}
        />
      )}
      {arView && arCard && (
        <GestureButton
          id="viewer:ar-smaller"
          className={s.tool}
          label="⊖"
          ariaLabel={`Make the organ smaller, now ${arScale.toFixed(1)} times life size`}
          disabled={arScale <= AR_SCALE_MIN + 1e-6}
          onSelect={() => set({ arScale: clampScale(arScale / AR_SCALE_STEP) })}
        />
      )}
      {/* Which way round the organ sits depends on the webcam and how it is
          mounted, and the difference is obvious the moment you see it - so it
          is a button rather than a guess. Only while following the card. */}
      {arView && arCard && (
        <GestureButton
          id="viewer:ar-flip"
          className={s.tool}
          label={
            <>
              ⇋<span className={s.toolLabel}>Flip</span>
            </>
          }
          ariaLabel={arFlip ? 'Organ flipped: put it back' : 'Organ looks mirrored? Flip it'}
          selected={arFlip}
          onSelect={() => set({ arFlip: !arFlip })}
        />
      )}
      <GestureButton
        id="viewer:air"
        className={s.tool}
        label="✎"
        ariaLabel={airCommands ? 'Air commands on: turn off' : 'Air commands off: turn on'}
        selected={airCommands}
        onSelect={() => {
          set({ airCommands: !airCommands });
          if (!airCommands) {
            useApp.getState().showToast(
              'Air drawing is on. Draw a shape big with the pen, then hold still: ◯ reset view · ✗ clear · ? help · sweep your other hand ← → to change structure.',
            );
          }
        }}
      />
      <GestureButton
        id="viewer:auto-rotate"
        className={s.tool}
        label="⇆"
        ariaLabel="Auto-rotate"
        selected={autoRotate}
        onSelect={() => set({ autoRotate: !autoRotate })}
      />
      {hasShells && (
        <GestureButton
          id="viewer:inside"
          className={s.tool}
          label={<>◎<span className={s.toolLabel}>Inside</span></>}
          ariaLabel="Show inside"
          selected={inside}
          onSelect={() => set({ inside: !inside })}
        />
      )}
      <div className={`${s.meter} ${flashing ? s.flash : ''}`} aria-label={`Zoom ${zoom.toFixed(1)} times`}>
        <b>{zoom.toFixed(1)}×</b>
        <div className={s.bars}>
          {[1, 2, 3, 4, 5].map((i) => (
            <i key={i} className={i <= Math.max(1, level) ? s.on : ''} />
          ))}
        </div>
        <span className={s.range}>0.6× – 4×</span>
      </div>
    </div>
  );
}
