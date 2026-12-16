import { useEffect, useState } from 'react';
import { APP_NAME } from '../../app.config';
import { useAuth } from '../../core/auth';
import { useContext } from '../../core/context';
import { contentUrl, loadOrgans, type Organ } from '../../core/content';
import { flushProfileSync } from '../../core/profileSync';
import { useApp } from '../../core/store';
import { listMyAssignments, type StudentAssignment } from '../../core/teaching';
import { useScreen } from '../../core/useScreen';
import { B, useBindings } from '../../input/bindings';
import { GestureButton } from '../../ui/GestureButton';
import { Screen } from '../../ui/Screen';
import s from './Home.module.css';

/** "due tomorrow", "due in 3 days", "overdue" - the time context the scenario leans on. */
function dueLabel(dueAt: number | null): string {
  if (!dueAt) return 'no deadline';
  const hours = (dueAt * 1000 - Date.now()) / 3_600_000;
  if (hours < 0) return 'overdue';
  if (hours < 12) return 'due today';
  if (hours < 36) return 'due tomorrow';
  return `due in ${Math.round(hours / 24)} days`;
}

/**
 * S2 Start Menu: at most 4 main items (Hick's law); secondary actions in the corners.
 *
 * What those four items are now depends on **who signed in** - the first and
 * cheapest piece of context awareness in the app:
 *
 * * a student with work due sees that assignment first, ahead of everything;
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
  const [assignments, setAssignments] = useState<StudentAssignment[]>([]);

  useEffect(() => void loadOrgans().then(setOrgans), []);
  useEffect(() => {
    void listMyAssignments()
      .then(setAssignments)
      .catch(() => setAssignments([]));
  }, []);

  // Tell the context service there is work due, so the rule table and the logs
  // both see the "when" signal.
  useEffect(() => {
    const soon = assignments.some(
      (a) => !a.submission && a.dueAt !== null && a.dueAt * 1000 - Date.now() < 36 * 3_600_000,
    );
    useContext.getState().setDueSoon(soon);
  }, [assignments]);

  const last = organs.find((o) => o.id === lastOrgan);
  const isTeacher = user?.role === 'teacher';
  // Soonest-due assignment that has not been handed in yet.
  const todo = assignments.find((a) => !a.submission);
  const todoOrgan = organs.find((o) => o.id === todo?.organ);

  useBindings([B.point(), B.dwell(), B.tap(), B.menu(() => setPaused(true))]);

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
          {todo && (
            <GestureButton
              id="home:assignment"
              icon="★"
              variant="primary"
              className={s.assignment}
              label={
                <span>
                  {todo.title}
                  <small>
                    assigned work · {todoOrgan?.name ?? todo.organ} · {todo.parts.length} structures ·{' '}
                    {dueLabel(todo.dueAt)}
                  </small>
                </span>
              }
              ariaLabel={`Open assigned work: ${todo.title}, ${dueLabel(todo.dueAt)}`}
              onSelect={() => navigate({ name: 'viewer', params: { organ: todo.organ, assignment: todo.id } })}
            />
          )}
          <GestureButton
            id="home:start"
            label="Start studying"
            icon="▶"
            variant={todo ? 'secondary' : 'primary'}
            onSelect={() => navigate({ name: 'library' })}
          />
          {isTeacher ? (
            <GestureButton
              id="home:console"
              label={lectureMode ? 'End lecture · back to console' : 'Teacher console'}
              icon="☰"
              ariaLabel={
                lectureMode
                  ? 'End lecture and return to the teacher console'
                  : 'Teacher console: students, assignments and class progress'
              }
              onSelect={() => {
                useContext.getState().setLectureMode(false);
                navigate({ name: 'console' });
              }}
            />
          ) : (
            !todo &&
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
