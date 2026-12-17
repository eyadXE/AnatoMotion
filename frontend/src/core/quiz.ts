/**
 * Quiz questions, generated from the parts a teacher ticks.
 *
 * Only two question types exist, and both are answerable **by pointing**, which
 * is what keeps the study stage free of a keyboard:
 *
 * * `point`  - "Point at the mitral valve": the student points at the 3D model.
 *              Correct when the selected mesh belongs to `partId`.
 * * `choice` - four large buttons; `answer` indexes the right one.
 *
 * Generation is deterministic: the same organ and the same ticked parts always
 * produce the same questions in the same order, seeded from those inputs. That
 * matters for the experiments - every participant must see an identical quiz.
 */
import { contentUrl, type OrganContent, type Part } from './content';

export interface QuizQuestion {
  id: string;
  type: 'point' | 'choice';
  prompt: string;
  /** Grouping shown in the teacher's bank, e.g. "Valves". */
  topic?: string;
  /** `point` only: the part whose meshes count as correct. */
  partId?: string;
  /** `choice` only. */
  options?: string[];
  answer?: number;
}

/** mulberry32: tiny seeded PRNG, so quizzes are reproducible across sessions. */
function seeded(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function hash(text: string): number {
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

function shuffle<T>(items: T[], rand: () => number): T[] {
  const out = [...items];
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1));
    [out[i], out[j]] = [out[j]!, out[i]!];
  }
  return out;
}

/** First sentence of a part's overview, used as the stem of a choice question. */
function firstSentence(text: string): string {
  const match = text.match(/^(.{20,220}?[.!?])\s/);
  return (match?.[1] ?? text).trim();
}

/**
 * Build up to `count` questions covering `partIds`.
 *
 * One "point at it" question per selected part comes first (those are the
 * questions that need the 3D model), then description-matching questions fill
 * the rest, with distractors drawn from the organ's other parts.
 */
export function buildQuiz(content: OrganContent, partIds: string[], count = 5): QuizQuestion[] {
  // Take the organ's own part order, not the order the teacher happened to tick
  // in, so the same set of structures always yields the same quiz.
  const wanted = new Set(partIds);
  const selected: Part[] = content.parts.filter((p) => wanted.has(p.id));
  if (selected.length === 0) return [];

  const rand = seeded(hash(`${content.organ.id}:${[...partIds].sort().join(',')}`));
  const pool = content.parts.filter((p) => !p.shell || selected.includes(p));

  const pointQs: QuizQuestion[] = selected.map((part) => ({
    id: `point-${part.id}`,
    type: 'point',
    prompt: `Point at the ${part.name.toLowerCase()}`,
    partId: part.id,
  }));

  const choiceQs: QuizQuestion[] = [];
  for (const part of selected) {
    const distractors = shuffle(
      pool.filter((p) => p.id !== part.id).map((p) => p.name),
      rand,
    ).slice(0, 3);
    if (distractors.length < 3) continue;
    const options = shuffle([part.name, ...distractors], rand);
    choiceQs.push({
      id: `choice-${part.id}`,
      type: 'choice',
      prompt: `Which structure is this? "${firstSentence(part.overview)}"`,
      options,
      answer: options.indexOf(part.name),
    });
  }

  return [...pointQs, ...choiceQs].slice(0, Math.max(1, count)).map((q, i) => ({ ...q, id: `q${i + 1}` }));
}

/** Score one answer. `given` is a part id for `point`, an option index for `choice`. */
export function isCorrect(question: QuizQuestion, given: string | number | null): boolean {
  if (given === null) return false;
  if (question.type === 'point') return given === question.partId;
  return given === question.answer;
}


// ---- the ready-made question bank ------------------------------------------------

/**
 * Questions shipped with the content, one file per organ
 * (`public/content/quizzes/<organ>.json`).
 *
 * A teacher can set a quiz without writing anything, which is the difference
 * between a feature that gets used and one that does not. Their own questions
 * live in the backend (`/api/questions`) so they survive to the next term.
 */
export interface BankQuestion extends QuizQuestion {
  partId?: string;
}

const bankCache = new Map<string, Promise<BankQuestion[]>>();

export function loadQuestionBank(organ: string): Promise<BankQuestion[]> {
  let pending = bankCache.get(organ);
  if (!pending) {
    pending = fetch(`${contentUrl(`quizzes/${organ}.json`)}`)
      .then((res) => (res.ok ? res.json() : { questions: [] }))
      .then((data: { questions?: BankQuestion[] }) => data.questions ?? [])
      .catch(() => []);
    bankCache.set(organ, pending);
  }
  return pending;
}

/** Group questions by their topic, for a readable list. */
export function byTopic<T extends { topic?: string }>(questions: T[]): [string, T[]][] {
  const groups = new Map<string, T[]>();
  for (const q of questions) {
    const key = q.topic ?? 'Other';
    const list = groups.get(key);
    if (list) list.push(q);
    else groups.set(key, [q]);
  }
  return [...groups.entries()];
}
