/**
 * Modules: what a teacher gives a student (Phase IV item 1).
 *
 * A module is one organ with everything that belongs to it - the 3D model, the
 * written material, and the question bank that ends it. The six organs in
 * `organs.json` are the six modules; the backend stores only who is in which,
 * so there is no second list of organs to keep in step.
 *
 * The teacher's whole job here is two gestures: dwell on a student to put them
 * in a module, dwell again to take them out.
 */
import { api } from './api';
import type { PublicUser } from './auth';
import { loadOrgans, type Organ } from './content';
import { loadQuestionBank, type BankQuestion } from './quiz';

/** Item 8: how much of the quiz was spent looking at it. Figures, not a recording. */
export interface FocusReport {
  onScreenPct: number;
  facePresentPct: number;
  lookAways: number;
  longestAwayS: number;
  alerts: number;
  calibrated: boolean;
  /** The invigilation closed the paper rather than the student finishing it. */
  endedEarly: boolean;
}

export interface ModuleResult {
  score: number;
  total: number;
  answers: unknown[];
  confused: string[];
  durationS: number;
  attention: unknown;
  focus: FocusReport | null;
  completedAt: number;
}

export interface Enrolment {
  enrolledAt: number;
  by: string;
  /** The teacher's checkbox: the module is the material, the quiz is separate. */
  quizAssigned: boolean;
  result: ModuleResult | null;
}

/** A module as the UI shows it: the organ, plus its questions. */
export interface Module {
  id: string;
  name: string;
  system: Organ['system'];
  thumb: string;
  questions: number;
}

export async function listModules(): Promise<Module[]> {
  const organs = await loadOrgans();
  const banks = await Promise.all(organs.map((o) => loadQuestionBank(o.id)));
  return organs.map((organ, i) => ({
    id: organ.id,
    name: organ.name,
    system: organ.system,
    thumb: organ.thumb,
    questions: (banks[i] as BankQuestion[] | undefined)?.length ?? 0,
  }));
}

/** Teacher view: every module, who is in it, and every student to choose from. */
export const classModules = () =>
  api<{ modules: Record<string, Record<string, Enrolment>>; students: PublicUser[] }>('/modules').then((r) => ({
    modules: r.modules ?? {},
    students: r.students ?? [],
  }));

/** Student view: the modules they have been given. */
export const myModules = () =>
  api<{ modules: Record<string, Enrolment> }>('/modules').then((r) => r.modules ?? {});

export const addToModule = (module: string, studentId: string) =>
  api(`/modules/${module}/students/${studentId}`, { method: 'PUT' });

export const removeFromModule = (module: string, studentId: string) =>
  api(`/modules/${module}/students/${studentId}`, { method: 'DELETE' });

/** The teacher's checkbox (R9). PUT sets the quiz, DELETE clears it. */
export const setModuleQuiz = (module: string, studentId: string, assigned: boolean) =>
  api(`/modules/${module}/students/${studentId}/quiz`, { method: assigned ? 'PUT' : 'DELETE' });

export const submitModuleResult = (module: string, result: Record<string, unknown>) =>
  api<{ result: ModuleResult }>(`/modules/${module}/result`, { body: result }).then((r) => r.result);

export interface ClassRow {
  user: PublicUser;
  progress: { lastOrgan: string | null; tutorialDone: boolean; partsViewed: string[]; sessions: number };
  modules: Record<string, Enrolment>;
}

export const classProgress = () => api<{ students: ClassRow[] }>('/class').then((r) => r.students ?? []);
