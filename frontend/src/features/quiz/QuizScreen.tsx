import { useEffect, useRef, useState } from 'react';
import { useContext } from '../../core/context';
import { sessionHeatmap } from '../../core/heatmap';
import { loadOrgan, type OrganContent } from '../../core/content';
import { log } from '../../core/logger';
import { isCorrect, loadQuestionBank, type QuizQuestion } from '../../core/quiz';
import { currentRoute, useApp } from '../../core/store';
import { listModules, submitModuleResult, type Module } from '../../core/modules';
import { useScreen } from '../../core/useScreen';
import { B, useBindings } from '../../input/bindings';
import { useGestureTarget } from '../../input/useGestureTarget';
import { GestureButton } from '../../ui/GestureButton';
import { HeatmapView } from '../../ui/HeatmapView';
import { Screen } from '../../ui/Screen';
import { OrganScene, type SceneApi } from '../viewer/OrganScene';
import { useViewer } from '../viewer/viewerStore';
import s from './Quiz.module.css';

const FEEDBACK_MS = 1400;

interface Answer {
  questionId: string;
  given: string | number | null;
  correct: boolean;
  ms: number;
}

/**
 * S9 Quiz: the assigned questions, answered by pointing.
 *
 * The context (item 2) does the important work here. Setting the activity to
 * `quiz` makes the rule table hide the hover labels and the info panel, so the
 * student has to find the mitral valve from memory instead of reading its name
 * off the screen. Nothing in the quiz code hides anything itself - it just says
 * what is going on, and the rules follow.
 *
 * Both question types are answerable with the pen alone:
 *   `point`  - point at the structure on the 3D model and select it
 *   `choice` - four large buttons
 */
export function QuizScreen() {
  useScreen('quiz');
  const moduleId = useApp((st) => currentRoute(st).params?.module ?? '');
  const back = useApp((st) => st.back);
  const setPaused = useApp((st) => st.setPaused);
  const paused = useApp((st) => st.paused);
  const showToast = useApp((st) => st.showToast);

  const [module, setModule] = useState<Module | null>(null);
  const [questions, setQuestions] = useState<QuizQuestion[]>([]);
  const [content, setContent] = useState<OrganContent | null>(null);
  const [index, setIndex] = useState(0);
  const [answers, setAnswers] = useState<Answer[]>([]);
  const [feedback, setFeedback] = useState<'right' | 'wrong' | null>(null);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const api = useRef<SceneApi | null>(null);
  const stage = useRef<HTMLDivElement>(null);
  const questionStart = useRef(performance.now());
  /** Item 7: questions the student looked confused on, for the teacher's view. */
  const confused = useRef<Set<string>>(new Set());
  // Paused time must not count towards a question: stepping away is not thinking.
  const pausedAt = useRef<number | null>(null);
  const locked = useRef(false);

  /** Tell the context service what is going on; the rule table does the rest. */
  useEffect(() => {
    const ctx = useContext.getState();
    ctx.setActivity('quiz');
    return () => ctx.setActivity('browsing');
  }, []);

  /**
   * The quiz that ends a module: its questions come from the ready-made bank
   * shipped with that organ's content, so there is nothing for anyone to write.
   */
  useEffect(() => {
    let live = true;
    void Promise.all([listModules(), loadQuestionBank(moduleId)])
      .then(async ([all, bank]) => {
        if (!live) return;
        const found = all.find((m) => m.id === moduleId) ?? null;
        if (!found || bank.length === 0) {
          setError('That module has no quiz yet.');
          return;
        }
        setModule(found);
        setQuestions(bank.map((q, i) => ({ ...q, id: `q${i + 1}` })));
        const organ = await loadOrgan(found.id);
        if (!live) return;
        setContent(organ);
        useViewer.getState().init(organ.organ.defaultCamera.yaw, organ.organ.defaultCamera.pitch);
      })
      .catch(() => live && setError('Could not load the quiz.'));
    return () => {
      live = false;
    };
  }, [moduleId]);

  // Freeze the per-question timer while the session is paused (item 2: stepped away).
  useEffect(() => {
    if (paused) {
      pausedAt.current = performance.now();
    } else if (pausedAt.current !== null) {
      questionStart.current += performance.now() - pausedAt.current;
      pausedAt.current = null;
    }
  }, [paused]);

  const question = questions[index];

  /**
   * Watch the expression while this question is on screen (item 7).
   *
   * What reaches the teacher is one flag per question - "they struggled with
   * this one" - not a recording of anybody's face.
   */
  useEffect(() => {
    if (!question || done) return;
    return useContext.subscribe((state) => {
      if (state.expression === 'confused' || state.expression === 'frustrated') {
        confused.current.add(question.id);
      }
    });
  }, [question, done]);

  function answer(given: string | number | null) {
    if (!question || locked.current || done) return;
    locked.current = true;
    const correct = isCorrect(question, given);
    const ms = performance.now() - questionStart.current;
    setAnswers((prev) => [...prev, { questionId: question.id, given, correct, ms }]);
    setFeedback(correct ? 'right' : 'wrong');
    log({ event: 'select', targetId: `quiz:${question.id}`, method: 'dwell', dwellMs: Math.round(ms) });

    setTimeout(() => {
      setFeedback(null);
      locked.current = false;
      questionStart.current = performance.now();
      if (index + 1 >= questions.length) setDone(true);
      else setIndex(index + 1);
    }, FEEDBACK_MS);
  }

  // A `point` question: the 3D model is one pick target, parts are its sub-targets.
  useGestureTarget(stage, {
    id: 'quiz:canvas',
    pick: (x, y) => api.current?.pick(x, y) ?? null,
    onSelect: (_m, sub) => {
      if (question?.type === 'point' && sub) answer(sub);
    },
  });

  // Submit once, when the last answer is in.
  const submitted = useRef(false);
  useEffect(() => {
    if (!done || submitted.current || !module) return;
    submitted.current = true;
    const score = answers.filter((a) => a.correct).length;
    const durationS = answers.reduce((total, a) => total + a.ms, 0) / 1000;
    void submitModuleResult(module.id, {
      score,
      total: questions.length,
      answers: answers.map((a) => ({ id: a.questionId, given: a.given, correct: a.correct, ms: Math.round(a.ms) })),
      // Item 7: the questions they looked stuck on. Item 8: where they looked.
      confused: [...confused.current],
      attention: sessionHeatmap.toJSON(),
      durationS,
    })
      .then(() => showToast('Sent to your teacher'))
      .catch(() => showToast('Saved locally — could not reach the service'));
  }, [done, module, answers, questions.length, showToast]);

  useBindings(
    done
      ? [B.point(), B.dwell(), B.tap(), B.stroke('check', 'Done', back), B.back(back)]
      : [
          B.point(),
          B.dwell(question?.type === 'point' ? 'Answer' : 'Choose'),
          B.tap('Answer now'),
          B.menu(() => setPaused(true)),
        ],
  );

  const crumbs = ['Module', module?.name ?? '…', done ? 'Result' : `Question ${index + 1}`];

  if (error) {
    return (
      <Screen crumbs={['Module']}>
        <div className={s.result}>
          <p className={s.scoreSub}>{error}</p>
          <GestureButton id="quiz:back" label="Back" icon="◀" variant="primary" onSelect={back} />
        </div>
      </Screen>
    );
  }

  if (done) {
    const score = answers.filter((a) => a.correct).length;
    return (
      <Screen crumbs={crumbs}>
        <div className={s.result}>
          <div className={s.score}>
            {score}/{questions.length}
          </div>
          <p className={s.scoreSub}>
            {score === questions.length
              ? 'Every structure identified.'
              : 'Your teacher can see this result and how long it took.'}
          </p>
          <div className={s.review}>
            {questions.map((q, i) => {
              const a = answers[i];
              return (
                <div key={q.id} className={s.reviewRow}>
                  <span className={s.mark} style={{ color: a?.correct ? 'var(--success)' : 'var(--danger)' }}>
                    {a?.correct ? '✓' : '✗'}
                  </span>
                  <span>{q.prompt}</span>
                </div>
              );
            })}
          </div>
          {sessionHeatmap.samples > 0 && (
            <HeatmapView data={sessionHeatmap.toJSON()} caption="Where you looked:" />
          )}
          <div className={s.resultActions}>
            <GestureButton id="quiz:done" label="Back to the module" icon="◀" variant="primary" onSelect={back} />
          </div>
        </div>
      </Screen>
    );
  }

  return (
    <Screen crumbs={crumbs}>
      <div className={s.wrap}>
        <div className={s.head}>
          <div className={s.dots} aria-hidden>
            {questions.map((q, i) => (
              <span
                key={q.id}
                className={`${s.dot} ${i < index ? s.dotDone : ''} ${i === index ? s.dotNow : ''}`}
              />
            ))}
          </div>
          <span className={s.counter}>
            Question {index + 1} of {questions.length}
          </span>
        </div>

        <p className={s.prompt}>{question?.prompt ?? 'Loading…'}</p>

        <div className={s.body}>
          {question?.type === 'choice' ? (
            <div className={s.choices}>
              {(question.options ?? []).map((option, i) => (
                <GestureButton
                  key={option}
                  id={`quiz:option:${i}`}
                  label={option}
                  className={s.choice}
                  disabled={feedback !== null}
                  onSelect={() => answer(i)}
                />
              ))}
            </div>
          ) : (
            <div ref={stage} className={s.stage}>
              {content ? (
                <div className={s.canvas}>
                  <OrganScene content={content} apiRef={api} />
                </div>
              ) : (
                <div className={s.loading}>Loading model…</div>
              )}
            </div>
          )}
          {feedback && (
            <div className={`${s.feedback} ${feedback === 'right' ? s.right : s.wrong}`} role="status">
              {feedback === 'right' ? '✓ Correct' : '✗ Not that one'}
            </div>
          )}
        </div>
      </div>
    </Screen>
  );
}
