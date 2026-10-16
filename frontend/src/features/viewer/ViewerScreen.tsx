import { useEffect, useRef, useState } from 'react';
import { loadOrgan, SYSTEM_LABEL, type OrganContent } from '../../core/content';
import { log } from '../../core/logger';
import { currentRoute, useApp } from '../../core/store';
import { useScreen } from '../../core/useScreen';
import { interaction, onInput } from '../../input';
import { B, useBindings } from '../../input/bindings';
import { useGestureTarget } from '../../input/useGestureTarget';
import { InfoPanel } from '../info/InfoPanel';
import { Screen } from '../../ui/Screen';
import { OrganScene, type SceneApi } from './OrganScene';
import s from './Viewer.module.css';
import { useViewer } from './viewerStore';
import { ViewTools } from './ViewTools';

const ROTATE_DEG_PER_FRAME_WIDTH = 360; // grab: a full frame-width of hand travel = one turn
const PITCH_DEG_PER_FRAME_HEIGHT = 180;
const SCROLL_PX_PER_UNIT = 900;

/** S4 Organ Viewer + S5 Info Panel. */
export function ViewerScreen() {
  useScreen('viewer');
  const organId = useApp((st) => currentRoute(st).params?.organ ?? 'heart');
  const back = useApp((st) => st.back);
  const setPaused = useApp((st) => st.setPaused);
  const setPersisted = useApp((st) => st.setPersisted);
  const selected = useApp((st) => st.selectedPart);
  const selectPart = useApp((st) => st.selectPart);
  const hoverPart = useApp((st) => st.hoverPart);
  const showToast = useApp((st) => st.showToast);
  const panelOpen = useViewer((v) => v.panelOpen);
  const [content, setContent] = useState<OrganContent | null>(null);
  const [error, setError] = useState<string | null>(null);
  const api = useRef<SceneApi | null>(null);
  const stage = useRef<HTMLDivElement>(null);
  const label = useRef<HTMLDivElement>(null);
  const panel = useRef<HTMLElement | null>(null);
  const body = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let cancelled = false;
    setContent(null);
    loadOrgan(organId)
      .then((c) => {
        if (cancelled) return;
        setContent(c);
        useViewer.getState().init(c.organ.defaultCamera.yaw, c.organ.defaultCamera.pitch);
        setPersisted({ lastOrgan: organId });
      })
      .catch((e: unknown) => {
        setError(String(e));
        log({ event: 'error', kind: 'content_load' });
      });
    return () => {
      cancelled = true;
    };
  }, [organId, setPersisted]);

  const choose = (partId: string | null) => {
    selectPart(partId);
    log({ event: 'part_select', organ: organId, part: partId });
    const p = partId && content?.parts.find((x) => x.id === partId);
    if (p) showToast(`Selected: ${p.name}`);
  };

  // the canvas is one pick target; parts are its sub-targets
  useGestureTarget(stage, {
    id: 'viewer:canvas',
    pick: (x, y) => api.current?.pick(x, y) ?? null,
    onHover: (h, sub) => hoverPart(h ? sub : null),
    onSelect: (_m, sub) => choose(sub), // pinch-tap on empty space clears the selection
  });

  // NDH continuous input: grab rotates; pinch-hold zooms the model, or scrolls the panel when pointing at it
  useEffect(
    () =>
      onInput((e) => {
        if (e.kind === 'gesture' && e.phase === 'end') {
          const v = useViewer.getState();
          if (e.name === 'grab') log({ event: 'rotate', yaw: Math.round(v.yaw), pitch: Math.round(v.pitch) });
          if (e.name === 'pinch_hold') log({ event: 'zoom', zoom: Math.round(v.zoom * 100) / 100 });
        }
        if (e.kind !== 'continuous' || useApp.getState().paused) return;
        const v = useViewer.getState();
        if (e.rotate.dx || e.rotate.dy) {
          v.rotateBy(-e.rotate.dx * ROTATE_DEG_PER_FRAME_WIDTH, e.rotate.dy * PITCH_DEG_PER_FRAME_HEIGHT);
        }
        const c = interaction.cursorState;
        const r = panel.current?.getBoundingClientRect();
        const overPanel = !!r && c.visible && c.x >= r.left && c.x <= r.right && c.y >= r.top && c.y <= r.bottom;
        if (overPanel) {
          if (e.scroll) body.current?.scrollBy({ top: e.scroll * SCROLL_PX_PER_UNIT });
        } else if (e.zoomDelta) {
          v.zoomBy(Math.exp(e.zoomDelta));
        }
      }),
    [],
  );

  // floating label follows the hovered (or selected) part
  useEffect(() => {
    let raf = 0;
    const step = () => {
      const st = useApp.getState();
      const id = st.hoveredPart ?? st.selectedPart;
      const el = label.current;
      const pos = id ? api.current?.partScreen(id) : null;
      const rect = stage.current?.getBoundingClientRect();
      if (el && pos && rect && content) {
        const name = content.parts.find((p) => p.id === id)?.name ?? '';
        if (el.textContent !== name) el.textContent = name;
        el.style.transform = `translate(${pos.x - rect.left + 28}px, ${pos.y - rect.top - 24}px)`;
      } else if (el) {
        el.style.transform = 'translate(-9999px, 0)';
      }
      raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [content]);

  useBindings([
    B.rotate(),
    { gesture: 'pinch_hold', label: 'Zoom / scroll panel' },
    B.tap('Select part'),
    B.back(back),
    B.menu(() => setPaused(true)),
  ]);

  const organ = content?.organ;
  const crumbs = ['Library', organ ? SYSTEM_LABEL[organ.system] : '…', organ?.name ?? '…'];
  const hasShells = !!content?.parts.some((p) => p.shell);

  return (
    <Screen crumbs={crumbs}>
      <div className={s.layout}>
        <div ref={stage} className={s.stage}>
          {content && (
            <div className={s.canvas}>
              <OrganScene content={content} apiRef={api} />
            </div>
          )}
          {!content && <div className={s.loading}>{error ? `Couldn't load this organ: ${error}` : 'Loading model…'}</div>}
          <div className={s.hint}>🖊️ Point at a structure to name it · hold still to learn about it</div>
          <div ref={label} className={s.label} aria-hidden />
          <ViewTools hasShells={hasShells} />
        </div>
        {content && (
          <InfoPanel
            organ={content}
            partId={selected}
            open={panelOpen}
            onToggle={() => useViewer.getState().set({ panelOpen: !panelOpen })}
            onSelectPart={(id) => choose(id)}
            bodyRef={body}
            panelRef={panel}
          />
        )}
      </div>
    </Screen>
  );
}
