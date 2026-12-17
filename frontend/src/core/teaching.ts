/**
 * Teacher-side data: the roster, assignments and the class view.
 *
 * Thin wrappers over `/api`, kept in one place so the console screens stay
 * about layout. Every one of these is refused by the backend unless a teacher's
 * token is attached - the role check is server-side, not just a hidden button.
 */
import { api } from './api';
import type { PublicUser } from './auth';
import type { QuizQuestion } from './quiz';

export interface Assignment {
  id: string;
  teacherId: string;
  title: string;
  organ: string;
  parts: string[];
  quiz: QuizQuestion[];
  dueAt: number | null;
  createdAt: number;
  assignedTo: string[];
  submissions: Record<string, Submission | undefined>;
}

export interface Submission {
  score: number;
  total: number;
  answers: unknown[];
  confused: string[];
  durationS: number;
  attention: unknown;
  completedAt: number;
}

/** What a student is allowed to see of an assignment given to them. */
export interface StudentAssignment {
  id: string;
  title: string;
  organ: string;
  parts: string[];
  quiz: QuizQuestion[];
  dueAt: number | null;
  createdAt: number;
  teacherId: string;
  submission: Submission | null;
}

export interface ClassRow {
  user: PublicUser;
  progress: { lastOrgan: string | null; tutorialDone: boolean; partsViewed: string[]; sessions: number };
  submissions: Record<string, Submission | null>;
}

export const listUsers = () => api<{ users: PublicUser[] }>('/users').then((r) => r.users);

export const createStudent = (input: { username: string; name: string; password: string }) =>
  api<{ user: PublicUser }>('/users', { body: input }).then((r) => r.user);

export const updateUser = (id: string, patch: Record<string, unknown>) =>
  api<{ user: PublicUser }>(`/users/${id}`, { method: 'PATCH', body: patch }).then((r) => r.user);

export const deleteUser = (id: string) => api(`/users/${id}`, { method: 'DELETE' });

export const listAssignments = () => api<{ assignments: Assignment[] }>('/assignments').then((r) => r.assignments);

export const listMyAssignments = () =>
  api<{ assignments: StudentAssignment[] }>('/assignments').then((r) => r.assignments);

export const createAssignment = (input: {
  title: string;
  organ: string;
  parts: string[];
  quiz: QuizQuestion[];
  dueAt: number | null;
  assignedTo: string[];
}) => api<{ assignment: Assignment }>('/assignments', { body: input }).then((r) => r.assignment);

export const deleteAssignment = (id: string) => api(`/assignments/${id}`, { method: 'DELETE' });

export const updateAssignment = (id: string, patch: Record<string, unknown>) =>
  api<{ assignment: Assignment }>(`/assignments/${id}`, { method: 'PATCH', body: patch }).then((r) => r.assignment);

export const submitQuiz = (id: string, result: Record<string, unknown>) =>
  api<{ submission: Submission }>(`/assignments/${id}/submit`, { body: result }).then((r) => r.submission);

export interface BankEntry {
  id: string;
  organ: string;
  type: 'point' | 'choice';
  prompt: string;
  options?: string[];
  answer?: number;
  partId?: string;
  topic?: string;
  authorId: string;
  createdAt: number;
}

export const listQuestions = (organ?: string) =>
  api<{ questions: BankEntry[] }>(`/questions${organ ? `?organ=${encodeURIComponent(organ)}` : ''}`).then(
    (r) => r.questions,
  );

export const createQuestion = (input: Record<string, unknown>) =>
  api<{ question: BankEntry }>('/questions', { body: input }).then((r) => r.question);

export const deleteQuestion = (id: string) => api(`/questions/${id}`, { method: 'DELETE' });

export const classView = () =>
  api<{ assignments: Assignment[]; students: ClassRow[] }>('/class').then((r) => ({
    assignments: r.assignments,
    students: r.students,
  }));
