import { expect, test } from '@playwright/test';
import { API, LOCAL, apiLogin, giveModule, resetModules, signInAs, tap } from './helpers';

/**
 * Item 1, in the shape it has now: the face is the account, and a teacher's
 * whole job is putting students into modules and taking them out again.
 *
 * The face scan itself needs a camera, which the end-to-end service does not
 * have, so these tests check the welcome screen contains nothing to type and
 * then join the session the way a successful scan would.
 */

test('the welcome screen asks for nothing but a face', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('button', { name: /Sign in with your face/ })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByRole('button', { name: /Sign up with your face/ })).toBeVisible();
  await expect(page.locator('input')).toHaveCount(0);
});

test('signing up asks for a role, then looks at you', async ({ page }) => {
  await page.goto('/');
  await tap(page, /Sign up with your face/);
  await expect(page.getByRole('button', { name: /Student/ })).toBeVisible();
  await expect(page.getByRole('button', { name: /Teacher/ })).toBeVisible();
  await tap(page, /Student/);

  await expect(page.getByRole('heading', { name: /Look at the camera/ })).toBeVisible();
  // No webcam here: it must fail in a way that explains itself and offers
  // another go, because there is no password to fall back to.
  await expect(page.getByRole('alert')).toBeVisible({ timeout: 20_000 });
  await expect(page.getByRole('button', { name: 'Try again' })).toBeVisible();
});

test('you can go back out of the role step', async ({ page }) => {
  await page.goto('/');
  await tap(page, /Sign in with your face/);
  await expect(page.getByRole('button', { name: /Student/ })).toBeVisible();
  await tap(page, 'Back');
  await expect(page.getByRole('button', { name: /Sign up with your face/ })).toBeVisible();
});

test('teacher: give a module by pointing, and take it away again', async ({ page, request }) => {
  await resetModules(request);
  await signInAs(page, request, 'hani', 'teach123');

  // A teacher lands on their own screen, not the student start menu.
  await expect(page.getByRole('button', { name: /Modules/ })).toBeVisible({ timeout: 20_000 });
  await tap(page, /Modules/);

  await expect(page.getByRole('button', { name: /Heart module/ })).toBeVisible();
  await tap(page, /Heart module/);
  await expect(page.getByRole('heading', { name: 'Heart' })).toBeVisible();

  // Dwell on a student to give them the module; the card says which it is.
  const nour = page.getByRole('button', { name: /Nour Adel/ });
  await expect(nour).toHaveAttribute('aria-label', /does not have this module/);
  await tap(page, /Nour Adel/);
  await expect(page.getByRole('button', { name: /Nour Adel, has this module/ })).toBeVisible();

  // And again to take it away - the same gesture, reversed.
  await page.waitForTimeout(500); // selection cooldown
  await tap(page, /Nour Adel/);
  await expect(page.getByRole('button', { name: /Nour Adel, does not have this module/ })).toBeVisible();
});

test('student: a module from the teacher appears on the start menu', async ({ page, request }) => {
  await resetModules(request);
  await giveModule(request, 'salma', 'brain');

  await signInAs(page, request, 'salma', 'study123');
  const modules = page.getByRole('button', { name: /My modules/ });
  await expect(modules).toBeVisible({ timeout: 20_000 });
  await expect(modules).toContainText('1 from your teacher');

  await tap(page, /My modules/);
  await expect(page.getByRole('heading', { name: 'My modules' })).toBeVisible();
  await expect(page.getByRole('button', { name: /Open the Brain module/ })).toBeVisible();
  // Only what they were given.
  await expect(page.getByRole('button', { name: /Open the Heart module/ })).toBeHidden();
});

test('a student cannot give out modules, even by calling the API', async ({ page, request }) => {
  const student = await apiLogin(request, 'karim', 'study123');
  const headers = { ...LOCAL, Authorization: `Bearer ${student.token}` };
  const resp = await request.put(`${API}/modules/heart/students/${student.user.id}`, { headers });
  expect(resp.status()).toBe(403);

  await signInAs(page, request, 'karim', 'study123');
  await expect(page.getByRole('button', { name: /^Modules/ })).toBeHidden();
});

test('signing out returns to the welcome screen', async ({ page, request }) => {
  await signInAs(page, request, 'laila', 'study123');
  await expect(page.getByRole('button', { name: 'Start studying' })).toBeVisible({ timeout: 20_000 });
  await tap(page, 'Sign out');
  await expect(page.getByRole('dialog')).toContainText('Sign out?');
  await tap(page, /^Sign out$/);
  await expect(page.getByRole('button', { name: /Sign in with your face/ })).toBeVisible();
});
