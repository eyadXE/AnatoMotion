import { useEffect, useRef, useState } from 'react';
import { contentUrl, loadOrgans, SYSTEM_COLOR_VAR, SYSTEM_LABEL, type BodySystem, type Organ } from '../../core/content';
import { useAuth } from '../../core/auth';
import { useApp } from '../../core/store';
import { useScreen } from '../../core/useScreen';
import { B, useBindings } from '../../input/bindings';
import { useGestureTarget } from '../../input/useGestureTarget';
import { playCue } from '../../core/sound';
import { GestureButton } from '../../ui/GestureButton';
import { Screen } from '../../ui/Screen';
import s from './Library.module.css';

/** Filter chips appear only when there are more than 6 organs (SPEC §3.3). */
const FILTER_THRESHOLD = 6;

/**
 * S3 Organ Library: at most 6 cards per view (Hick's law), data-driven from
 * organs.json.
 *
 * **This is the teacher's lecture chooser, not a student door.** A student only
 * reaches a model through a module their teacher gave them (R1), and a model
 * opened outside a module arrives without its quiz. A student who somehow
 * lands here is sent to their own modules instead, so the rule holds wherever
 * the navigation comes from rather than only where a button was removed.
 */
export function LibraryScreen() {
  useScreen('library');
  const back = useApp((st) => st.back);
  const navigate = useApp((st) => st.navigate);
  const replace = useApp((st) => st.replace);
  const setPaused = useApp((st) => st.setPaused);
  const isStudent = useAuth((st) => st.user?.role === 'student');
  const [organs, setOrgans] = useState<Organ[]>([]);
  const [filter, setFilter] = useState<BodySystem | 'all'>('all');
  useEffect(() => void loadOrgans().then(setOrgans), []);
  useEffect(() => {
    if (isStudent) replace({ name: 'modules' });
  }, [isStudent, replace]);
  useBindings([B.point(), B.dwell('Open'), B.tap('Open now'), B.back(back), B.menu(() => setPaused(true)), B.stroke('sweep_right', 'Back', back)]);

  const systems = [...new Set(organs.map((o) => o.system))];
  const shown = organs.filter((o) => filter === 'all' || o.system === filter);

  return (
    <Screen crumbs={['Home', 'Library']}>
      <div className={s.wrap}>
        <div className={s.head}>
          <h1>Choose a module to teach</h1>
          <p>{organs.length} organs · point at a card and hold still, or pinch-tap with your other hand to open it.</p>
        </div>
        {organs.length > FILTER_THRESHOLD ? (
          <div className={s.filters}>
            <GestureButton id="lib:filter:all" label="All" selected={filter === 'all'} onSelect={() => setFilter('all')} />
            {systems.map((sys) => (
              <GestureButton key={sys} id={`lib:filter:${sys}`} label={SYSTEM_LABEL[sys]} selected={filter === sys} onSelect={() => setFilter(sys)} />
            ))}
          </div>
        ) : (
          <div />
        )}
        <div className={s.grid}>
          {shown.slice(0, 6).map((o) => (
            <OrganCard key={o.id} organ={o} onOpen={() => navigate({ name: 'viewer', params: { organ: o.id } })} />
          ))}
        </div>
      </div>
    </Screen>
  );
}

function OrganCard({ organ, onOpen }: { organ: Organ; onOpen: () => void }) {
  const ref = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState(false);
  useGestureTarget(ref, {
    id: `lib:${organ.id}`,
    onHover: setHover,
    onSelect: () => {
      playCue();
      onOpen();
    },
  });
  return (
    <div ref={ref} className={`${s.card} ${hover ? s.hover : ''}`} role="button" aria-label={`Open ${organ.name}`}>
      <div className={s.thumb}>
        <img src={contentUrl(organ.thumb)} alt="" />
      </div>
      <div className={s.name}>{organ.name}</div>
      <div className={s.tag}>
        <i style={{ background: `var(${SYSTEM_COLOR_VAR[organ.system]})` }} />
        {SYSTEM_LABEL[organ.system]}
      </div>
    </div>
  );
}
