import { useEffect, useRef, useState } from 'react';
import { loadOrgan, SYSTEM_LABEL, type OrganContent } from '../../core/content';
import { useContext, useEffects } from '../../core/context';
import { log } from '../../core/logger';
import { recordPartViewed } from '../../core/profileSync';
import { listModules, myModules, type Enrolment, type Module } from '../../core/modules';
import { GestureButton } from '../../ui/GestureButton';
import { currentRoute, useApp } from '../../core/store';
import { useScreen } from '../../core/useScreen';
import { interaction, onInput, vision } from '../../input';
import { B, useBindings } from '../../input/bindings';
import { useGestureTarget } from '../../input/useGestureTarget';
import { InfoPanel } from '../info/InfoPanel';
import { ExpressionBadge } from '../../ui/ExpressionBadge';
import { Screen } from '../../ui/Screen';
import { ArBackground } from './ArBackground';
import { ArHint } from './ArHint';
import { FocusReward } from './FocusReward';
import { OrganScene, type SceneApi } from './OrganScene';
import s from './Viewer.module.css';
import { useViewer } from './viewerStore';
import { ViewTools } from './ViewTools';

const ROTATE_DEG_PER_FRAME_WIDTH = 360; // grab: a full frame-width of hand travel = one turn
const PITCH_DEG_PER_FRAME_HEIGHT = 180;
const SCROLL_PX_PER_UNIT = 900;

/** Shown when the "?" stroke is drawn: the air commands this screen understands. */
const HELP_TEXT =
  'Air commands: ◯ reset view · ✗ clear selection · ← sweep for the next structure · → sweep for the one before';

/** S4 Organ Viewer + S5 Info Panel. */
export function ViewerScreen() {
  useScreen('viewer');
  const organId = useApp((st) => currentRoute(st).params?.organ ?? 'heart');
  const moduleId = useApp((st) => currentRoute(st).params?.module);
  const navigate = useApp((st) => st.navigate);
  const setPaused = useApp((st) => st.setPaused);
  const setPersisted = useApp((st) => st.setPersisted);
  const selected = useApp((st) => st.selectedPart);
  const selectPart = useApp((st) => st.selectPart);
  const hoverPart = useApp((st) => st.hoverPart);
  const showToast = useApp((st) => st.showToast);
  const panelOpen = useViewer((v) => v.panelOpen);
  const airCommands = useViewer((v) => v.airCommands);
  const arView = useViewer((v) => v.arView);

  /**
   * Item 3: the AR view costs the service real work - an ArUco sweep per frame
   * and a second JPEG stream - so it is only switched on while the view is
   * actually open, and off again on the way out.
   */
  useEffect(() => {
    const send = () => vision.send({ v: 1, type: 'settings', ar: arView });
    send();
    const off = vision.onOpen(send);
    return () => {
      off();
      vision.send({ v: 1, type: 'settings', ar: false });
    };
  }, [arView]);
  const effects = useEffects();

  const lectureMode = useContext((c) => c.lectureMode);

  /**
   * The "what" signal of the context (item 2): a teacher who pressed
   * *Start lecture* is presenting, anyone else is studying. The rule table turns
   * that into big labels, no reading panel, and nothing written to progress.
   */
  useEffect(() => {
    const ctx = useContext.getState();
    ctx.setActivity(lectureMode ? 'lecture' : 'studying');
    return () => ctx.setActivity('browsing');
  }, [lectureMode]);
  const [content, setContent] = useState<OrganContent | null>(null);
  /**
   * The organ of the card currently held up, loaded separately from the module.
   *
   * In the AR view the card decides what you are holding: show the brain card
   * and a brain appears, whichever module happens to be open behind it. That
   * is the whole point of the card being a physical object - picking up a
   * different one is how you change organs mid-lecture, without touching
   * anything.
   */
  const [arContent, setArContent] = useState<OrganContent | null>(null);
  const [arOrgan, setArOrgan] = useState<string | null>(null);
  // Watch which card the AR anchor is sitting on.
  useEffect(() => {
    if (!arView) {
      setArOrgan(null);
      return;
    }
    return vision.onAnchor((anchor) => {
      // Only a card can change the organ. Losing sight of it hides the organ
      // but does not forget which one it was, so it comes straight back; and
      // while it is pinned, no card can swap it for another.
      if (anchor?.organ && !useViewer.getState().arPinned) setArOrgan(anchor.organ);
    });
  }, [arView]);

  // ...and load that organ, unless it is the one already open.
  useEffect(() => {
    if (!arOrgan || arOrgan === organId) {
      setArContent(null);
      return;
    }
    let live = true;
    void loadOrgan(arOrgan)
      .then((c) => live && setArContent(c))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [arOrgan, organId]);
  const [module, setModule] = useState<Module | null>(null);
  const [enrolment, setEnrolment] = useState<Enrolment | null>(null);
  const [studied, setStudied] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const api = useRef<SceneApi | null>(null);
  const hideLabels = useRef(false);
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
        // A lecture is a demonstration, not the teacher's own revision.
        if (useContext.getState().activity !== 'lecture') setPersisted({ lastOrgan: organId });
      })
      .catch((e: unknown) => {
        setError(String(e));
        log({ event: 'error', kind: 'content_load' });
      });
    return () => {
      cancelled = true;
    };
  }, [organId, setPersisted]);

  // The module this organ was opened as, if any: it brings the quiz with it.
  useEffect(() => {
    if (!moduleId) return;
    let live = true;
    void Promise.all([listModules(), myModules()])
      .then(([all, mine]) => {
        if (!live) return;
        setModule(all.find((m) => m.id === moduleId) ?? null);
        setEnrolment(mine[moduleId] ?? null);
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [moduleId]);

  /** Move through the organ's structures in order (bound to a left sweep). */
  const stepPart = (delta: number) => {
    if (!content) return;
    const list = content.parts;
    const at = list.findIndex((p) => p.id === useApp.getState().selectedPart);
    const next = list[(at + delta + list.length) % list.length];
    if (next) choose(next.id);
  };

  const choose = (partId: string | null) => {
    selectPart(partId);
    log({ event: 'part_select', organ: organId, part: partId });
    // Progress belongs to the student, not to a lecture demonstration.
    if (partId && effects.recordProgress) {
      recordPartViewed(organId, partId);
      setStudied((prev) => (prev.includes(partId) ? prev : [...prev, partId]));
    }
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
      // In a quiz the name would give the answer away, so no label is drawn.
      const pos = id && !hideLabels.current ? api.current?.partScreen(id) : null;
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

  // read inside the animation loop without restarting it on every context change
  hideLabels.current = effects.hideHoverLabels;

  /**
   * Item 5: air-drawn strokes, off by default in the viewer.
   *
   * Here, and only here, pinch and fist already mean zoom and rotate, so
   * drawing is behind the ✎ tool: the teacher switches it on to reset the view
   * mid-lecture without reaching for a button. Everywhere else the strokes are
   * always on, because nothing can be confused with them.
   */
  const strokeBindings = airCommands
    ? [
        B.stroke('circle', 'Reset view', () => useViewer.getState().resetView()),
        B.stroke('cross', 'Clear selection', () => choose(null)),
        B.stroke('question', 'What can I do?', () => showToast(HELP_TEXT)),
        B.stroke('sweep_left', 'Next structure', () => stepPart(1)),
        // The right sweep used to mean Back everywhere, which is gone. Here it
        // is the mirror of the left one, which is what the shape suggests
        // anyway, and it keeps all six $1 templates in live use (item 5).
        B.stroke('sweep_right', 'Previous structure', () => stepPart(-1)),
      ]
    : [];

  useBindings([
    B.rotate(),
    { gesture: 'pinch_hold', label: 'Zoom / scroll panel' },
    B.tap('Select part'),
    B.menu(() => setPaused(true)),
    ...strokeBindings,
  ]);

  const organ = content?.organ;
  const crumbs = ['Library', organ ? SYSTEM_LABEL[organ.system] : '…', organ?.name ?? '…'];
  const hasShells = !!content?.parts.some((p) => p.shell);

  return (
    <Screen crumbs={crumbs}>
      <div className={s.layout}>
        <div ref={stage} className={`${s.stage} ${arView ? s.stageAr : ''}`}>
          <ArBackground active={arView} />
          {content && (
            <div className={s.canvas}>
              <OrganScene content={arView && arContent ? arContent : content} apiRef={api} ar={arView} />
            </div>
          )}
          {!content && <div className={s.loading}>{error ? `Couldn't load this organ: ${error}` : 'Loading model…'}</div>}
          {effects.labelScale === 1 && !arView && !effects.calm && (
            <div className={s.hint}>🖊️ Point at a structure to name it · hold still to learn about it</div>
          )}
          {arView && <ArHint />}
          <div
            ref={label}
            className={s.label}
            style={{ fontSize: `calc(var(--fs-body) * ${effects.labelScale})` }}
            aria-hidden
          />
          {/* Item 7: while a student studies, the camera's reading of their face
              is shown back to them. Not in a lecture - a teacher presenting to a
              room is not the person being read. */}
          {!lectureMode && <ExpressionBadge className={s.affect} />}
          {!lectureMode && <FocusReward />}
          <ViewTools hasShells={hasShells} />
          {module && content && (
            <div className={s.moduleStrip}>
              <span className={s.moduleTitle}>{module.name} module</span>
              <span className={s.moduleParts}>
                <span className={studied.length ? s.partDone : s.partTodo}>
                  {studied.length} of {content.parts.length} structures opened
                </span>
              </span>
              {module.questions > 0 &&
                (enrolment?.quizAssigned ? (
                  <GestureButton
                    id="viewer:quiz"
                    label={
                      enrolment?.result
                        ? `Quiz done — ${enrolment.result.score}/${enrolment.result.total}`
                        : `Take the quiz (${module.questions})`
                    }
                    icon="★"
                    variant="primary"
                    className={s.quizCta}
                    disabled={Boolean(enrolment?.result)}
                    onSelect={() => navigate({ name: 'quiz', params: { organ: organId, module: module.id } })}
                  />
                ) : (
                  /* The module is the material; the quiz is the teacher's second
                     grant (R9). Saying so beats a button that is simply absent. */
                  <span className={s.quizWaiting}>★ Quiz not set yet — your teacher opens it</span>
                ))}
            </div>
          )}
        </div>
        {content && !effects.hideInfoPanel && (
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
