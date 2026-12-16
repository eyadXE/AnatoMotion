import { describe, expect, it } from 'vitest';
import type { OrganContent, Part } from './content';
import { buildQuiz, isCorrect } from './quiz';

function part(id: string, name: string, overview: string, shell = false): Part {
  return {
    id,
    name,
    meshNames: [`mesh_${id}`],
    related: [],
    system: 'cardiovascular',
    overview,
    structure: [],
    function: [],
    clinical: [],
    sources: [],
    reviewedBy: null,
    ...(shell ? { shell: true } : {}),
  };
}

const PARTS = [
  part('mitral_valve', 'Mitral valve', 'The left atrioventricular valve, with two cusps. It stops backflow. More text.'),
  part('aortic_valve', 'Aortic valve', 'Guards the opening into the aorta, with three semilunar cusps. More text.'),
  part('tricuspid_valve', 'Tricuspid valve', 'The right atrioventricular valve, with three cusps. More text here.'),
  part('left_ventricle', 'Left ventricle', 'The thick-walled pumping chamber of the systemic circuit. More text.', true),
  part('right_atrium', 'Right atrium', 'Receives venous blood from the body through the venae cavae. More text.'),
];

const CONTENT = {
  organ: { id: 'heart', name: 'Heart' },
  parts: PARTS,
} as unknown as OrganContent;

describe('buildQuiz', () => {
  it('asks you to point at every structure the teacher ticked', () => {
    const quiz = buildQuiz(CONTENT, ['mitral_valve', 'aortic_valve'], 5);
    const pointed = quiz.filter((q) => q.type === 'point').map((q) => q.partId);
    expect(pointed).toEqual(['mitral_valve', 'aortic_valve']);
  });

  it('only produces question types that can be answered by pointing', () => {
    const quiz = buildQuiz(CONTENT, ['mitral_valve', 'aortic_valve', 'tricuspid_valve'], 10);
    expect(quiz.every((q) => q.type === 'point' || q.type === 'choice')).toBe(true);
  });

  it('gives every choice question four options with exactly one right answer', () => {
    const quiz = buildQuiz(CONTENT, ['mitral_valve', 'aortic_valve'], 10);
    const choices = quiz.filter((q) => q.type === 'choice');
    expect(choices.length).toBeGreaterThan(0);
    for (const q of choices) {
      expect(q.options).toHaveLength(4);
      expect(new Set(q.options)).toHaveLength(4); // no repeated option
      expect(q.answer).toBeGreaterThanOrEqual(0);
      expect(q.answer).toBeLessThan(4);
    }
  });

  it('is deterministic, so every participant gets the same quiz', () => {
    const a = buildQuiz(CONTENT, ['mitral_valve', 'aortic_valve'], 5);
    const b = buildQuiz(CONTENT, ['aortic_valve', 'mitral_valve'], 5); // order of ticking must not matter
    expect(JSON.stringify(a)).toEqual(JSON.stringify(b));
  });

  it('respects the requested length and numbers questions q1..qn', () => {
    const quiz = buildQuiz(CONTENT, ['mitral_valve', 'aortic_valve', 'tricuspid_valve'], 4);
    expect(quiz).toHaveLength(4);
    expect(quiz.map((q) => q.id)).toEqual(['q1', 'q2', 'q3', 'q4']);
  });

  it('returns nothing when no structure was ticked', () => {
    expect(buildQuiz(CONTENT, [], 5)).toEqual([]);
    expect(buildQuiz(CONTENT, ['does_not_exist'], 5)).toEqual([]);
  });

  it('never offers an outer shell as a distractor unless it was ticked', () => {
    const quiz = buildQuiz(CONTENT, ['mitral_valve'], 5);
    const options = quiz.flatMap((q) => q.options ?? []);
    expect(options).not.toContain('Left ventricle');
  });
});

describe('isCorrect', () => {
  const pointQ = { id: 'q1', type: 'point' as const, prompt: 'Point at it', partId: 'mitral_valve' };
  const choiceQ = { id: 'q2', type: 'choice' as const, prompt: 'Which?', options: ['a', 'b'], answer: 1 };

  it('marks a pointing answer by the part that was selected', () => {
    expect(isCorrect(pointQ, 'mitral_valve')).toBe(true);
    expect(isCorrect(pointQ, 'aortic_valve')).toBe(false);
  });

  it('marks a choice answer by the option index', () => {
    expect(isCorrect(choiceQ, 1)).toBe(true);
    expect(isCorrect(choiceQ, 0)).toBe(false);
  });

  it('treats no answer as wrong', () => {
    expect(isCorrect(pointQ, null)).toBe(false);
    expect(isCorrect(choiceQ, null)).toBe(false);
  });
});
