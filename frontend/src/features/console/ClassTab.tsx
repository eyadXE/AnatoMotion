import { useEffect, useState } from 'react';
import { ApiError } from '../../core/api';
import { classView, type Assignment, type ClassRow } from '../../core/teaching';
import { Avatar } from '../../ui/DeskScreen';
import { HeatmapView } from '../../ui/HeatmapView';
import type { HeatmapData } from '../../core/heatmap';
import s from '../../ui/desk.module.css';

/**
 * Class view: the teacher's end of the scenario loop.
 *
 * Per student: what they have opened, whether they handed the quiz in, and
 * their score. Later phases extend the same table - item 7 adds the questions
 * students looked confused on, item 8 adds where their attention went - which
 * is why the row is built from one `/api/class` call rather than three.
 */
export function ClassTab() {
  const [data, setData] = useState<{ assignments: Assignment[]; students: ClassRow[] } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void classView()
      .then(setData)
      .catch((err) => setError(err instanceof ApiError ? err.message : 'Could not load the class view.'));
  }, []);

  if (error) {
    return (
      <p className={s.error} role="alert">
        <span aria-hidden>!</span>
        {error}
      </p>
    );
  }
  if (!data) return <p className={s.empty}>Loading…</p>;
  if (data.students.length === 0) return <p className={s.empty}>No students yet.</p>;

  return (
    <section className={s.field} style={{ gap: 'var(--space-3)' }}>
      <h2 className={s.sectionTitle}>Class progress</h2>
      <table className={s.table}>
        <thead>
          <tr>
            <th>Student</th>
            <th>Structures opened</th>
            <th>Tutorial</th>
            {data.assignments.map((a) => (
              <th key={a.id}>{a.title}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.students.map((row) => (
            <tr key={row.user.id}>
              <td>
                <div className={s.who}>
                  <Avatar name={row.user.name} color={row.user.avatarColor} />
                  <span>
                    <b>{row.user.name}</b>
                    <small>@{row.user.username}</small>
                  </span>
                </div>
              </td>
              <td>{row.progress?.partsViewed?.length ?? 0}</td>
              <td>
                {row.progress?.tutorialDone ? (
                  <span className={`${s.pill} ${s.pillGood}`}>Done</span>
                ) : (
                  <span className={s.pill}>Not yet</span>
                )}
              </td>
              {data.assignments.map((a) => {
                const sub = row.submissions?.[a.id];
                if (!sub) {
                  return (
                    <td key={a.id}>
                      <span className={s.pill}>Not handed in</span>
                    </td>
                  );
                }
                const good = sub.total > 0 && sub.score / sub.total >= 0.8;
                return (
                  <td key={a.id}>
                    <span className={`${s.pill} ${good ? s.pillGood : s.pillWarn}`}>
                      {sub.score}/{sub.total}
                    </span>
                    {sub.durationS > 0 && (
                      <small style={{ display: 'block', color: 'var(--text-muted)' }}>
                        {Math.round(sub.durationS)} s
                      </small>
                    )}
                    {sub.confused?.length > 0 && (
                      <small style={{ display: 'block', color: 'var(--warning)' }}>
                        struggled on {sub.confused.join(', ')}
                      </small>
                    )}
                    {(sub.attention as HeatmapData | null)?.samples ? (
                      <HeatmapView data={sub.attention as HeatmapData} width={220} height={124} />
                    ) : null}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
