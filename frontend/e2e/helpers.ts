import { expect, type APIRequestContext, type Page } from '@playwright/test';

/** The e2e vision service, deliberately not the dev one on 8765. */
export const API = 'http://127.0.0.1:8766/api';
export const LOCAL = { Origin: 'http://127.0.0.1:5175' };

/** Moves the simulated pen onto an element and pinch-taps it (left click = pinch-tap in dev mode). */
export async function tap(page: Page, text: string | RegExp) {
  const el = page.getByRole('button', { name: text }).first();
  await expect(el).toBeVisible();
  const box = (await el.boundingBox())!;
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 4 });
  await page.waitForTimeout(100);
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
}

export interface Signed {
  token: string;
  user: { id: string; name: string; role: string };
}

/** Sign in through the API (not the UI), for tests that are about the study stage. */
export async function apiLogin(request: APIRequestContext, username: string, password: string): Promise<Signed> {
  const res = await request.post(`${API}/auth/login`, { data: { username, password }, headers: LOCAL });
  expect(res.ok(), `login as ${username} failed: ${await res.text()}`).toBeTruthy();
  const body = await res.json();
  return { token: body.token, user: body.user };
}

/**
 * Put the app straight into the study stage as `username`, with calibration and
 * the tutorial already done - the state a returning student is in.
 */
export async function startSignedIn(page: Page, request: APIRequestContext, username: string, password: string) {
  const { token, user } = await apiLogin(request, username, password);
  await request.put(`${API}/users/${user.id}/profile`, {
    headers: { ...LOCAL, Authorization: `Bearer ${token}` },
    data: { calibration: { box: [0.2, 0.2, 0.8, 0.8] }, progress: { tutorialDone: true, lastOrgan: null } },
  });
  await page.addInitScript((t) => localStorage.setItem('anatomotion.token', JSON.stringify(t)), token);
  await page.goto('/');
  await expect(page.getByRole('button', { name: 'Start studying' })).toBeVisible({ timeout: 20_000 });
  return { token, user };
}

/**
 * Put the app into a signed-in session without going through the welcome
 * screen.
 *
 * The real flow signs in **by face**, which needs a camera, and the end-to-end
 * service runs with `--no-camera`. What a browser can check is everything the
 * person does *after* being recognised, so tests inject the session token the
 * same way a successful scan would.
 */
export async function signInAs(page: Page, request: APIRequestContext, username: string, password: string) {
  const { token, user } = await apiLogin(request, username, password);
  await page.addInitScript((t) => localStorage.setItem('anatomotion.token', JSON.stringify(t)), token);
  await page.goto('/');
  return { token, user };
}

/**
 * Remove every assignment the teacher owns.
 *
 * Tests that assert "this is the first thing on the student's home screen" have
 * to start from a known state: the home screen shows the *soonest due* piece of
 * unfinished work, so a leftover assignment from an earlier run - or the demo
 * seed - would outrank the one the test just made.
 */
export async function resetAssignments(request: APIRequestContext): Promise<void> {
  const teacher = await apiLogin(request, 'hani', 'teach123');
  const headers = { ...LOCAL, Authorization: `Bearer ${teacher.token}` };
  const { assignments } = await (await request.get(`${API}/assignments`, { headers })).json();
  for (const a of assignments as { id: string }[]) {
    await request.delete(`${API}/assignments/${a.id}`, { headers });
  }
}

/** Remove every question the teacher has written, for a known starting point. */
export async function resetQuestions(request: APIRequestContext, organ?: string): Promise<void> {
  const teacher = await apiLogin(request, 'hani', 'teach123');
  const headers = { ...LOCAL, Authorization: `Bearer ${teacher.token}` };
  const url = `${API}/questions${organ ? `?organ=${organ}` : ''}`;
  const { questions } = await (await request.get(url, { headers })).json();
  for (const q of questions as { id: string }[]) {
    await request.delete(`${API}/questions/${q.id}`, { headers });
  }
}
