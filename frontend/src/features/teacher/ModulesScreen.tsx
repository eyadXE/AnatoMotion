import { useEffect, useState } from 'react';
import { apiAssetUrl } from '../../core/api';
import { contentUrl, SYSTEM_COLOR_VAR } from '../../core/content';
import {
  addToModule,
  classModules,
  listModules,
  myModules,
  removeFromModule,
  type Enrolment,
  type Module,
} from '../../core/modules';
import { useAuth, type PublicUser } from '../../core/auth';
import { log } from '../../core/logger';
import { completeRoute } from '../../core/routeTiming';
import { currentRoute, useApp } from '../../core/store';
import { useScreen } from '../../core/useScreen';
import { B, useBindings } from '../../input/bindings';
import { GestureButton } from '../../ui/GestureButton';
import { Screen } from '../../ui/Screen';
import s from './Teacher.module.css';

/**
 * The teacher's two operations, done by pointing (Phase IV item 1).
 *
 * Pick a module, then dwell on a student to put them in it and dwell again to
 * take them out. The card shows which it is, so the gesture is reversible and
 * the state is never in doubt - the thing an air interface gets wrong most
 * often is leaving you unsure whether anything happened.
 */
export function ModulesScreen() {
  useScreen('modules');
  const picked = useApp((st) => currentRoute(st).params?.organ);
  const navigate = useApp((st) => st.navigate);
  const back = useApp((st) => st.back);
  const setPaused = useApp((st) => st.setPaused);
  const showToast = useApp((st) => st.showToast);

  const [modules, setModules] = useState<Module[]>([]);
  const [students, setStudents] = useState<PublicUser[]>([]);
  const [enrolled, setEnrolled] = useState<Record<string, Record<string, Enrolment>>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [mine, setMine] = useState<Record<string, Enrolment>>({});
  const isTeacher = useAuth((st) => st.user?.role === 'teacher');

  useEffect(() => void listModules().then(setModules), []);

  async function refresh() {
    if (!isTeacher) {
      setMine(await myModules());
      return;
    }
    const data = await classModules();
    setEnrolled(data.modules);
    setStudents(data.students);
  }
  useEffect(() => void refresh().catch(() => undefined), [isTeacher]);

  const module = modules.find((m) => m.id === picked);
  const inModule = (studentId: string) => Boolean(picked && enrolled[picked]?.[studentId]);

  async function toggle(student: PublicUser) {
    if (!picked || busy) return;
    const on = inModule(student.id);
    setBusy(student.id);
    try {
      if (on) await removeFromModule(picked, student.id);
      else await addToModule(picked, student.id);
      log({ event: 'select', targetId: `module:${picked}:${on ? 'remove' : 'add'}`, method: 'dwell', dwellMs: 0 });
      showToast(on ? `${student.name} removed from ${module?.name}` : `${student.name} added to ${module?.name}`);
      await refresh();
    } catch {
      showToast('Could not change that — is the service running?');
    } finally {
      setBusy(null);
    }
  }

  useBindings([
    B.point(),
    B.dwell(picked ? 'Add or remove' : 'Open'),
    B.tap(picked ? 'Add or remove now' : 'Open now'),
    B.back(back),
    B.menu(() => setPaused(true)),
    B.stroke('sweep_right', 'Back', back),
  ]);

  // ---- a student: the modules they have been given ----
  if (!isTeacher) {
    const given = modules.filter((m) => mine[m.id]);
    return (
      <Screen crumbs={['My modules']}>
        <div className={s.wrap}>
          <div className={s.head}>
            <h1>My modules</h1>
            <p>
              {given.length
                ? 'Open one to study the model and its material. The quiz comes at the end.'
                : 'Nothing yet — your teacher gives these out.'}
            </p>
          </div>
          <div className={s.grid}>
            {given.map((m) => {
              const result = mine[m.id]?.result;
              return (
                <GestureButton
                  key={m.id}
                  id={`mymodule:${m.id}`}
                  className={s.card}
                  variant="primary"
                  ariaLabel={`Open the ${m.name} module`}
                  icon={<img className={s.thumb} src={contentUrl(m.thumb)} alt="" />}
                  label={
                    <span>
                      <b>{m.name}</b>
                      <small>
                        {result ? `Quiz done — ${result.score}/${result.total}` : `${m.questions} questions at the end`}
                      </small>
                    </span>
                  }
                  onSelect={() => {
                    completeRoute(m.id);
                    navigate({ name: 'viewer', params: { organ: m.id, module: m.id } });
                  }}
                />
              );
            })}
          </div>
        </div>
      </Screen>
    );
  }

  // ---- a teacher, step 1: choose a module ----
  if (!picked) {
    return (
      <Screen crumbs={['Teaching', 'Modules']}>
        <div className={s.wrap}>
          <div className={s.head}>
            <h1>Modules</h1>
            <p>Each one is an organ with its model, its material and its quiz. Choose one to give out.</p>
          </div>
          <div className={s.grid}>
            {modules.map((m) => {
              const count = Object.keys(enrolled[m.id] ?? {}).length;
              return (
                <GestureButton
                  key={m.id}
                  id={`module:${m.id}`}
                  className={s.card}
                  ariaLabel={`${m.name} module, ${count} students`}
                  icon={<img className={s.thumb} src={contentUrl(m.thumb)} alt="" />}
                  label={
                    <span>
                      <b>{m.name}</b>
                      <small>
                        {count} student{count === 1 ? '' : 's'} · {m.questions} questions
                      </small>
                    </span>
                  }
                  onSelect={() => navigate({ name: 'modules', params: { organ: m.id } })}
                />
              );
            })}
          </div>
        </div>
      </Screen>
    );
  }

  // ---- step 2: put students in, or take them out ----
  return (
    <Screen crumbs={['Teaching', 'Modules', module?.name ?? picked]}>
      <div className={s.wrap}>
        <div className={s.head}>
          <h1>{module?.name}</h1>
          <p>Hold still on a student to give them this module. Hold again to take it away.</p>
        </div>
        {students.length === 0 ? (
          <p className={s.empty}>
            No students yet. They sign themselves up by face from the welcome screen.
          </p>
        ) : (
          <div className={s.grid}>
            {students.map((student) => {
              const on = inModule(student.id);
              const initials = student.name
                .split(/\s+/)
                .slice(0, 2)
                .map((w) => w[0]?.toUpperCase() ?? '')
                .join('');
              const entry = picked ? enrolled[picked]?.[student.id] : undefined;
              const result = entry?.result;
              return (
                <GestureButton
                  key={student.id}
                  id={`module:student:${student.id}`}
                  className={`${s.card} ${on ? s.cardOn : ''}`}
                  selected={on}
                  disabled={busy !== null}
                  ariaLabel={`${student.name}${on ? ', has this module' : ', does not have this module'}`}
                  icon={
                    student.avatarPhoto ? (
                      <img className={s.avatar} src={apiAssetUrl(student.avatarPhoto)} alt="" />
                    ) : (
                      <span
                        className={s.avatar}
                        style={{ background: `var(${SYSTEM_COLOR_VAR.cardiovascular})` }}
                        aria-hidden
                      >
                        {initials}
                      </span>
                    )
                  }
                  label={
                    <span>
                      <b>{student.name}</b>
                      <small>
                        {on
                          ? result
                            ? `Scored ${result.score}/${result.total}`
                            : 'Has it — not taken the quiz yet'
                          : 'Not in this module'}
                      </small>
                    </span>
                  }
                  onSelect={() => void toggle(student)}
                />
              );
            })}
          </div>
        )}
      </div>
    </Screen>
  );
}
