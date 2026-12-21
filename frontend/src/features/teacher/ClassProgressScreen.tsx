import { useEffect, useState } from 'react';
import { apiAssetUrl } from '../../core/api';
import { contentUrl, SYSTEM_COLOR_VAR } from '../../core/content';
import type { HeatmapData } from '../../core/heatmap';
import { classProgress, listModules, type ClassRow, type Module } from '../../core/modules';
import { useApp } from '../../core/store';
import { useScreen } from '../../core/useScreen';
import { B, useBindings } from '../../input/bindings';
import { HeatmapView } from '../../ui/HeatmapView';
import { Screen } from '../../ui/Screen';
import s from './Teacher.module.css';

/**
 * How the class is getting on (Phase IV items 1, 7 and 8).
 *
 * One row per student, one chip per module they have: the score if they have
 * sat the quiz, the questions they looked stuck on (item 7), and where their
 * attention went (item 8). Read-only, so it needs no targets - the pointer is
 * only used to scroll and go back.
 *
 * ## Reading the attention figures (R10)
 *
 * Each sat quiz carries how much of it the student spent looking at the screen
 * and how often their attention left it. **They are described, not scored.**
 * A webcam gaze estimate is good to about a hand's width, so "74 % on screen,
 * looked away twice" is a prompt to ask the student a question - it is not
 * evidence of anything, and the page says so where a teacher will read it.
 */
export function ClassProgressScreen() {
  useScreen('class');
  const setPaused = useApp((st) => st.setPaused);
  const [rows, setRows] = useState<ClassRow[] | null>(null);
  const [modules, setModules] = useState<Module[]>([]);

  useEffect(() => {
    void listModules().then(setModules);
    void classProgress()
      .then(setRows)
      .catch(() => setRows([]));
  }, []);

  useBindings([
    B.point(),
    B.dwell(),
    B.menu(() => setPaused(true)),
  ]);

  const nameOf = (id: string) => modules.find((m) => m.id === id)?.name ?? id;

  return (
    <Screen crumbs={['Teaching', 'Class progress']}>
      <div className={s.wrap}>
        <div className={s.head}>
          <h1>Class progress</h1>
          <p>
            Each chip is a module. A score means the quiz is done. 👁 is how much of the quiz the student spent
            looking at the screen — a webcam estimate good to about a hand's width, so treat it as a reason to ask,
            not as evidence.
          </p>
        </div>

        {rows === null ? (
          <p className={s.empty}>Loading…</p>
        ) : rows.length === 0 ? (
          <p className={s.empty}>No students yet. They sign themselves up by face from the welcome screen.</p>
        ) : (
          <div className={s.rows}>
            {rows.map((row) => {
              const initials = row.user.name
                .split(/\s+/)
                .slice(0, 2)
                .map((w) => w[0]?.toUpperCase() ?? '')
                .join('');
              const given = Object.entries(row.modules ?? {});
              return (
                <div className={s.row} key={row.user.id}>
                  <div className={s.who}>
                    {row.user.avatarPhoto ? (
                      <img className={s.avatar} src={apiAssetUrl(row.user.avatarPhoto)} alt="" />
                    ) : (
                      <span
                        className={s.avatar}
                        style={{ background: `var(${SYSTEM_COLOR_VAR.nervous})` }}
                        aria-hidden
                      >
                        {initials}
                      </span>
                    )}
                    <span>
                      <b>{row.user.name}</b>
                      <small>{row.progress?.partsViewed?.length ?? 0} structures opened</small>
                    </span>
                  </div>

                  {given.length === 0 ? (
                    <span className={`${s.chip} ${s.chipTodo}`}>No modules yet</span>
                  ) : (
                    <div className={s.chips}>
                      {given.map(([moduleId, entry]) => {
                        const result = entry.result;
                        const good = result && result.total > 0 && result.score / result.total >= 0.8;
                        const attention = result?.attention as HeatmapData | null | undefined;
                        return (
                          <span
                            key={moduleId}
                            className={`${s.chip} ${result ? (good ? s.chipGood : s.chipWarn) : s.chipTodo}`}
                          >
                            <img className={s.thumb} style={{ width: 28, height: 28 }}
                                 src={contentUrl(`thumbs/${moduleId}.png`)} alt="" />
                            <span>
                              <b>{nameOf(moduleId)}</b>
                              {result ? (
                                <small style={{ display: 'block' }}>
                                  {result.score}/{result.total} · {Math.round(result.durationS)} s
                                  {result.confused.length > 0 && (
                                    <span className={s.struggled}> · stuck on {result.confused.join(', ')}</span>
                                  )}
                                </small>
                              ) : (
                                <small style={{ display: 'block' }}>
                                  {entry.quizAssigned ? 'quiz open, not taken' : 'material only'}
                                </small>
                              )}
                              {/* R10: shown whatever was measured. Hiding it
                                  when the student skipped gaze calibration made
                                  the whole feature look missing. */}
                              {result?.focus?.endedEarly && (
                                <small className={s.closedEarly}>
                                  ⚠ Closed early — attention left the quiz a second time after a warning
                                </small>
                              )}
                              {result?.focus && (
                                <small
                                  className={`${s.focus} ${result.focus.lookAways >= 3 || result.focus.endedEarly ? s.focusPoor : ''}`}
                                >
                                  👁{' '}
                                  {result.focus.calibrated
                                    ? `${result.focus.onScreenPct}% on screen`
                                    : `${result.focus.facePresentPct}% face in view (gaze not calibrated)`}
                                  {result.focus.lookAways > 0
                                    ? ` · away ${result.focus.lookAways}× (longest ${result.focus.longestAwayS}s)`
                                    : ' · attention never left'}
                                  {result.focus.alerts > 0
                                    ? ` · ${result.focus.alerts} alert${result.focus.alerts === 1 ? '' : 's'}`
                                    : ''}
                                </small>
                              )}
                            </span>
                            {attention?.samples ? (
                              <span className={s.heatCell}>
                                <HeatmapView data={attention} width={150} height={84} />
                                <small className={s.heatLabel}>where they looked</small>
                              </span>
                            ) : result ? (
                              <small className={s.heatNone}>no gaze recorded</small>
                            ) : null}
                          </span>
                        );
                      })}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </Screen>
  );
}
