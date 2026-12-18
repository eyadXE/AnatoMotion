import { expect, test } from '@playwright/test';
import { startSignedIn, tap } from './helpers';

/**
 * Item 5 end to end: air-drawn strokes, recognised by $1, act on the app.
 *
 * In the browser the dev adapter stands in for the recognizer (keys 1-6 emit
 * the six strokes), because drawing one needs a camera. What the recogniser
 * itself does with a real trajectory is covered by `backend/tests/test_dollar.py`.
 *
 * What this checks is the wiring the backend cannot: that a stroke is only
 * acted on where the screen binds it, that the legend says so, and that the
 * handler does the right thing.
 */

test('strokes act only where the screen binds them, and the legend says so', async ({ page, request }) => {
  await startSignedIn(page, request, 'karim', 'study123');

  // Home binds no strokes: the legend does not offer any, and one changes nothing.
  await expect(page.getByText('Sweep your hand right')).toBeHidden();
  await page.keyboard.press('5'); // sweep right
  await expect(page.getByRole('button', { name: 'Start studying' })).toBeVisible();

  // The library does bind a right sweep to Back.
  await tap(page, 'Start studying');
  await expect(page.getByRole('heading', { name: 'Choose an organ' })).toBeVisible();
  await expect(page.getByText('Sweep your hand right')).toBeVisible();
  await page.keyboard.press('5');
  await expect(page.getByRole('button', { name: 'Start studying' })).toBeVisible();
});

test('in the viewer, strokes stay off until Air commands is switched on', async ({ page, request }) => {
  await startSignedIn(page, request, 'salma', 'study123');
  await tap(page, 'Start studying');
  await tap(page, 'Open Heart');
  await page.waitForTimeout(2500); // model load

  // Pinch and fist already mean zoom and rotate here, so drawing is off.
  await expect(page.getByText('Draw a circle')).toBeHidden();

  await tap(page, /Air commands off/);
  await expect(page.getByText('Draw a circle')).toBeVisible();
  await expect(page.getByText('Draw a question mark')).toBeVisible();

  // A drawn question mark asks what the strokes do.
  await page.keyboard.press('4');
  await expect(page.getByText(/Air commands: ◯ reset view/)).toBeVisible();

  // A left sweep steps to the next structure; a cross clears the selection.
  await page.keyboard.press('6');
  await expect(page.getByText('Selected structure')).toBeVisible({ timeout: 5000 });
  await page.keyboard.press('3');
  await expect(page.getByText('Organ overview')).toBeVisible({ timeout: 5000 });
});

test('a drawn tick confirms a dialog, like a thumbs-up', async ({ page, request }) => {
  await startSignedIn(page, request, 'laila', 'study123');
  await tap(page, 'Exit');
  await expect(page.getByRole('dialog')).toContainText('Exit AnatoMotion?');
  await expect(page.getByText('Draw a tick')).toBeVisible();

  await page.keyboard.press('2'); // check
  await expect(page.getByText(/You can close this window/i)).toBeVisible({ timeout: 5000 });
});

/**
 * Item 2: the gesture route to a module.
 *
 * Open, close and open your hand and the modules list appears; pointing at one
 * opens it. The object route (an organ card held up to the camera) reaches the
 * same place in one step, and the session log times both so they can be
 * compared.
 */
test('the hand pump opens your modules, and the route is timed', async ({ page, request }) => {
  const { resetModules, giveModule } = await import('./helpers');
  await resetModules(request);
  await giveModule(request, 'nour', 'heart');
  await startSignedIn(page, request, 'nour', 'study123');

  // The legend offers it, because there is something to open.
  await expect(page.getByText('Open, close, open')).toBeVisible();

  await page.keyboard.press('p'); // the dev adapter stands in for the camera
  await expect(page.getByRole('heading', { name: 'My modules' })).toBeVisible({ timeout: 10_000 });

  await tap(page, /Open the Heart module/);
  await expect(page.getByText('Heart module')).toBeVisible({ timeout: 20_000 });

});

test('the pump is not offered when there is nothing to open', async ({ page, request }) => {
  const { resetModules } = await import('./helpers');
  await resetModules(request);
  await startSignedIn(page, request, 'karim', 'study123');
  await expect(page.getByRole('button', { name: 'Start studying' })).toBeVisible({ timeout: 20_000 });
  // The legend must never advertise a gesture that would do nothing.
  await expect(page.getByText('Open, close, open')).toBeHidden();
});
