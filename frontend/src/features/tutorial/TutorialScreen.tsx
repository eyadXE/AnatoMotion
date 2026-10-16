import { useEffect, useRef, useState, type ReactNode } from 'react';
import { useApp } from '../../core/store';
import { useScreen } from '../../core/useScreen';
import { onInput } from '../../input';
import { B, useBindings, type GestureBinding } from '../../input/bindings';
import type { SelectMethod } from '../../input/InteractionManager';
import { useGestureTarget } from '../../input/useGestureTarget';
import { GestureButton } from '../../ui/GestureButton';
import { ProgressDots } from '../../ui/ProgressSteps';
import { Screen } from '../../ui/Screen';
import s from './Tutorial.module.css';

interface Lesson {
  title: string;
  crumb: string;
  icon: string;
  heading: string;
  steps: string[];
  note?: string;
}

const LESSONS: Lesson[] = [
  { title: 'Point with the pen', crumb: 'Point', icon: '🖊️', heading: 'The pen tip is your cursor',
    steps: ['Hold the pen up in front of the camera.', 'Move it to put the cursor ring on each circle.'], note: 'Small, relaxed movements are enough.' },
  { title: 'Hold still to select', crumb: 'Dwell', icon: '⏱️', heading: 'Holding still is a "click"',
    steps: ['Point at the button.', 'Hold the pen still: the ring around the cursor fills.', 'When it is full, the button is selected.'], note: 'You can change the dwell time in Settings.' },
  { title: 'Pinch tap to select instantly', crumb: 'Pinch tap', icon: '🤏', heading: 'Your other hand is the "click"',
    steps: ['Point the pen at the glowing target.', 'Touch thumb and index finger of your free hand together…', '…and release quickly (under 0.35 s).'],
    note: 'Holding the pinch longer becomes Zoom instead. You will practise that in lesson 5.' },
  { title: 'Grab to rotate', crumb: 'Grab', icon: '✊', heading: 'Make a fist and move it',
    steps: ['Close your free hand into a fist and hold it.', 'Move the fist left/right or up/down: the cube turns with it.', 'Open your hand to let go.'] },
  { title: 'Pinch, push and pull to zoom', crumb: 'Zoom', icon: '🤏', heading: 'Pinch and hold, then move toward the camera',
    steps: ['Pinch your thumb and index finger and keep holding.', 'Push the hand toward the camera: the cube grows.', 'Pull it back: the cube shrinks.'] },
  { title: 'Open palm for the menu, swipe to go back', crumb: 'Menu & back', icon: '✋', heading: 'Two shortcuts that work everywhere',
    steps: ['Hold your free hand open, palm to the camera, still for 1 s: that opens the menu.', 'Then swipe the open hand quickly to the right: that is Back.'] },
];

/** S6 Tutorial: 6 short lessons, each advances only when the input is performed (or skipped). */
export function TutorialScreen() {
  useScreen('tutorial');
  const [index, setIndex] = useState(0);
  const [success, setSuccess] = useState(false);
  const back = useApp((st) => st.back);
  const home = useApp((st) => st.home);
  const navigate = useApp((st) => st.navigate);
  const setPersisted = useApp((st) => st.setPersisted);

  const advance = () => {
    setSuccess(false);
    setIndex((i) => i + 1);
  };
  const succeed = () => {
    setSuccess(true);
    setTimeout(advance, 900);
  };
  useEffect(() => {
    if (index >= LESSONS.length) setPersisted({ tutorialDone: true });
  }, [index, setPersisted]);

  if (index >= LESSONS.length) {
    return (
      <Screen crumbs={['Home', 'Tutorial']}>
        <Finished onStart={() => { home(); navigate({ name: 'library' }); }} onBack={back} />
      </Screen>
    );
  }
  const lesson = LESSONS[index]!;
  return (
    <Screen crumbs={['Home', 'Tutorial', lesson.crumb]}>
      <div className={s.wrap}>
        <div className={s.head}>
          <div>
            <span className="overline">Lesson {index + 1} of {LESSONS.length}</span>
            <h1>{lesson.title}</h1>
          </div>
          <ProgressDots count={LESSONS.length} current={index} />
        </div>
        <LessonBody key={index} index={index} lesson={lesson} success={success} onSuccess={succeed} onSkip={advance} onBack={back} />
      </div>
    </Screen>
  );
}

function LessonBody({ index, lesson, success, onSuccess, onSkip, onBack }: {
  index: number; lesson: Lesson; success: boolean; onSuccess: () => void; onSkip: () => void; onBack: () => void;
}) {
  const [status, setStatus] = useState<string>('Waiting for you…');
  const [palm, setPalm] = useState(false);
  const palmRef = useRef(false);
  palmRef.current = palm;
  const done = useRef(false);
  const win = (msg = 'Nice! ✓') => {
    if (done.current) return;
    done.current = true;
    setStatus(msg);
    onSuccess();
  };

  const common: GestureBinding[] = [{ gesture: 'dwell', label: 'Skip lesson', name: 'Hold still on Skip' }, B.back(onBack)];
  const lessonBindings: GestureBinding[][] = [
    [B.point('Aim'), ...common],
    [B.point('Aim'), B.dwell('Select'), B.back(onBack)],
    [B.point('Aim'), B.tap('Select now'), ...common],
    [B.rotate(), ...common],
    [B.zoom('Zoom the cube'), ...common],
    [
      { gesture: 'palm_hold', label: 'Open menu (practice)', handler: () => setPalm(true) },
      { gesture: 'swipe_right', label: 'Back (practice)', handler: () => palmRef.current && win('Great: menu and back ✓') },
      { gesture: 'dwell', label: 'Skip lesson', name: 'Hold still on Skip' },
    ],
  ];
  useBindings(lessonBindings[index]!);

  let stage: ReactNode = null;
  if (index === 0) stage = <TargetsLesson mode="hover" onDone={() => win()} onStatus={setStatus} />;
  if (index === 1) stage = <DwellLesson onDone={() => win()} onStatus={setStatus} />;
  if (index === 2) stage = <TargetsLesson mode="pinch" onDone={() => win()} onStatus={setStatus} />;
  if (index === 3) stage = <CubeLesson kind="rotate" onDone={() => win()} onStatus={setStatus} />;
  if (index === 4) stage = <CubeLesson kind="zoom" onDone={() => win()} onStatus={setStatus} />;
  if (index === 5)
    stage = (
      <div className={s.targets}>
        <div className={`${s.target} ${palm ? s.tDone : ''}`}>✋{palm ? ' ✓' : ''}</div>
        <div className={s.target}>👋</div>
      </div>
    );
  const shownStatus = index === 5 && !success ? (palm ? 'Menu opened ✓ Now swipe right' : 'Hold your open palm still…') : status;

  return (
    <div className={s.main}>
      <div className={s.stage}>{stage}</div>
      <div className={s.side}>
        <div className={s.card}>
          <span className={s.icon} aria-hidden>{lesson.icon}</span>
          <h2>{lesson.heading}</h2>
          <ol>
            {lesson.steps.map((x) => (
              <li key={x}>{x}</li>
            ))}
          </ol>
          {lesson.note && <small>{lesson.note}</small>}
        </div>
        <div className={`${s.status} ${success ? s.statusOk : ''}`} role="status">
          <i />
          {success ? 'Nice! ✓' : shownStatus}
        </div>
        {index !== 1 && <GestureButton id={`tut:skip:${index}`} label="Skip lesson" icon="⏭" className={s.big} onSelect={(m) => m === 'dwell' && onSkip()} />}
        {index === 1 && <GestureButton id="tut:skip:1" label="Skip lesson" icon="⏭" className={s.big} onSelect={onSkip} />}
      </div>
    </div>
  );
}

function TargetsLesson({ mode, onDone, onStatus }: { mode: 'hover' | 'pinch'; onDone: () => void; onStatus: (s: string) => void }) {
  const [hit, setHit] = useState<number[]>([]);
  useEffect(() => {
    onStatus(`${hit.length} of 3 targets ${mode === 'hover' ? 'reached' : 'hit'}`);
    if (hit.length === 3) onDone();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hit.length]);
  return (
    <>
      <span className={s.badge}>✓ {hit.length} of 3 targets {mode === 'hover' ? 'reached' : 'hit'}</span>
      <div className={s.targets}>
        {[0, 1, 2].map((i) => (
          <Target key={i} i={i} mode={mode} done={hit.includes(i)} onHit={() => setHit((h) => (h.includes(i) ? h : [...h, i]))} onStatus={onStatus} />
        ))}
      </div>
    </>
  );
}

function Target({ i, mode, done, onHit, onStatus }: { i: number; mode: 'hover' | 'pinch'; done: boolean; onHit: () => void; onStatus: (s: string) => void }) {
  const ref = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState(false);
  useGestureTarget(ref, {
    id: `tut:target:${mode}:${i}`,
    onHover: (h) => {
      setHover(h);
      if (h && mode === 'hover') onHit();
      if (h && mode === 'pinch' && !done) onStatus('On target: pinch and release now');
    },
    dwellMs: Infinity, // pinch only: this lesson is about the pinch-tap
    onSelect: mode === 'pinch' ? (m: SelectMethod) => m === 'pinch_tap' && onHit() : undefined,
  });
  return (
    <div ref={ref} className={`${s.target} ${done ? s.tDone : hover ? s.tHover : ''}`}>
      {done ? '✓' : hover && mode === 'pinch' ? 'Pinch!' : i + 1}
    </div>
  );
}

function DwellLesson({ onDone, onStatus }: { onDone: () => void; onStatus: (s: string) => void }) {
  return (
    <GestureButton
      id="tut:dwell"
      label="Hold still here"
      variant="primary"
      className={s.big}
      onSelect={(m) => {
        if (m === 'dwell') onDone();
        else onStatus('That was a pinch-tap. This time, just hold the pen still.');
      }}
    />
  );
}

function CubeLesson({ kind, onDone, onStatus }: { kind: 'rotate' | 'zoom'; onDone: () => void; onStatus: (s: string) => void }) {
  const [rot, setRot] = useState({ x: -20, y: 30 });
  const [zoom, setZoom] = useState(1);
  const zoomRef = useRef(1);
  const progress = useRef({ turned: 0, grew: false, shrank: false, done: false });
  useEffect(
    () =>
      onInput((e) => {
        if (e.kind !== 'continuous' || progress.current.done) return;
        const p = progress.current;
        if (kind === 'rotate' && (e.rotate.dx || e.rotate.dy)) {
          const dy = -e.rotate.dx * 360;
          const dx = e.rotate.dy * 180;
          setRot((r) => ({ x: r.x - dx, y: r.y - dy }));
          p.turned += Math.abs(dx) + Math.abs(dy);
          onStatus(`Turned ${Math.min(90, Math.round(p.turned))}° of 90°`);
          if (p.turned >= 90) {
            p.done = true;
            onDone();
          }
        }
        if (kind === 'zoom' && e.zoomDelta) {
          // compute outside the state updater: updaters must not set other components' state
          const nz = Math.min(2.2, Math.max(0.5, zoomRef.current * Math.exp(e.zoomDelta)));
          zoomRef.current = nz;
          setZoom(nz);
          if (nz >= 1.5) p.grew = true;
          if (p.grew && nz <= 0.8) p.shrank = true;
          onStatus(!p.grew ? 'Push toward the camera to make it bigger' : !p.shrank ? 'Now pull back to make it smaller' : 'Done ✓');
          if (p.grew && p.shrank && !p.done) {
            p.done = true;
            onDone();
          }
        }
      }),
    [kind, onDone, onStatus],
  );
  const faces = ['front', 'back', 'right', 'left', 'top', 'bottom'];
  const t = ['translateZ(100px)', 'rotateY(180deg) translateZ(100px)', 'rotateY(90deg) translateZ(100px)', 'rotateY(-90deg) translateZ(100px)', 'rotateX(90deg) translateZ(100px)', 'rotateX(-90deg) translateZ(100px)'];
  return (
    <div className={s.scene}>
      <div className={s.cube} style={{ transform: `scale(${zoom}) rotateX(${rot.x}deg) rotateY(${rot.y}deg)` }}>
        {faces.map((f, i) => (
          <div key={f} style={{ transform: t[i] }}>{f}</div>
        ))}
      </div>
    </div>
  );
}

function Finished({ onStart, onBack }: { onStart: () => void; onBack: () => void }) {
  useBindings([B.point(), B.dwell(), B.tap(), B.back(onBack)]);
  return (
    <div className={s.done}>
      <div>
        <h1>You're ready!</h1>
        <p>Point with the pen, hold still or pinch-tap to select, grab to rotate, pinch and push to zoom, open palm for the menu, swipe right to go back.</p>
      </div>
      <GestureButton id="tut:start" label="Start studying" icon="▶" variant="primary" className={s.big} onSelect={onStart} />
    </div>
  );
}
