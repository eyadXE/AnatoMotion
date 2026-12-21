import { expect, test } from '@playwright/test';
import { giveModule, markCalibrated, resetModules, signInAs, tap } from './helpers';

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

  // 3-5. The teacher's side, all pointed at
  await resetModules(request);
  await giveModule(request, 'nour', 'heart');
  await giveModule(request, 'omar', 'heart');
  await signInAs(page, request, 'hani', 'teach123');
  await expect(page.getByRole('button', { name: /Modules/ })).toBeVisible({ timeout: 20_000 });
  await page.screenshot({ path: `${DIR}/03-teacher-home.png` });

  await tap(page, /Modules/);
  await expect(page.getByRole('button', { name: /Heart module/ })).toBeVisible();
  await page.screenshot({ path: `${DIR}/04-modules.png` });

  await tap(page, /Heart module/);
  await expect(page.getByRole('heading', { name: 'Heart' })).toBeVisible();
  await page.waitForTimeout(400);
  await page.screenshot({ path: `${DIR}/05-module-students.png` });

  // 6. A student's start menu, with their modules first.
  await markCalibrated(request, 'nour', 'study123');
  await signInAs(page, request, 'nour', 'study123');
  await expect(page.getByRole('button', { name: /My modules/ })).toBeVisible({ timeout: 20_000 });
  await page.waitForTimeout(600);
  await page.screenshot({ path: `${DIR}/06-student-home.png` });
});

test('capture the context adaptations: assigned work, quiz and lecture', async ({ page, request }) => {
  // --- student: a module in the viewer, then its quiz
  await resetModules(request);
  await giveModule(request, 'omar', 'heart', { quiz: true });

  await signInAs(page, request, 'omar', 'study123');
  await tap(page, /My modules/);
  await expect(page.getByRole('heading', { name: 'My modules' })).toBeVisible();
  await page.screenshot({ path: `${DIR}/06b-my-modules.png` });

  await tap(page, /Open the Heart module/);
  await expect(page.getByText('Heart module')).toBeVisible({ timeout: 20_000 });
  await page.waitForTimeout(2500); // model load
  await page.screenshot({ path: `${DIR}/07-module-viewer.png` });

  await tap(page, /Take the quiz/);
  await expect(page.getByRole('heading', { name: /Heart quiz/ })).toBeVisible({ timeout: 20_000 });
  await page.waitForTimeout(400);
  await page.screenshot({ path: `${DIR}/07b-quiz-gate.png` });

  await tap(page, /Start the quiz/);
  await expect(page.getByText('Question 1 of')).toBeVisible({ timeout: 20_000 });
  await page.screenshot({ path: `${DIR}/08-quiz-choice.png` });

  // --- the AR view
  await signInAs(page, request, 'omar', 'study123');
  await tap(page, /My modules/);
  await tap(page, /Open the Heart module/);
  await page.waitForTimeout(2500);
  await tap(page, /AR view off/);
  await expect(page.getByText(/Make a fist and move it/)).toBeVisible({ timeout: 10_000 });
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
  await markCalibrated(request, 'hani', 'teach123');
  await signInAs(page, request, 'hani', 'teach123');
  await expect(page.getByRole('button', { name: /Start teaching/ })).toBeVisible({ timeout: 20_000 });
  await tap(page, /Start teaching/);
  await tap(page, 'Open Heart');
  await expect(page.getByText(/Lecture mode/)).toBeVisible({ timeout: 20_000 });
  await page.waitForTimeout(2000);
  await page.screenshot({ path: `${DIR}/10-lecture-mode.png` });
});
