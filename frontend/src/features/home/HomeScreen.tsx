import { useEffect, useState } from 'react';
import { APP_NAME } from '../../app.config';
import { contentUrl, loadOrgans, type Organ } from '../../core/content';
import { useApp } from '../../core/store';
import { useScreen } from '../../core/useScreen';
import { B, useBindings } from '../../input/bindings';
import { GestureButton } from '../../ui/GestureButton';
import { Screen } from '../../ui/Screen';
import s from './Home.module.css';

/** S2 Start Menu: at most 4 main items (Hick's law); secondary actions in the corners. */
export function HomeScreen() {
  useScreen('home');
  const navigate = useApp((st) => st.navigate);
  const setPaused = useApp((st) => st.setPaused);
  const askConfirm = useApp((st) => st.askConfirm);
  const lastOrgan = useApp((st) => st.lastOrgan);
  const [organs, setOrgans] = useState<Organ[]>([]);
  useEffect(() => void loadOrgans().then(setOrgans), []);
  const last = organs.find((o) => o.id === lastOrgan);

  useBindings([B.point(), B.dwell(), B.tap(), B.menu(() => setPaused(true))]);

  return (
    <Screen crumbs={['Home']} back={false}>
      <div className={s.wrap}>
        <div className={s.logo} aria-hidden>
          <img src={contentUrl('thumbs/heart.png')} alt="" />
        </div>
        <h1 className={s.title}>{APP_NAME}</h1>
        <p className={s.tagline}>Learn anatomy with your hands: point with the pen, gesture with the other hand.</p>
        <div className={s.menu}>
          <GestureButton id="home:start" label="Start studying" icon="▶" variant="primary" onSelect={() => navigate({ name: 'library' })} />
          {last && (
            <GestureButton
              id="home:continue"
              label={`Continue: ${last.name}`}
              icon="↻"
              onSelect={() => navigate({ name: 'viewer', params: { organ: last.id } })}
            />
          )}
          <GestureButton id="home:tutorial" label="Tutorial: learn the gestures" icon="?" onSelect={() => navigate({ name: 'tutorial' })} />
          <GestureButton id="home:settings" label="Settings" icon="⚙" onSelect={() => navigate({ name: 'settings' })} />
        </div>
        <GestureButton id="home:about" label="About & credits" icon="ⓘ" className={`${s.corner} ${s.about}`} onSelect={() => navigate({ name: 'about' })} />
        <GestureButton
          id="home:exit"
          label="Exit"
          icon="⏻"
          variant="destructive"
          className={`${s.corner} ${s.exit}`}
          onSelect={() =>
            askConfirm({
              title: `Exit ${APP_NAME}?`,
              body: 'Your settings are kept for next time.',
              confirmLabel: 'Exit',
              onConfirm: () => navigate({ name: 'goodbye' }),
            })
          }
        />
      </div>
    </Screen>
  );
}
