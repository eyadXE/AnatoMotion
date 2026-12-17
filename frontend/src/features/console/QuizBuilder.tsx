import { useEffect, useMemo, useState } from 'react';
import { ApiError } from '../../core/api';
import type { OrganContent } from '../../core/content';
import { buildQuiz, byTopic, loadQuestionBank, type BankQuestion, type QuizQuestion } from '../../core/quiz';
import { createQuestion, deleteQuestion, listQuestions, type BankEntry } from '../../core/teaching';
import s from '../../ui/desk.module.css';

type Source = 'bank' | 'mine' | 'generated';

const BLANK = { prompt: '', options: ['', '', '', ''], answer: 0, topic: '' };

/**
 * Where a teacher puts a quiz together, from three sources:
 *
 * 1. **Ready-made** - questions shipped with the content, one bank per organ,
 *    so a quiz can be set without writing anything;
 * 2. **Your questions** - multiple-choice questions this teacher has written,
 *    kept in the backend so they survive to next term;
 * 3. **Point at it** - generated from the structures ticked for study, which
 *    are the questions that need the 3D model.
 *
 * Whatever is ticked is **copied into the assignment**, so editing or deleting
 * a question later cannot change a quiz a student has already sat.
 */
export function QuizBuilder({
  organId,
  organName,
  content,
  parts,
  value,
  onChange,
}: {
  organId: string;
  organName: string;
  content: OrganContent | null;
  parts: string[];
  value: QuizQuestion[];
  onChange: (questions: QuizQuestion[]) => void;
}) {
  const [source, setSource] = useState<Source>('bank');
  const [bank, setBank] = useState<BankQuestion[]>([]);
  const [mine, setMine] = useState<BankEntry[]>([]);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [draft, setDraft] = useState({ ...BLANK });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Switching organ changes every list, so start the selection again.
  useEffect(() => {
    setPicked(new Set());
    void loadQuestionBank(organId).then(setBank);
    void listQuestions(organId).then(setMine).catch(() => setMine([]));
  }, [organId]);

  /** "Point at the mitral valve" for each structure ticked for study. */
  const generated = useMemo(
    () => (content && parts.length ? buildQuiz(content, parts, parts.length).filter((q) => q.type === 'point') : []),
    [content, parts],
  );

  const everything = useMemo(
    () => [...bank, ...(mine as unknown as BankQuestion[]), ...generated],
    [bank, mine, generated],
  );

  // Report the picked questions upward, renumbered, whenever the choice changes.
  useEffect(() => {
    const chosen = everything.filter((q) => picked.has(q.id));
    onChange(chosen.map((q, i) => ({ ...q, id: `q${i + 1}` })));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [picked, everything]);

  function toggle(id: string) {
    setPicked((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function pickAll(ids: string[], on: boolean) {
    setPicked((prev) => {
      const next = new Set(prev);
      for (const id of ids) (on ? next.add(id) : next.delete(id));
      return next;
    });
  }

  async function addOwn() {
    setBusy(true);
    setError(null);
    try {
      const created = await createQuestion({
        organ: organId,
        type: 'choice',
        prompt: draft.prompt,
        options: draft.options,
        answer: draft.answer,
        topic: draft.topic || undefined,
      });
      setMine((prev) => [created, ...prev]);
      setPicked((prev) => new Set(prev).add(created.id));
      setDraft({ ...BLANK });
      setSource('mine');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not save the question.');
    } finally {
      setBusy(false);
    }
  }

  async function removeOwn(id: string) {
    try {
      await deleteQuestion(id);
      setMine((prev) => prev.filter((q) => q.id !== id));
      setPicked((prev) => {
        const next = new Set(prev);
        next.delete(id);
        return next;
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not remove it.');
    }
  }

  const filled = draft.options.filter((o) => o.trim()).length;
  const canAdd = draft.prompt.trim().length > 4 && filled >= 2 && !!draft.options[draft.answer]?.trim() && !busy;

  const list = source === 'bank' ? bank : source === 'mine' ? (mine as unknown as BankQuestion[]) : generated;
  const groups = source === 'generated' ? [['Point at it on the model', generated] as [string, BankQuestion[]]] : byTopic(list);

  return (
    <div className={s.field} style={{ gap: 'var(--space-2)' }}>
      <div className={s.actions} style={{ justifyContent: 'space-between' }}>
        <span className={s.label}>Quiz — {value.length} question{value.length === 1 ? '' : 's'} chosen</span>
        {value.length > 0 && (
          <button className={s.link} type="button" onClick={() => setPicked(new Set())}>
            Clear
          </button>
        )}
      </div>

      <div className={s.tabs} role="tablist" aria-label="Question source">
        {([
          ['bank', `Ready-made (${bank.length})`],
          ['mine', `Your questions (${mine.length})`],
          ['generated', `Point at it (${generated.length})`],
        ] as [Source, string][]).map(([id, label]) => (
          <button
            key={id}
            role="tab"
            aria-selected={source === id}
            className={`${s.tab} ${source === id ? s.tabOn : ''}`}
            onClick={() => setSource(id)}
          >
            {label}
          </button>
        ))}
      </div>

      {source === 'generated' && generated.length === 0 && (
        <p className={s.empty}>Tick some structures on the left and they become "point at it" questions.</p>
      )}
      {source === 'bank' && bank.length === 0 && (
        <p className={s.empty}>No ready-made questions for {organName} yet.</p>
      )}
      {source === 'mine' && mine.length === 0 && (
        <p className={s.empty}>You have not written any questions for {organName} yet. Add one below.</p>
      )}

      <div className={s.bankList}>
        {groups.map(([topic, questions]) => (
          <div key={topic} className={s.bankGroup}>
            <div className={s.bankGroupHead}>
              <b>{topic}</b>
              <button
                className={s.link}
                type="button"
                onClick={() => pickAll(questions.map((q) => q.id), !questions.every((q) => picked.has(q.id)))}
              >
                {questions.every((q) => picked.has(q.id)) ? 'none' : 'all'}
              </button>
            </div>
            {questions.map((q) => (
              <label className={s.bankItem} key={q.id}>
                <input type="checkbox" checked={picked.has(q.id)} onChange={() => toggle(q.id)} />
                <span>
                  {q.prompt}
                  {q.options && <small> {q.options.map((o, i) => (i === q.answer ? `✓ ${o}` : o)).join(' · ')}</small>}
                </span>
                {source === 'mine' && (
                  <button
                    className={`${s.button} ${s.danger} ${s.small}`}
                    type="button"
                    onClick={() => void removeOwn(q.id)}
                  >
                    Remove
                  </button>
                )}
              </label>
            ))}
          </div>
        ))}
      </div>

      <details className={s.addQuestion}>
        <summary>Add your own multiple-choice question</summary>
        <div className={s.field} style={{ gap: 'var(--space-2)', marginTop: 'var(--space-2)' }}>
          <input
            className={s.input}
            aria-label="Question"
            placeholder={`Question about the ${organName.toLowerCase()}`}
            value={draft.prompt}
            onChange={(e) => setDraft({ ...draft, prompt: e.target.value })}
          />
          {draft.options.map((option, i) => (
            <label className={s.optionRow} key={i}>
              <input
                type="radio"
                name="correct-option"
                checked={draft.answer === i}
                onChange={() => setDraft({ ...draft, answer: i })}
                aria-label={`Option ${i + 1} is correct`}
              />
              <input
                className={s.input}
                aria-label={`Option ${i + 1}`}
                placeholder={i < 2 ? `Option ${i + 1}` : `Option ${i + 1} (optional)`}
                value={option}
                onChange={(e) => {
                  const options = [...draft.options];
                  options[i] = e.target.value;
                  setDraft({ ...draft, options });
                }}
              />
            </label>
          ))}
          <input
            className={s.input}
            aria-label="Topic"
            placeholder="Topic (optional), e.g. Valves"
            value={draft.topic}
            onChange={(e) => setDraft({ ...draft, topic: e.target.value })}
          />
          <p className={s.sub} style={{ fontSize: 'var(--fs-caption)' }}>
            Select the radio button beside the correct answer. Two to four options.
          </p>
          <button className={`${s.button} ${s.primary}`} type="button" disabled={!canAdd} onClick={() => void addOwn()}>
            {busy ? 'Saving…' : 'Save question'}
          </button>
        </div>
      </details>

      {error && (
        <p className={s.error} role="alert">
          <span aria-hidden>!</span>
          {error}
        </p>
      )}
    </div>
  );
}
