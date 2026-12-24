import { expect, type APIRequestContext, type Page } from '@playwright/test';

/** The e2e vision service, deliberately not the dev one on 8765. */
const SLOT = Number(process.env.E2E_SLOT ?? 0);
export const API = `http://127.0.0.1:${8766 + SLOT}/api`;
export const LOCAL = { Origin: `http://127.0.0.1:${5175 + SLOT}` };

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
  // A student's home is their modules and nothing else: there is no library.
  await expect(page.getByRole('button', { name: /My modules/ })).toBeVisible({ timeout: 20_000 });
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
  // A new account starts with calibration. Without this, the tests passed only
  // on a machine where an earlier run had already been through it.
  await markCalibrated(request, username, password);
  const { token, user } = await apiLogin(request, username, password);
  await page.addInitScript((t) => localStorage.setItem('anatomotion.token', JSON.stringify(t)), token);
  await page.goto('/');
  return { token, user };
}

/**
 * Take every student out of every module.
 *
 * Tests that assert what a student sees have to start from a known state: the
 * demo seed gives two students the heart module, and an earlier run may have
 * left more.
 */
export async function resetModules(request: APIRequestContext): Promise<void> {
  const teacher = await apiLogin(request, 'hani', 'teach123');
  const headers = { ...LOCAL, Authorization: `Bearer ${teacher.token}` };
  const { modules } = await (await request.get(`${API}/modules`, { headers })).json();
  for (const [module, students] of Object.entries(modules as Record<string, Record<string, unknown>>)) {
    for (const studentId of Object.keys(students)) {
      await request.delete(`${API}/modules/${module}/students/${studentId}`, { headers });
    }
  }
}

/**
 * Put one student into one module, for tests about what happens next.
 *
 * `quiz` ticks the teacher's quiz checkbox as well. The two are separate
 * grants: a module is the model and the material, and its quiz only exists for
 * a student once the teacher opens it.
 */
export async function giveModule(
  request: APIRequestContext,
  username: string,
  module: string,
  opts: { quiz?: boolean } = {},
): Promise<{ id: string; name: string }> {
  const teacher = await apiLogin(request, 'hani', 'teach123');
  const headers = { ...LOCAL, Authorization: `Bearer ${teacher.token}` };
  const { users } = await (await request.get(`${API}/users`, { headers })).json();
  const student = (users as { id: string; name: string; username: string }[]).find(
    (u) => u.username === username,
  )!;
  await request.put(`${API}/modules/${module}/students/${student.id}`, { headers });
  if (opts.quiz) {
    await request.put(`${API}/modules/${module}/students/${student.id}/quiz`, { headers });
  }
  return student;
}

/** Open a module from the student's home and land in its viewer. */
export async function openModule(page: Page, name: string | RegExp) {
  await tap(page, /My modules/);
  await expect(page.getByRole('heading', { name: 'My modules' })).toBeVisible();
  await tap(page, name);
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

/**
 * Mark someone as already calibrated, so a test lands on the app rather than
 * the calibration wizard. A returning user is the normal case.
 */
export async function markCalibrated(request: APIRequestContext, username: string, password: string) {
  const { token, user } = await apiLogin(request, username, password);
  await request.put(`${API}/users/${user.id}/profile`, {
    headers: { ...LOCAL, Authorization: `Bearer ${token}` },
    data: { calibration: { box: [0.2, 0.2, 0.8, 0.8] }, progress: { tutorialDone: true } },
  });
  return { token, user };
}
