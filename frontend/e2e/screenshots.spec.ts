import { expect, test } from '@playwright/test';
import { API, LOCAL, apiLogin, resetAssignments, tap, signInAs } from './helpers';

/**
 * Captures the figures for the Phase IV report into `docs/screenshots/`.
 *
 * Not an assertion suite - run it when the UI changes and you need fresh
 * figures:  npx playwright test screenshots
 */
const DIR = '../docs/screenshots';

test('capture the welcome flow and the student home screen', async ({ page, request }) => {
  // 1. Welcome: two targets, nothing to type
  await page.goto('/');
  await expect(page.getByRole('button', { name: /Sign in with your face/ })).toBeVisible({ timeout: 20_000 });
  await page.screenshot({ path: `${DIR}/01-welcome.png` });

  // 2. Pick a role, then the face scan
  await tap(page, /Sign up with your face/);
  await expect(page.getByRole('button', { name: /Teacher/ })).toBeVisible();
  await page.screenshot({ path: `${DIR}/02-role.png` });
  await tap(page, /Student/);
  await expect(page.getByRole('heading', { name: /Look at the camera/ })).toBeVisible();
  await page.waitForTimeout(1200); // catch the countdown
  await page.screenshot({ path: `${DIR}/02b-face-scan.png` });
  await page.evaluate(() => localStorage.clear());

  // 3-5. Teacher console
  await signInAs(page, request, 'hani', 'teach123');
  await expect(page.getByRole('tab', { name: 'Students' })).toBeVisible({ timeout: 20_000 });
  await page.screenshot({ path: `${DIR}/03-console-students.png` });

  await page.getByRole('tab', { name: 'Assignments' }).click();
  await page.getByRole('checkbox', { name: 'Mitral valve', exact: true }).check();
  await page.getByRole('checkbox', { name: 'Aortic valve', exact: true }).check();
  await expect(page.getByRole('tab', { name: /Ready-made/ })).toBeVisible();
  await page.getByRole('checkbox', { name: /Which valve sits between the left atrium/ }).check();
  await page.getByRole('checkbox', { name: /How many cusps does the mitral valve/ }).check();
  await expect(page.getByText(/Quiz — 2 questions chosen/)).toBeVisible();
  await page.screenshot({ path: `${DIR}/04-console-assign.png`, fullPage: true });

  await page.getByRole('tab', { name: 'Class progress' }).click();
  await expect(page.getByRole('heading', { name: 'Class progress' })).toBeVisible();
  await page.screenshot({ path: `${DIR}/05-console-class.png` });

  // 6. A student's start menu, with assigned work first.
  // The teacher is still signed in in this tab, so clear the stored token first.
  await page.evaluate(() => localStorage.clear());
  const { token, user } = await apiLogin(request, 'nour', 'study123');
  await request.put(`${API}/users/${user.id}/profile`, {
    headers: { ...LOCAL, Authorization: `Bearer ${token}` },
    data: { calibration: { box: [0.2, 0.2, 0.8, 0.8] }, progress: { tutorialDone: true, lastOrgan: 'liver' } },
  });
  await signInAs(page, request, 'nour', 'study123');
  await expect(page.getByRole('button', { name: 'Start studying' })).toBeVisible({ timeout: 20_000 });
  await page.waitForTimeout(600);
  await page.screenshot({ path: `${DIR}/06-student-home.png` });
});

test('capture the context adaptations: assigned work, quiz and lecture', async ({ page, request }) => {
  // --- student: assigned work in the viewer, then the quiz
  await resetAssignments(request);
  const teacher = await apiLogin(request, 'hani', 'teach123');
  const auth = { ...LOCAL, Authorization: `Bearer ${teacher.token}` };
  const roster = await (await request.get(`${API}/users`, { headers: auth })).json();
  const omar = roster.users.find((u: { username: string }) => u.username === 'omar');

  const created = await request.post(`${API}/assignments`, {
    headers: auth,
    data: {
      title: 'Heart valves',
      organ: 'heart',
      parts: ['mitral_valve', 'aortic_valve'],
      quiz: [
        {
          id: 'q1',
          type: 'choice',
          prompt: 'Which valve sits between the left atrium and the left ventricle?',
          options: ['Mitral valve', 'Aortic valve', 'Tricuspid valve', 'Pulmonary valve'],
          answer: 0,
        },
        { id: 'q2', type: 'point', prompt: 'Point at the aortic valve', partId: 'aortic_valve' },
      ],
      assignedTo: [omar.id],
      dueAt: Date.now() / 1000 + 3600 * 20,
    },
  });
  const assignment = (await created.json()).assignment;

  const omarAuth = await apiLogin(request, 'omar', 'study123');
  await request.put(`${API}/users/${omar.id}/profile`, {
    headers: { ...LOCAL, Authorization: `Bearer ${omarAuth.token}` },
    data: { calibration: { box: [0.2, 0.2, 0.8, 0.8] }, progress: { tutorialDone: true } },
  });

  await signInAs(page, request, 'omar', 'study123');
  await tap(page, /Open assigned work/);
  await expect(page.getByText('Heart valves')).toBeVisible({ timeout: 20_000 });
  await page.waitForTimeout(2500); // model load
  await page.screenshot({ path: `${DIR}/07-assigned-work.png` });

  await tap(page, /Take the quiz/);
  await expect(page.getByText('Question 1 of 2')).toBeVisible({ timeout: 20_000 });
  await page.screenshot({ path: `${DIR}/08-quiz-choice.png` });
  await tap(page, 'Mitral valve');
  await expect(page.getByText('Question 2 of 2')).toBeVisible({ timeout: 5000 });
  await page.waitForTimeout(2500);
  await page.screenshot({ path: `${DIR}/09-quiz-point.png` });

  await request.delete(`${API}/assignments/${assignment.id}`, { headers: auth });

  // --- the AR view
  await page.evaluate(() => localStorage.clear());
  await signInAs(page, request, 'omar', 'study123');
  await tap(page, 'Start studying');
  await tap(page, 'Open Heart');
  await page.waitForTimeout(2500);
  await tap(page, /AR view off/);
  await expect(page.getByText(/hold the marker up/)).toBeVisible({ timeout: 10_000 });
  await page.waitForTimeout(800);
  await page.screenshot({ path: `${DIR}/11-ar-view.png` });

  // --- air commands: the legend grows the drawn strokes
  await tap(page, /AR view on/);
  await page.waitForTimeout(400);
  await tap(page, /Air commands off/);
  await expect(page.getByText('Draw a circle')).toBeVisible();
  await page.waitForTimeout(400);
  await page.screenshot({ path: `${DIR}/12-air-commands.png` });

  // --- teacher: the lecture layout
  await page.evaluate(() => localStorage.clear());
  await request.put(`${API}/users/${teacher.user.id}/profile`, {
    headers: auth,
    data: { calibration: { box: [0.2, 0.2, 0.8, 0.8] }, progress: { tutorialDone: true } },
  });
  await signInAs(page, request, 'hani', 'teach123');
  await page.getByRole('button', { name: /Start lecture/ }).click();
  await expect(page.getByRole('button', { name: 'Start studying' })).toBeVisible({ timeout: 20_000 });
  await tap(page, 'Start studying');
  await tap(page, 'Open Heart');
  await expect(page.getByText(/Lecture mode/)).toBeVisible({ timeout: 20_000 });
  await page.waitForTimeout(2000);
  await page.screenshot({ path: `${DIR}/10-lecture-mode.png` });
});
