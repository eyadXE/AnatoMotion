import { APP_NAME } from '../../app.config';
import { useAuth } from '../../core/auth';
import { useContext } from '../../core/context';
import { flushProfileSync } from '../../core/profileSync';
import { useApp } from '../../core/store';
import { useScreen } from '../../core/useScreen';
import { B, useBindings } from '../../input/bindings';
import { GestureButton } from '../../ui/GestureButton';
import { Screen } from '../../ui/Screen';
import s from './Teacher.module.css';

/**
 * Where a teacher lands (Phase IV item 1).
 *
 * This replaced a keyboard console with three tabs. Everything here is a
 * pointing target, because there is no keyboard left in the app: give out
 * modules, see how the class is doing, or start a lecture.
 */
export function TeacherHomeScreen() {
  useScreen('teacher');
  const navigate = useApp((st) => st.navigate);
  const setPaused = useApp((st) => st.setPaused);
  const askConfirm = useApp((st) => st.askConfirm);
  const user = useAuth((st) => st.user);
  const logout = useAuth((st) => st.logout);

  useBindings([
    B.point(),
    B.dwell(),
    B.tap(),
    B.menu(() => setPaused(true)),
    B.pump('Modules', () => navigate({ name: 'modules' })),
  ]);

  return (
    <Screen crumbs={['Teaching']} back={false}>
      <div className={s.wrap}>
        <div className={s.head} style={{ justifyItems: 'center', textAlign: 'center' }}>
          <h1>{user?.name ?? APP_NAME}</h1>
          <p>Give out modules, see how the class is getting on, or teach from the model.</p>
        </div>
        <div className={s.menu}>
          <GestureButton
            id="teacher:modules"
            icon="▦"
            variant="primary"
            className={s.tall}
            label={
              <span>
                Modules & students<small>Put students in a module, and tick the box to open its quiz</small>
              </span>
            }
            onSelect={() => navigate({ name: 'modules' })}
          />
          <GestureButton
            id="teacher:class"
            icon="📈"
            className={s.tall}
            label={
              <span>
                Results<small>Quiz scores, where they struggled, and how much of the quiz they watched</small>
              </span>
            }
            onSelect={() => navigate({ name: 'class' })}
          />
          <GestureButton
            id="teacher:lecture"
            icon="▶"
            className={s.tall}
            label={
              <span>
                Start teaching<small>Choose a module, then the 3D model or the AR view — big labels for the room</small>
              </span>
            }
            onSelect={() => {
              useContext.getState().setLectureMode(true);
              navigate({ name: 'library' });
            }}
          />
          <GestureButton
            id="teacher:signout"
            icon="⇤"
            label="Sign out"
            onSelect={() =>
              askConfirm({
                title: 'Sign out?',
                body: 'The next person signs in with their own face.',
                confirmLabel: 'Sign out',
                onConfirm: () => {
                  flushProfileSync();
                  void logout();
                },
              })
            }
          />
        </div>
      </div>
    </Screen>
  );
}
