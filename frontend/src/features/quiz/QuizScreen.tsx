import { useEffect, useRef, useState } from 'react';
import { useAuth } from '../../core/auth';
import { useContext } from '../../core/context';
import { ALERT_TEXT, FocusMonitor, type FocusReason } from '../../core/focusMonitor';
import { Heatmap } from '../../core/heatmap';
import { speak } from '../../core/sound';
import { vision } from '../../input';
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
import { AttentionStrip } from './AttentionStrip';
import { OrganScene, type SceneApi } from '../viewer/OrganScene';
import { useViewer } from '../viewer/viewerStore';
import s from './Quiz.module.css';

const FEEDBACK_MS = 1400;
/** How long the "look back" banner stays up after the alert is spoken. */
const ALERT_BANNER_MS = 5000;
/** Said out loud when the invigilation closes the paper. */
const CLOSING_TEXT = 'You looked away again. Your quiz has been handed in.';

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
  const navigate = useApp((st) => st.navigate);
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
  /** R5: shown while the spoken alert is being heard. */
  const [alert, setAlert] = useState<FocusReason | null>(null);
  /** R5: the quiz does not begin until the student has seen what is watched. */
  const [started, setStarted] = useState(false);
  /** The invigilation ended the paper rather than the student finishing it. */
  const [closed, setClosed] = useState(false);
  const gazeReady = useAuth((st) => Boolean(st.profile?.calibration?.gaze));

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
   * Item 8 during an exam (R5): watch whether the student is still looking at
   * the quiz, and say something out loud when they are not.
   *
   * Speech rather than a banner, because a student whose eyes have left the
   * screen cannot read a banner - that is the whole premise. The banner goes up
   * too, for anyone who cannot hear it.
   *
   * The monitor runs for as long as the quiz is on screen and stops at the
   * result: what happens after the last answer is nobody's business.
   */
  const focus = useRef(new FocusMonitor());
  /**
   * Where they looked **during this quiz**, and only then. It used to be one
   * map for the whole session, so the teacher's picture of the exam was mostly
   * the half hour of studying before it.
   */
  const heat = useRef(new Heatmap());
  useEffect(() => {
    if (done || !started) return;
    const monitor = focus.current;
    monitor.reset();
    heat.current.reset();
    let timer: number | undefined;
    const off = vision.onFace((msg) => {
      heat.current.observe(msg, useApp.getState().hoveredPart);
      const reason = monitor.observe(msg);
      if (!reason) return;

      // Second look-away: the paper closes. The student was told the first time
      // and it happened again, so this is a pattern rather than a glance.
      // It is handed in with whatever was answered - taking the paper away
      // and also throwing the answers away would be two punishments.
      if (monitor.endedEarly) {
        speak(CLOSING_TEXT);
        log({ event: 'adaptation', rule: 'quiz-attention:closed', because: CLOSING_TEXT });
        setClosed(true);
        setDone(true);
        return;
      }

      speak(ALERT_TEXT[reason]);
      log({ event: 'adaptation', rule: `quiz-attention:${reason}`, because: ALERT_TEXT[reason] });
      setAlert(reason);
      window.clearTimeout(timer);
      timer = window.setTimeout(() => setAlert(null), ALERT_BANNER_MS);
    });
    return () => {
      off();
      window.clearTimeout(timer);
    };
  }, [done, started]);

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
      if (
        state.expression === 'confused' ||
        state.expression === 'frustrated' ||
        state.expression === 'sad'
      ) {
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

  /**
   * R6: the student hands the quiz in.
   *
   * It used to post itself the moment the last answer was in. Handing in is a
   * decision, and an exam that submits itself behind you gives you no moment to
   * see that it is finished - so the last answer leads to a hand-in screen and
   * this runs when the student chooses.
   */
  const [handedIn, setHandedIn] = useState(false);
  const submitted = useRef(false);
  const handIn = () => {
    if (submitted.current || !module) return;
    submitted.current = true;
    setHandedIn(true);
    const score = answers.filter((a) => a.correct).length;
    const durationS = answers.reduce((total, a) => total + a.ms, 0) / 1000;
    void submitModuleResult(module.id, {
      score,
      total: questions.length,
      answers: answers.map((a) => ({ id: a.questionId, given: a.given, correct: a.correct, ms: Math.round(a.ms) })),
      // Item 7: the questions they looked stuck on. Item 8: where they looked,
      // and how much of the quiz they spent looking at it at all.
      confused: [...confused.current],
      // Item 8: where they looked, and how much of the quiz they spent
      // looking at it. The heatmap goes with every paper, finished or closed.
      attention: heat.current.toJSON(),
      focus: focus.current.report(),
      durationS,
    })
      .then(() => showToast('Sent to your teacher'))
      .catch(() => showToast('Saved locally — could not reach the service'));
  };

  // A closed paper submits itself: there is nothing left to decide.
  useEffect(() => {
    if (closed) handIn();
    // `closed` only ever goes from false to true, and `handIn` runs once.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [closed]);

  useBindings(
    done
      ? [
          B.point(),
          B.dwell(handedIn ? 'Select' : 'Hand in'),
          B.tap(),
          B.stroke('check', handedIn ? 'Done' : 'Hand in', handedIn ? back : handIn),
        ]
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
      <Screen sweeps={false} crumbs={['Module']}>
        <div className={s.result}>
          <p className={s.scoreSub}>{error}</p>
          <GestureButton id="quiz:back" label="Back" icon="◀" variant="primary" onSelect={back} />
        </div>
      </Screen>
    );
  }

  /**
   * R5: before the first question, say what the quiz watches.
   *
   * It also catches the thing that made the feature look missing: a student
   * who skipped the gaze step has no gaze estimate at all, so only "your face
   * left the camera" could ever fire. Here that is visible, and fixable in one
   * step rather than buried in Settings.
   */
  if (!started && !error && questions.length > 0) {
    return (
      <Screen sweeps={false} crumbs={['Module', module?.name ?? '…', 'Before you start']}>
        <div className={s.gate}>
          <h1>{module?.name} quiz</h1>
          <p>
            {questions.length} questions. While it is open the camera watches whether you are still looking at
            the screen, and <b>says something out loud</b> if you are not. Your teacher is sent the score and how
            much of the quiz you spent looking at it — never a recording.
          </p>
          <p>
            The first time you look away you are reminded. <b>The second time the quiz closes</b> and is handed in
            with what you have answered.
          </p>
          <p>
            {gazeReady
              ? '👁 Gaze is calibrated: the full check is on.'
              : '👁 Gaze is not calibrated, so your teacher would get no heatmap and only "your face left the camera" could be detected. Calibrating takes about fifteen seconds.'}
          </p>
          <div className={s.gateActions}>
            {!gazeReady && (
              <GestureButton
                id="quiz:calibrate"
                label="Calibrate gaze first"
                icon="◎"
                variant="primary"
                onSelect={() => navigate({ name: 'calibration', params: { step: 'gaze' } })}
              />
            )}
            <GestureButton
              id="quiz:start"
              label={gazeReady ? 'Start the quiz' : 'Start the quiz without it'}
              icon="▶"
              variant={gazeReady ? 'primary' : 'secondary'}
              onSelect={() => setStarted(true)}
            />
            <GestureButton id="quiz:leave" label="Not now" icon="◀" onSelect={back} />
          </div>
        </div>
      </Screen>
    );
  }

  if (done && !handedIn && !closed) {
    const answered = answers.length;
    return (
      <Screen sweeps={false} crumbs={['Module', module?.name ?? '…', 'Hand in']}>
        <div className={s.result}>
          <div className={s.score}>✓</div>
          <p className={s.scoreSub}>
            All {answered} question{answered === 1 ? '' : 's'} answered. Hand it in to send your score, and how long
            each question took, to your teacher.
          </p>
          <div className={s.resultActions}>
            <GestureButton
              id="quiz:handin"
              label="Hand in my quiz"
              icon="✓"
              variant="primary"
              onSelect={handIn}
            />
          </div>
        </div>
      </Screen>
    );
  }

  if (done) {
    const score = answers.filter((a) => a.correct).length;
    const report = focus.current.report();
    return (
      <Screen sweeps={false} crumbs={crumbs}>
        <div className={s.result}>
          <div className={s.score}>
            {score}/{questions.length}
          </div>
          {closed && (
            <p className={s.closedNote} role="alert">
              Your attention left the quiz a second time after a warning, so it was handed in early. Your teacher can see
              the answers you had given and where you were looking.
            </p>
          )}
          <p className={s.scoreSub}>
            {closed
              ? `Answered ${answers.length} of ${questions.length} before the quiz closed.`
              : score === questions.length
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
          {heat.current.samples > 0 && (
            <HeatmapView data={heat.current.toJSON()} caption="Where you looked:" />
          )}
          {/* R5/R10: the same figures the teacher sees, shown to the student
              too. Measuring attention and only telling somebody else about it
              is the part people object to. */}
          <p className={s.focusLine}>
            {report.calibrated ? (
              <>
                👁 You were looking at the quiz for <b>{report.onScreenPct}%</b> of it
              </>
            ) : (
              <>
                👁 Your face was in view for <b>{report.facePresentPct}%</b> of the quiz (gaze was not
                calibrated)
              </>
            )}
            {report.lookAways > 0
              ? ` · attention left ${report.lookAways} time${report.lookAways === 1 ? '' : 's'}`
              : ' · it never left'}
          </p>
          <div className={s.resultActions}>
            <GestureButton id="quiz:done" label="Back to the module" icon="◀" variant="primary" onSelect={back} />
          </div>
        </div>
      </Screen>
    );
  }

  return (
    <Screen sweeps={false} crumbs={crumbs}>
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

        <AttentionStrip monitor={focus.current} />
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
          {alert && (
            <div className={s.attentionAlert} role="alert">
              👁 {ALERT_TEXT[alert]}
            </div>
          )}
        </div>
      </div>
    </Screen>
  );
}
