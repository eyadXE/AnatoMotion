import { useEffect, useMemo, useState } from 'react';
import { ApiError } from '../../core/api';
import type { PublicUser } from '../../core/auth';
import { loadOrgan, loadOrgans, type Organ, type OrganContent } from '../../core/content';
import { buildQuiz } from '../../core/quiz';
import { createAssignment, deleteAssignment, listAssignments, listUsers, type Assignment } from '../../core/teaching';
import s from '../../ui/desk.module.css';

/** Tomorrow at 09:00, as the default due date - the lecture scenario's "due tomorrow". */
function defaultDue(): string {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  d.setHours(9, 0, 0, 0);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/**
 * Assignments tab: pick an organ, tick the parts to study, and the quiz writes
 * itself.
 *
 * Building a five-question quiz is five ticks, not five forms: `buildQuiz`
 * turns each ticked part into a "point at it" question on the 3D model plus a
 * description-matching question, deterministically, so every student gets the
 * same quiz in the same order.
 */
export function AssignmentsTab() {
  const [organs, setOrgans] = useState<Organ[]>([]);
  const [students, setStudents] = useState<PublicUser[]>([]);
  const [assignments, setAssignments] = useState<Assignment[] | null>(null);
  const [organId, setOrganId] = useState('heart');
  const [content, setContent] = useState<OrganContent | null>(null);
  const [parts, setParts] = useState<string[]>([]);
  const [who, setWho] = useState<string[]>([]);
  const [title, setTitle] = useState('');
  const [due, setDue] = useState(defaultDue);
  const [questionCount, setQuestionCount] = useState(5);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function refresh() {
    try {
      setAssignments(await listAssignments());
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load assignments.');
    }
  }

  useEffect(() => {
    void loadOrgans().then(setOrgans);
    void listUsers()
      .then((all) => {
        const list = all.filter((u) => u.role === 'student');
        setStudents(list);
        setWho(list.map((u) => u.id)); // assign to the whole class by default
      })
      .catch(() => setStudents([]));
    void refresh();
  }, []);

  useEffect(() => {
    let live = true;
    setContent(null);
    setParts([]);
    void loadOrgan(organId).then((c) => {
      if (live) setContent(c);
    });
    return () => {
      live = false;
    };
  }, [organId]);

  const quiz = useMemo(
    () => (content && parts.length ? buildQuiz(content, parts, questionCount) : []),
    [content, parts, questionCount],
  );

  const organName = organs.find((o) => o.id === organId)?.name ?? organId;
  const ready = parts.length > 0 && who.length > 0 && !busy;

  function toggle(list: string[], id: string): string[] {
    return list.includes(id) ? list.filter((x) => x !== id) : [...list, id];
  }

  async function create() {
    setBusy(true);
    setError(null);
    try {
      await createAssignment({
        title: title.trim() || `${organName}: ${parts.length} structure${parts.length === 1 ? '' : 's'}`,
        organ: organId,
        parts,
        quiz,
        dueAt: due ? new Date(due).getTime() / 1000 : null,
        assignedTo: who,
      });
      setTitle('');
      setParts([]);
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not create the assignment.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={s.split}>
      <section className={s.field} style={{ gap: 'var(--space-3)' }}>
        <h2 className={s.sectionTitle}>New assignment</h2>

        <div className={s.field}>
          <label className={s.label} htmlFor="as-organ">
            Organ
          </label>
          <select id="as-organ" className={s.input} value={organId} onChange={(e) => setOrganId(e.target.value)}>
            {organs.map((o) => (
              <option key={o.id} value={o.id}>
                {o.name}
              </option>
            ))}
          </select>
        </div>

        <div className={s.field}>
          <span className={s.label}>Structures to study ({parts.length} ticked)</span>
          {content === null ? (
            <p className={s.empty}>Loading structures…</p>
          ) : (
            <div className={s.checkGrid}>
              {content.parts.map((p) => (
                <label className={s.check} key={p.id}>
                  <input type="checkbox" checked={parts.includes(p.id)} onChange={() => setParts(toggle(parts, p.id))} />
                  {p.name}
                </label>
              ))}
            </div>
          )}
        </div>

        <div className={s.row}>
          <div className={s.field}>
            <label className={s.label} htmlFor="as-title">
              Title (optional)
            </label>
            <input
              id="as-title"
              className={s.input}
              value={title}
              placeholder={`${organName}: heart valves`}
              onChange={(e) => setTitle(e.target.value)}
            />
          </div>
          <div className={s.field}>
            <label className={s.label} htmlFor="as-due">
              Due
            </label>
            <input id="as-due" className={s.input} type="datetime-local" value={due} onChange={(e) => setDue(e.target.value)} />
          </div>
        </div>

        <div className={s.field}>
          <label className={s.label} htmlFor="as-count">
            Quiz length
          </label>
          <select
            id="as-count"
            className={s.input}
            value={questionCount}
            onChange={(e) => setQuestionCount(Number(e.target.value))}
          >
            {[3, 5, 8, 10].map((n) => (
              <option key={n} value={n}>
                {n} questions
              </option>
            ))}
          </select>
        </div>

        <div className={s.field}>
          <span className={s.label}>Assign to ({who.length} of {students.length})</span>
          <div className={s.checkGrid}>
            {students.map((u) => (
              <label className={s.check} key={u.id}>
                <input type="checkbox" checked={who.includes(u.id)} onChange={() => setWho(toggle(who, u.id))} />
                {u.name}
              </label>
            ))}
          </div>
        </div>

        {quiz.length > 0 && (
          <div className={s.notice}>
            <b>Quiz preview ({quiz.length})</b>
            <ol style={{ margin: '8px 0 0', paddingLeft: '20px' }}>
              {quiz.map((q) => (
                <li key={q.id} style={{ marginBottom: 4 }}>
                  {q.prompt}
                  {q.type === 'choice' && q.options ? ` — ${q.options.join(' / ')}` : ' — point at it on the model'}
                </li>
              ))}
            </ol>
          </div>
        )}

        {error && (
          <p className={s.error} role="alert">
            <span aria-hidden>!</span>
            {error}
          </p>
        )}

        <button className={`${s.button} ${s.primary}`} disabled={!ready} onClick={() => void create()}>
          {busy ? 'Assigning…' : 'Assign to class'}
        </button>
      </section>

      <section className={s.field} style={{ gap: 'var(--space-3)' }}>
        <h2 className={s.sectionTitle}>Assigned</h2>
        {assignments === null ? (
          <p className={s.empty}>Loading…</p>
        ) : assignments.length === 0 ? (
          <p className={s.empty}>Nothing assigned yet.</p>
        ) : (
          <table className={s.table}>
            <thead>
              <tr>
                <th>Assignment</th>
                <th>Due</th>
                <th>Handed in</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {assignments.map((a) => {
                const handed = Object.values(a.submissions ?? {}).filter(Boolean).length;
                return (
                  <tr key={a.id}>
                    <td>
                      <b>{a.title}</b>
                      <small style={{ display: 'block', color: 'var(--text-muted)' }}>
                        {a.organ} · {a.parts.length} structures · {a.quiz.length} questions
                      </small>
                    </td>
                    <td>{a.dueAt ? new Date(a.dueAt * 1000).toLocaleString() : '—'}</td>
                    <td>
                      <span className={`${s.pill} ${handed === a.assignedTo.length && handed > 0 ? s.pillGood : ''}`}>
                        {handed}/{a.assignedTo.length}
                      </span>
                    </td>
                    <td>
                      <div className={s.rowActions}>
                        <button
                          className={`${s.button} ${s.danger} ${s.small}`}
                          disabled={busy}
                          onClick={() =>
                            void (async () => {
                              setBusy(true);
                              try {
                                await deleteAssignment(a.id);
                                await refresh();
                              } finally {
                                setBusy(false);
                              }
                            })()
                          }
                        >
                          Remove
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
