import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import { API, LOCAL, apiLogin, giveModule, resetModules, signInAs, tap } from './helpers';
import { Signals, face } from './signals';

/** Items 7 and 8 end to end, with the camera's messages supplied by the test. */

const WEIGHTS = [
  [1, 0], [0, 1], [0, 0], [0, 0], [0, 0], [0, 0], [0, 0],
];

async function withProfile(
  request: APIRequestContext, username: string, calibration: Record<string, unknown>,
): Promise<void> {
  const { token, user } = await apiLogin(request, username, 'study123');
  const res = await request.put(`${API}/users/${user.id}/profile`, {
    headers: { ...LOCAL, Authorization: `Bearer ${token}` },
    data: { calibration, progress: { tutorialDone: true } },
  });
  expect(res.ok()).toBeTruthy();
}

/** Keeps what was said out loud, which no screenshot can show. */
async function listen(page: Page): Promise<() => Promise<string[]>> {
  await page.addInitScript(() => {
    const said: string[] = [];
    (window as unknown as { said: string[] }).said = said;
    window.speechSynthesis.speak = (u) => void said.push(u.text);
  });
  return () => page.evaluate(() => (window as unknown as { said: string[] }).said);
}

async function openQuiz(page: Page, name: string) {
  await tap(page, /My modules/);
  await tap(page, new RegExp(`Open the ${name} module`));
  await tap(page, /Take the quiz/);
  await expect(page.getByRole('heading', { name: new RegExp(`${name} quiz`) })).toBeVisible({ timeout: 20_000 });
}

test('gaze calibration: from the quiz, through a failed try, and back to the quiz', async ({ page, request }) => {
  test.setTimeout(90_000);
  await resetModules(request);
  await giveModule(request, 'nour', 'heart', { quiz: true });
  await withProfile(request, 'nour', { done: true, gaze: null });
  const signals = await Signals.on(page);

  // The service's half of the conversation: refuse the first fit, accept the second.
  let samples: { x: number; y: number }[] = [];
  let fits = 0;
  const offTarget: string[] = [];
  signals.onSent = (msg) => {
    if (msg.type !== 'calibrate' || msg.action === 'gaze_set') return false;
    if (msg.action === 'gaze_reset') samples = [];
    if (msg.action === 'gaze') samples.push(msg.screen as { x: number; y: number });
    if (msg.action === 'gaze_fit') {
      fits += 1;
      signals.send(
        fits === 1
          ? { type: 'calibration', step: 'gaze', status: 'fail', detail: 'too inaccurate (31% of the screen off)' }
          : { type: 'calibration', step: 'gaze', status: 'ok', detail: 'fitted', weights: WEIGHTS, error: 0.06 },
      );
    }
    return true;
  };

  await signInAs(page, request, 'nour', 'study123');
  await openQuiz(page, 'Heart');
  await expect(page.getByText(/Gaze is not calibrated/)).toBeVisible();
  await tap(page, /Calibrate gaze first/);

  // Straight to the dots' own page, not through the pen and the corners again -
  // and it waits there until there is a face to measure.
  await expect(page.getByRole('heading', { name: /Follow the dot/ })).toBeVisible();
  await page.waitForTimeout(600);
  expect(samples).toHaveLength(0);

  signals.stream(face({ gaze: false }));
  const dots = page.getByTestId('gaze-dots');
  await expect(dots).toBeVisible();
  // While the dots run there is nothing a stray pen could select.
  await expect(page.getByRole('button')).toHaveCount(0);
  // Each dot is drawn exactly where the fit is told it is: this is the bug that
  // made every earlier calibration useless.
  const drawn = await dots.locator('span').evaluateAll((els) =>
    els.map((el) => {
      const r = el.getBoundingClientRect();
      return { x: (r.left + r.width / 2) / innerWidth, y: (r.top + r.height / 2) / innerHeight };
    }),
  );
  expect(drawn).toHaveLength(9);

  await expect(page.getByText(/31% of the screen off/)).toBeVisible({ timeout: 25_000 });
  expect(samples).toHaveLength(45);
  for (const target of samples) {
    const near = drawn.some((d) => Math.abs(d.x - target.x) < 0.005 && Math.abs(d.y - target.y) < 0.005);
    if (!near) offTarget.push(JSON.stringify(target));
  }
  expect(offTarget).toEqual([]);

  // "Try again" runs the whole thing again, and success goes back to the quiz.
  await tap(page, /Try again/);
  await expect(dots).toBeVisible();
  await expect(page.getByText(/Gaze is calibrated: the full check is on/)).toBeVisible({ timeout: 25_000 });
  expect(samples).toHaveLength(45);
  signals.stream(null);

  // And it is still there after signing in again: the service gets the weights.
  signals.sent.length = 0;
  await page.reload();
  await expect(page.getByRole('button', { name: /My modules/ })).toBeVisible({ timeout: 20_000 });
  await expect
    .poll(() => signals.sent.filter((m) => m.action === 'gaze_set').at(-1)?.weights)
    .toEqual(WEIGHTS);
});

test('looking away twice closes the quiz, and the teacher sees where they looked', async ({ page, request, browser }) => {
  await resetModules(request);
  const student = await giveModule(request, 'laila', 'kidney', { quiz: true });
  await withProfile(request, 'laila', { done: true, gaze: WEIGHTS });
  const signals = await Signals.on(page);
  const said = await listen(page);
  await signInAs(page, request, 'laila', 'study123');

  // Studying before the quiz, eyes in one corner: none of this may be in the
  // picture the teacher gets of the quiz itself.
  signals.stream(face({ x: 0.05, y: 0.05 }));
  await openQuiz(page, 'Kidney');
  await page.waitForTimeout(800);
  await expect(page.getByText(/The second time the quiz closes/)).toBeVisible();
  signals.stream(face({ x: 0.4, y: 0.5 }));
  await page.waitForTimeout(300);
  await tap(page, /Start the quiz/);
  await expect(page.getByText('Question 1 of')).toBeVisible();
  await page.waitForTimeout(1500);

  // The first time: one spoken reminder, and the quiz goes on.
  signals.stream(face({ x: 1.5 }));
  await expect(page.getByText('Please look back at your quiz.')).toBeVisible({ timeout: 6000 });
  expect(await said()).toEqual(['Please look back at your quiz.']);
  signals.stream(face());
  await page.waitForTimeout(1800);
  await expect(page.getByText('Question 1 of')).toBeVisible();

  // The second time - leaving the camera counts too - it is handed in.
  signals.stream(face({ present: false }));
  await expect(page.getByText(/so it was handed in early/)).toBeVisible({ timeout: 6000 });
  expect((await said()).at(-1)).toMatch(/handed in/);
  await expect(page.getByText('Sent to your teacher')).toBeVisible();
  signals.stream(null);

  const teacher = await apiLogin(request, 'hani', 'teach123');
  const headers = { ...LOCAL, Authorization: `Bearer ${teacher.token}` };
  const report = await (await request.get(`${API}/class`, { headers })).json();
  const { result } = report.students.find((r: { user: { id: string } }) => r.user.id === student.id).modules.kidney;
  expect(result.focus.endedEarly).toBe(true);
  expect(result.focus.lookAways).toBe(2);
  expect(result.attention.samples).toBeGreaterThan(10);
  const seconds = (x: number, y: number) =>
    result.attention.grid[Math.floor(y * 36) * 64 + Math.floor(x * 64)] as number;
  expect(seconds(0.4, 0.5)).toBeGreaterThan(1);
  expect(seconds(0.05, 0.05)).toBe(0);

  // The same thing, on the teacher's own screen.
  const context = await browser.newContext({ viewport: { width: 1920, height: 1080 }, baseURL: LOCAL.Origin });
  const desk = await context.newPage();
  await request.put(`${API}/users/${teacher.user.id}/profile`, {
    headers, data: { calibration: { done: true }, progress: { tutorialDone: true } },
  });
  await signInAs(desk, request, 'hani', 'teach123');
  await tap(desk, /^Results/);
  await expect(desk.getByText(/Closed early/)).toBeVisible({ timeout: 20_000 });
  await expect(desk.getByText('where they looked')).toBeVisible();
  const painted = await desk.locator('figure canvas').first().evaluate((el) => {
    const c = el as HTMLCanvasElement;
    return c.getContext('2d')!.getImageData(0, 0, c.width, c.height).data.some((v) => v > 0);
  });
  expect(painted).toBe(true);
  await context.close();
});

test('thirty seconds of focus bring one message, which leaves after thirty more', async ({ page, request }) => {
  test.setTimeout(100_000);
  await resetModules(request);
  await giveModule(request, 'omar', 'heart');
  await withProfile(request, 'omar', { done: true, gaze: WEIGHTS });
  const signals = await Signals.on(page);
  await page.clock.install();
  await signInAs(page, request, 'omar', 'study123');
  await tap(page, /My modules/);
  await tap(page, /Open the Heart module/);
  await expect(page.getByText(/Point at a structure to name it/)).toBeVisible({ timeout: 20_000 });

  // Time is wound on between the camera's messages, so a minute of them does
  // not take a minute.
  const message = page.getByTestId('focus-message');
  const watch = async (expression: string, seconds: number) => {
    for (let i = 0; i < seconds / 0.4; i++) {
      signals.send(face({ expression }));
      await page.clock.fastForward(400);
    }
  };
  await watch('engaged', 25);
  await expect(message).toHaveCount(0);
  await watch('engaged', 9);
  await expect(message).toBeVisible();
  await expect(message).toContainText('🌟');
  await watch('engaged', 32);
  await expect(message).toHaveCount(0);

  // A new stretch of focus earns a new one, and frowning ends it early.
  await watch('confused', 3);
  await watch('engaged', 35);
  await expect(message).toContainText('😊');
  await watch('confused', 3);
  await expect(message).toHaveCount(0);
});
