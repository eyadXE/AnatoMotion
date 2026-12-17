import { useEffect, useRef, useState } from 'react';
import { APP_NAME, COURSE, TEAM } from '../../app.config';
import { contentUrl } from '../../core/content';
import { useApp } from '../../core/store';
import { useScreen } from '../../core/useScreen';
import { B, useBindings } from '../../input/bindings';
import { useGestureTarget } from '../../input/useGestureTarget';
import { GestureButton } from '../../ui/GestureButton';
import { Screen } from '../../ui/Screen';
import s from './About.module.css';

interface Credit {
  model: string;
  source: string;
  author: string;
  license: string;
  url: string;
  changes: string;
}

const PARTICIPANTS = Array.from({ length: 12 }, (_, i) => `P${String(i + 1).padStart(2, '0')}`);

/** S8 About & credits. Model attribution is required by the CC BY / CC BY-SA licenses. */
export function AboutScreen() {
  useScreen('about');
  const back = useApp((st) => st.back);
  const setPaused = useApp((st) => st.setPaused);
  const participant = useApp((st) => st.participantId);
  const setParticipant = useApp((st) => st.setParticipant);
  const [credits, setCredits] = useState<Credit[]>([]);
  const [study, setStudy] = useState(false);
  const logo = useRef<HTMLDivElement>(null);

  useEffect(() => {
    void fetch(contentUrl('credits.json')).then((r) => r.json()).then(setCredits).catch(() => setCredits([]));
  }, []);
  useBindings([B.point(), B.dwell(), B.tap(), B.back(back), B.menu(() => setPaused(true)), B.stroke('sweep_right', 'Back', back)]);
  // Hidden study panel for the Phase III/IV evaluation: hold the pointer on the logo for 3 s.
  useGestureTarget(logo, { id: 'about:logo', dwellMs: 3000, magnetism: false, onSelect: (m) => m === 'dwell' && setStudy((v) => !v) });

  return (
    <Screen crumbs={['Home', 'About & credits']}>
      <div className={s.wrap}>
        <section className={s.col}>
          <div ref={logo} className={s.logo}>
            <span className={s.dot} /> {APP_NAME}
          </div>
          <p className={s.lead}>
            A study tool for medical students to explore 3D organs without keyboard, mouse or touch: the pen in your
            dominant hand is the pointer, your other hand makes the gestures.
          </p>
          <h2>Team</h2>
          <ul className={s.team}>
            {TEAM.map((m) => (
              <li key={m.name}>
                <b>{m.name}</b> <span>{m.id}</span> {m.role && <em>{m.role}</em>}
              </li>
            ))}
          </ul>
          <p className={s.muted}>{COURSE}</p>
          {study && (
            <div className={s.study}>
              <span className="overline">Study session · participant</span>
              <div className={s.pgrid}>
                {PARTICIPANTS.map((p) => (
                  <GestureButton key={p} id={`study:${p}`} label={p} selected={participant === p} onSelect={() => setParticipant(p)} />
                ))}
                <GestureButton id="study:none" label="None" selected={participant === null} onSelect={() => setParticipant(null)} />
              </div>
            </div>
          )}
        </section>
        <section className={s.col}>
          <h2>3D model credits</h2>
          <ul className={s.credits}>
            {credits.map((c) => (
              <li key={c.model}>
                <b>{c.model}</b>
                <span>{c.author} · {c.license}</span>
                <span className={s.muted}>{c.changes}</span>
              </li>
            ))}
          </ul>
          <p className={s.muted}>
            Sources: {[...new Set(credits.map((c) => `${c.source} (${c.url})`).filter((x) => !x.includes('—')))].join('; ')}
          </p>
          <p className={s.muted}>
            Anatomy text is a draft and has not yet been reviewed by the team's medical-student collaborator.
          </p>
        </section>
      </div>
    </Screen>
  );
}
