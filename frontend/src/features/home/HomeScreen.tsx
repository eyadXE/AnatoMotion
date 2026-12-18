import { useCallback, useEffect, useState } from 'react';
import { APP_NAME } from '../../app.config';
import { useAuth } from '../../core/auth';
import { useContext } from '../../core/context';
import { flushProfileSync } from '../../core/profileSync';
import { contentUrl } from '../../core/content';
import { useApp } from '../../core/store';
import { myModules, type Enrolment } from '../../core/modules';
import { useCardRoute } from '../../core/cardRoute';
import { loadOrgans, type Organ } from '../../core/content';
import { beginRoute, completeRoute } from '../../core/routeTiming';
import { useScreen } from '../../core/useScreen';
import { B, useBindings } from '../../input/bindings';
import { GestureButton } from '../../ui/GestureButton';
import { Screen } from '../../ui/Screen';
import s from './Home.module.css';

/**
 * S2 Start Menu, as a student sees it.
 *
 * **A student has no library.** The organ library used to sit here as "Start
 * studying", which meant anybody could open any organ whether or not a teacher
 * had given it to them - and an organ opened that way arrived without its quiz,
 * because the quiz belongs to the module rather than to the model. Both
 * complaints had the same cause: two doors into the viewer, only one of which
 * carried the module. There is now one door, and the library is the teacher's
 * lecture chooser.
 *
 * So this screen is the junction for the three routes to the same place, which
 * is what the experiment compares (item 2):
 *
 * * **gesture** - open, close and open the hand;
 * * **object** - hold an organ card up to the camera, which goes straight into
 *   that one module rather than to the list;
 * * **pointer** - the button, which is the baseline both are measured against.
 */
export function HomeScreen() {
  useScreen('home');
  const navigate = useApp((st) => st.navigate);
  const setPaused = useApp((st) => st.setPaused);
  const askConfirm = useApp((st) => st.askConfirm);
  const user = useAuth((st) => st.user);
  const logout = useAuth((st) => st.logout);
  const lectureMode = useContext((c) => c.lectureMode);
  const showToast = useApp((st) => st.showToast);
  const [mine, setMine] = useState<Record<string, Enrolment>>({});
  const [organs, setOrgans] = useState<Organ[]>([]);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    void myModules()
      .then(setMine)
      .catch(() => setMine({}))
      .finally(() => setLoaded(true));
  }, []);
  useEffect(() => void loadOrgans().then(setOrgans), []);

  const isTeacher = user?.role === 'teacher';
  const moduleCount = Object.keys(mine).length;
  const quizzesToDo = Object.values(mine).filter((e) => e.quizAssigned && !e.result).length;

  // A quiz still to sit is the "work outstanding" signal the context rules read.
  useEffect(() => {
    useContext.getState().setDueSoon(quizzesToDo > 0);
  }, [quizzesToDo]);

  const openModules = (how: 'gesture' | 'pointer') => {
    beginRoute(how);
    navigate({ name: 'modules' });
  };

  /**
   * The object route: a card goes **straight into its module**, skipping the
   * list. That one-step-versus-two difference is the whole comparison, and the
   * route timing records which one was taken.
   *
   * A card for a module this student does not have says so and stays put.
   * Opening a lesson nobody gave them would be a worse answer than a sentence.
   */
  const onCard = useCallback(
    (msg: { organ: string }) => {
      if (isTeacher) return;
      const name = organs.find((o) => o.id === msg.organ)?.name ?? msg.organ;
      if (!mine[msg.organ]) {
        showToast(`${name} is not one of your modules yet.`);
        return;
      }
      beginRoute('object');
      completeRoute(msg.organ);
      navigate({ name: 'viewer', params: { organ: msg.organ, module: msg.organ } });
    },
    [isTeacher, mine, organs, navigate, showToast],
  );
  useCardRoute(onCard, !isTeacher && loaded);

  useBindings([
    B.point(),
    B.dwell(),
    B.tap(),
    B.menu(() => setPaused(true)),
    ...(isTeacher ? [] : [B.pump('My modules', () => openModules('gesture'))]),
  ]);

  return (
    <Screen crumbs={['Home']} back={false}>
      <div className={s.wrap}>
        <div className={s.logo} aria-hidden>
          <img src={contentUrl('thumbs/heart.png')} alt="" />
        </div>
        <h1 className={s.title}>{user ? `Welcome back, ${user.name.split(/\s+/)[0]}.` : APP_NAME}</h1>

        {isTeacher ? (
          <>
            <p className={s.tagline}>Give out modules, see how the class is getting on, or teach from the model.</p>
            <div className={s.menu}>
              <GestureButton
                id="home:console"
                label={lectureMode ? 'End lecture · back to teaching' : 'Teaching'}
                icon="☰"
                variant="primary"
                ariaLabel={lectureMode ? 'End lecture and return to teaching' : 'Teaching: modules and class progress'}
                onSelect={() => {
                  useContext.getState().setLectureMode(false);
                  navigate({ name: 'teacher' });
                }}
              />
              <GestureButton
                id="home:tutorial"
                label="Tutorial: learn the gestures"
                icon="?"
                onSelect={() => navigate({ name: 'tutorial' })}
              />
              <GestureButton
                id="home:settings"
                label="Settings"
                icon="⚙"
                onSelect={() => navigate({ name: 'settings' })}
              />
            </div>
          </>
        ) : (
          <>
            <p className={s.tagline}>
              {loaded && moduleCount === 0
                ? 'Your teacher has not given you a module yet. It will appear here as soon as they do.'
                : 'Everything your teacher has given you is behind one button — and two shortcuts to it.'}
            </p>
            <div className={s.menu}>
              <GestureButton
                id="home:modules"
                icon="▦"
                variant="primary"
                className={s.moduleStrip}
                label={
                  <span>
                    My modules
                    <small>
                      {loaded
                        ? moduleCount === 0
                          ? 'Nothing yet'
                          : `${moduleCount} module${moduleCount === 1 ? '' : 's'}` +
                            (quizzesToDo
                              ? ` · ${quizzesToDo} quiz${quizzesToDo === 1 ? '' : 'zes'} to do`
                              : ' · no quiz waiting')
                        : 'Loading…'}
                    </small>
                  </span>
                }
                ariaLabel={`My modules: ${moduleCount} from your teacher`}
                onSelect={() => openModules('pointer')}
              />
              <div className={s.routes}>
                <p className={s.routesHead}>Two faster ways in</p>
                <p>
                  <b>✊ Open, close, open</b> your gesture hand — the module list.
                </p>
                <p>
                  <b>📱 Hold an organ card</b> up to the camera — straight into that one module.
                </p>
              </div>
              <GestureButton
                id="home:tutorial"
                label="Tutorial: learn the gestures"
                icon="?"
                onSelect={() => navigate({ name: 'tutorial' })}
              />
              <GestureButton
                id="home:settings"
                label="Settings"
                icon="⚙"
                onSelect={() => navigate({ name: 'settings' })}
              />
            </div>
          </>
        )}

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