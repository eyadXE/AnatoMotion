import { useEffect, useState } from 'react';
import { APP_NAME } from '../../app.config';
import { useAuth } from '../../core/auth';
import { useContext } from '../../core/context';
import { contentUrl, loadOrgans, type Organ } from '../../core/content';
import { flushProfileSync } from '../../core/profileSync';
import { useApp } from '../../core/store';
import { listModules, myModules, type Enrolment, type Module } from '../../core/modules';
import { beginRoute } from '../../core/routeTiming';
import { useScreen } from '../../core/useScreen';
import { B, useBindings } from '../../input/bindings';
import { GestureButton } from '../../ui/GestureButton';
import { Screen } from '../../ui/Screen';
import s from './Home.module.css';

/**
 * S2 Start Menu: at most 4 main items (Hick's law); secondary actions in the corners.
 *
 * What those four items are now depends on **who signed in** - the first and
 * cheapest piece of context awareness in the app:
 *
 * * a student with a module still to finish sees it first, ahead of everything;
 * * a student without one sees "Continue: <last organ>", as before;
 * * a teacher sees the way back to their console.
 */
export function HomeScreen() {
  useScreen('home');
  const navigate = useApp((st) => st.navigate);
  const setPaused = useApp((st) => st.setPaused);
  const askConfirm = useApp((st) => st.askConfirm);
  const lastOrgan = useApp((st) => st.lastOrgan);
  const user = useAuth((st) => st.user);
  const logout = useAuth((st) => st.logout);
  const lectureMode = useContext((c) => c.lectureMode);
  const [organs, setOrgans] = useState<Organ[]>([]);
  const [modules, setModules] = useState<Module[]>([]);
  const [mine, setMine] = useState<Record<string, Enrolment>>({});

  useEffect(() => void loadOrgans().then(setOrgans), []);
  useEffect(() => void listModules().then(setModules), []);
  useEffect(() => {
    void myModules()
      .then(setMine)
      .catch(() => setMine({}));
  }, []);

  // A module with its quiz still to sit is the "work outstanding" signal the
  // context rules and the logs both read.
  const outstanding = modules.filter((m) => mine[m.id] && !mine[m.id]?.result);
  useEffect(() => {
    useContext.getState().setDueSoon(outstanding.length > 0);
  }, [outstanding.length]);

  const last = organs.find((o) => o.id === lastOrgan);
  const isTeacher = user?.role === 'teacher';
  const todo = outstanding[0];
  const moduleCount = modules.filter((m) => mine[m.id]).length;

  /**
   * The gesture route to your modules (Phase IV item 2): open, close and open
   * your hand. Only bound when there is something to open, so the legend never
   * advertises a gesture that would do nothing.
   */
  const openModules = () => {
    beginRoute('gesture');
    navigate({ name: 'modules' });
  };

  useBindings([
    B.point(),
    B.dwell(),
    B.tap(),
    B.menu(() => setPaused(true)),
    ...(!isTeacher && moduleCount > 0 ? [B.pump('My modules', openModules)] : []),
  ]);

  return (
    <Screen crumbs={['Home']} back={false}>
      <div className={s.wrap}>
        <div className={s.logo} aria-hidden>
          <img src={contentUrl('thumbs/heart.png')} alt="" />
        </div>
        <h1 className={s.title}>{APP_NAME}</h1>
        <p className={s.tagline}>
          {user ? `Welcome back, ${user.name.split(/\s+/)[0]}.` : ''} Learn anatomy with your hands: point with the pen,
          gesture with the other hand.
        </p>
        <div className={s.menu}>
          {!isTeacher && moduleCount > 0 && (
            <GestureButton
              id="home:modules"
              icon="▦"
              variant="primary"
              className={s.moduleStrip}
              label={
                <span>
                  My modules
                  <small>
                    {moduleCount} from your teacher
                    {todo ? ` · ${todo.name} quiz still to do` : ' · all quizzes done'}
                  </small>
                </span>
              }
              ariaLabel={`My modules: ${moduleCount} from your teacher`}
              onSelect={() => {
                beginRoute('pointer');
                navigate({ name: 'modules' });
              }}
            />
          )}
          <GestureButton
            id="home:start"
            label="Start studying"
            icon="▶"
            variant={moduleCount > 0 ? 'secondary' : 'primary'}
            onSelect={() => navigate({ name: 'library' })}
          />
          {isTeacher ? (
            <GestureButton
              id="home:console"
              label={lectureMode ? 'End lecture · back to teaching' : 'Teaching'}
              icon="☰"
              ariaLabel={
                lectureMode
                  ? 'End lecture and return to teaching'
                  : 'Teaching: modules and class progress'
              }
              onSelect={() => {
                useContext.getState().setLectureMode(false);
                navigate({ name: 'teacher' });
              }}
            />
          ) : (
            moduleCount === 0 &&
            last && (
              <GestureButton
                id="home:continue"
                label={`Continue: ${last.name}`}
                icon="↻"
                onSelect={() => navigate({ name: 'viewer', params: { organ: last.id } })}
              />
            )
          )}
          <GestureButton
            id="home:tutorial"
            label="Tutorial: learn the gestures"
            icon="?"
            onSelect={() => navigate({ name: 'tutorial' })}
          />
          <GestureButton id="home:settings" label="Settings" icon="⚙" onSelect={() => navigate({ name: 'settings' })} />
        </div>
        <GestureButton
          id="home:about"
          label="About & credits"
          icon="ⓘ"
          className={`${s.corner} ${s.about}`}
          onSelect={() => navigate({ name: 'about' })}
        />
        <GestureButton
          id="home:signout"
          label="Sign out"
          icon="⇤"
          className={`${s.corner} ${s.signout}`}
          ariaLabel="Sign out and release the camera"
          onSelect={() =>
            askConfirm({
              title: 'Sign out?',
              body: 'The camera is released and the next person signs in with their own account.',
              confirmLabel: 'Sign out',
              onConfirm: () => {
                flushProfileSync();
                void logout();
              },
            })
          }
        />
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
