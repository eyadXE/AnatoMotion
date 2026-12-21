import { expect, test } from '@playwright/test';
import { API, LOCAL, apiLogin, giveModule, markCalibrated, resetModules, signInAs, tap } from './helpers';

/**
 * Item 2 end to end: the app behaves differently depending on the situation.
 *
 *  - a student opening a module sees its strip and a way into the quiz;
 *  - during the quiz, structure names and the reading panel are gone, because
 *    the activity context says "quiz";
 *  - the result reaches the teacher's class view;
 *  - a teacher who pressed "Start lecture" gets the presentation layout.
 */

test('student: a module, then a quiz that hides the answers', async ({ page, request }) => {
  await resetModules(request);
  // The module and its quiz are two grants: without the second there is no
  // quiz to sit, which is a separate test below.
  const student = await giveModule(request, 'laila', 'kidney', { quiz: true });

  await markCalibrated(request, 'laila', 'study123');
  await signInAs(page, request, 'laila', 'study123');
  await tap(page, /My modules/);
  await tap(page, /Open the Kidney module/);

  // The viewer says which module this is and offers its quiz.
  await expect(page.getByText('Kidney module')).toBeVisible({ timeout: 20_000 });
  // The reading panel is there while studying...
  await expect(page.getByText('Organ overview')).toBeVisible();

  await tap(page, /Take the quiz/);

  // R5: the quiz says what it watches before it starts, so a student is never
  // measured without being told.
  await expect(page.getByRole('heading', { name: /Kidney quiz/ })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText(/says something out loud/)).toBeVisible();
  await tap(page, /Start the quiz/);

  // ...and gone in the quiz, together with the structure names. That is the
  // context rule firing, not anything the quiz screen does itself.
  await expect(page.getByText('Question 1 of')).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText(/Watching your attention/)).toBeVisible();
  await expect(page.getByText('Organ overview')).toBeHidden();
  await expect(page.getByText(/Quiz: structure names are hidden/)).toBeVisible();

  // Answer every question, taking the first option each time. A click that lands
  // while the last answer is still being marked is ignored, so allow a few extra.
  for (let i = 0; i < 14; i++) {
    const options = page.locator('[role=button]').filter({ hasNotText: 'Back' });
    const first = options.nth(0);
    if (!(await first.isVisible().catch(() => false))) break;
    const box = await first.boundingBox();
    if (!box) break;
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 3 });
    await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
    await page.waitForTimeout(1700); // feedback, then the next question
    if (await page.getByRole('button', { name: /Hand in my quiz/ }).isVisible().catch(() => false)) break;
  }

  // R6: the quiz is handed in deliberately. It does not post itself.
  await expect(page.getByRole('button', { name: /Hand in my quiz/ })).toBeVisible({ timeout: 20_000 });
  await tap(page, /Hand in my quiz/);
  await expect(page.getByText('Sent to your teacher')).toBeVisible({ timeout: 20_000 });

  // The teacher sees the score.
  const teacher = await apiLogin(request, 'hani', 'teach123');
  const headers = { ...LOCAL, Authorization: `Bearer ${teacher.token}` };
  const report = await (await request.get(`${API}/class`, { headers })).json();
  const row = report.students.find((r: { user: { id: string } }) => r.user.id === student.id);
  expect(row.modules.kidney.result.total).toBeGreaterThan(0);
});

test('teacher: Start lecture gives the presentation layout', async ({ page, request }) => {
  // The teacher has calibrated before, so the lecture starts without the wizard.
  const teacher = await apiLogin(request, 'hani', 'teach123');
  await request.put(`${API}/users/${teacher.user.id}/profile`, {
    headers: { ...LOCAL, Authorization: `Bearer ${teacher.token}` },
    data: { calibration: { box: [0.2, 0.2, 0.8, 0.8] }, progress: { tutorialDone: true } },
  });

  await markCalibrated(request, 'hani', 'teach123');
  await signInAs(page, request, 'hani', 'teach123');
  await expect(page.getByRole('button', { name: /Start teaching/ })).toBeVisible({ timeout: 20_000 });
  await tap(page, /Start teaching/);
  await tap(page, 'Open Heart');

  // Lecture layout: no reading panel, and the app says why.
  await expect(page.getByText(/Lecture mode: large labels/)).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText('Organ overview')).toBeHidden();

  // Ending the lecture returns the normal layout.
  await tap(page, 'Back');
  await expect(page.getByRole('heading', { name: 'Choose a module to teach' })).toBeVisible();
  await tap(page, 'Back');
  await expect(page.getByRole('button', { name: /Modules & students/ })).toBeVisible();
});

test('a module without its quiz is material only (R9)', async ({ page, request }) => {
  await resetModules(request);
  await giveModule(request, 'salma', 'lungs'); // no quiz ticked

  await markCalibrated(request, 'salma', 'study123');
  await signInAs(page, request, 'salma', 'study123');
  await tap(page, /My modules/);
  await expect(page.getByText(/Material only/)).toBeVisible({ timeout: 20_000 });
  await tap(page, /Open the Lungs module/);

  await expect(page.getByText('Lungs module')).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText(/Quiz not set yet/)).toBeVisible();
  await expect(page.getByRole('button', { name: /Take the quiz/ })).toHaveCount(0);
});

test('the teacher ticks the quiz box and the student can sit it', async ({ page, request }) => {
  await resetModules(request);
  const student = await giveModule(request, 'nour', 'liver');

  // The teacher's screen: the student is in the module, the box is not ticked.
  const teacher = await apiLogin(request, 'hani', 'teach123');
  await request.put(`${API}/users/${teacher.user.id}/profile`, {
    headers: { ...LOCAL, Authorization: `Bearer ${teacher.token}` },
    data: { calibration: { box: [0.2, 0.2, 0.8, 0.8] }, progress: { tutorialDone: true } },
  });
  await markCalibrated(request, 'hani', 'teach123');
  await signInAs(page, request, 'hani', 'teach123');
  await tap(page, /Modules & students/);
  await tap(page, /Liver module/);
  await expect(page.getByText(/Has the material — quiz not set/)).toBeVisible({ timeout: 20_000 });

  await tap(page, new RegExp(`${student.name}: set this module's quiz`));
  await expect(page.getByText(/quiz open, not taken yet/)).toBeVisible({ timeout: 10_000 });

  // And the student now has it.
  const headers = { ...LOCAL, Authorization: `Bearer ${teacher.token}` };
  const { modules } = await (await request.get(`${API}/modules`, { headers })).json();
  expect(modules.liver[student.id].quizAssigned).toBe(true);
});
