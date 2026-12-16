import { expect, test } from '@playwright/test';
import { API, LOCAL, apiLogin, uiLogin } from './helpers';

/**
 * Captures the figures for the Phase IV report into `docs/screenshots/`.
 *
 * Not an assertion suite - run it when the UI changes and you need fresh
 * figures:  npx playwright test screenshots
 */
const DIR = '../docs/screenshots';

test('capture the desk stage and the student home screen', async ({ page, request }) => {
  // 1. Sign in
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible({ timeout: 20_000 });
  await page.screenshot({ path: `${DIR}/01-signin.png` });

  // 2. Sign up, with the teacher role selected
  await page.getByRole('button', { name: 'Create an account' }).click();
  await page.getByRole('radio', { name: /Teacher/ }).click();
  await page.screenshot({ path: `${DIR}/02-signup.png` });

  // 3-5. Teacher console
  await uiLogin(page, 'hani', 'teach123');
  await expect(page.getByRole('tab', { name: 'Students' })).toBeVisible({ timeout: 20_000 });
  await page.screenshot({ path: `${DIR}/03-console-students.png` });

  await page.getByRole('tab', { name: 'Assignments' }).click();
  await page.getByRole('checkbox', { name: 'Mitral valve' }).check();
  await page.getByRole('checkbox', { name: 'Aortic valve' }).check();
  await expect(page.getByText(/Quiz preview/)).toBeVisible();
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
  await uiLogin(page, 'nour', 'study123');
  await expect(page.getByRole('button', { name: 'Start studying' })).toBeVisible({ timeout: 20_000 });
  await page.waitForTimeout(600);
  await page.screenshot({ path: `${DIR}/06-student-home.png` });
});
