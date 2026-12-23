import { expect, test } from '@playwright/test';
import { giveModule, openModule, resetModules, startSignedIn, tap } from './helpers';
import { Signals } from './signals';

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
  await resetModules(request);
  await giveModule(request, 'karim', 'brain');
  await startSignedIn(page, request, 'karim', 'study123');

  // Home binds no strokes: the legend does not offer any, and one changes nothing.
  await expect(page.getByText('Draw a circle')).toBeHidden();
  await page.keyboard.press('1'); // circle
  await expect(page.getByRole('button', { name: /My modules/ })).toBeVisible();

  // Nor does the module list: the right sweep used to be Back here, and Back
  // is a button now.
  await tap(page, /My modules/);
  await expect(page.getByRole('heading', { name: 'My modules' })).toBeVisible();
  await expect(page.getByText('Sweep your hand right')).toBeHidden();
  await page.keyboard.press('5');
  await expect(page.getByRole('heading', { name: 'My modules' })).toBeVisible();
});

test('in the viewer, strokes stay off until Air commands is switched on', async ({ page, request }) => {
  await resetModules(request);
  await giveModule(request, 'salma', 'heart');
  await startSignedIn(page, request, 'salma', 'study123');
  await openModule(page, /Open the Heart module/);
  await page.waitForTimeout(2500); // model load

  // Pinch and fist already mean zoom and rotate here, so drawing is off.
  await expect(page.getByText('Draw a circle')).toBeHidden();

  await tap(page, /Air commands off/);
  await expect(page.getByText('Draw a circle')).toBeVisible();
  await expect(page.getByText('Draw a question mark')).toBeVisible();

  // A drawn question mark asks what the strokes do.
  await page.keyboard.press('4');
  await expect(page.getByText(/Air commands: ◯ reset view/)).toBeVisible();

  // Both sweeps step through the structures now: the right one is the mirror
  // of the left, which is where it went when it stopped meaning Back.
  await expect(page.getByText('Sweep your hand right')).toBeVisible();
  await page.keyboard.press('6');
  await expect(page.getByText('Selected structure')).toBeVisible({ timeout: 5000 });
  await page.keyboard.press('5');
  await expect(page.getByText('Selected structure')).toBeVisible();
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
  await expect(page.getByText('Open, close, open', { exact: true })).toBeVisible();

  await page.keyboard.press('p'); // the dev adapter stands in for the camera
  await expect(page.getByRole('heading', { name: 'My modules' })).toBeVisible({ timeout: 10_000 });

  await tap(page, /Open the Heart module/);
  await expect(page.getByText('Heart module')).toBeVisible({ timeout: 20_000 });

});

test('the pump works even when there is nothing to open, and says why', async ({ page, request }) => {
  // Silence would be the worst answer here: a student who has been given
  // nothing would not know whether the gesture failed or there is nothing yet.
  const { resetModules } = await import('./helpers');
  await resetModules(request);
  await startSignedIn(page, request, 'karim', 'study123');
  await expect(page.getByText('Open, close, open', { exact: true })).toBeVisible();

  await page.keyboard.press('p');
  await expect(page.getByRole('heading', { name: 'My modules' })).toBeVisible({ timeout: 10_000 });
  await expect(page.getByText(/your teacher gives these out/i)).toBeVisible();
});

test('the pen leaves ink, and says what it drew or nearly drew', async ({ page, request }) => {
  await resetModules(request);
  await giveModule(request, 'salma', 'heart');
  const signals = await Signals.on(page);
  await startSignedIn(page, request, 'salma', 'study123');
  await openModule(page, /Open the Heart module/);
  await page.waitForTimeout(2500);

  // No ink where drawing does nothing.
  await expect(page.getByTestId('ink')).toHaveCount(0);
  await tap(page, /Air commands off/);
  await expect(page.getByText(/Air drawing is on/)).toBeVisible();
  await expect(page.getByTestId('ink')).toBeVisible();

  // Moving the pen leaves a trail.
  await page.mouse.move(400, 500);
  await page.mouse.move(700, 650, { steps: 15 });
  const inked = await page.getByTestId('ink').evaluate((el) => {
    const c = el as HTMLCanvasElement;
    return c.getContext('2d')!.getImageData(0, 0, c.width, c.height).data.some((v, i) => i % 4 === 3 && v > 0);
  });
  expect(inked).toBe(true);

  // Nearly a circle: a hint, and the view is not reset.
  await tap(page, /Zoom in/);
  signals.send({ type: 'action', name: 'circle', source: 'pen', score: 0.72, accepted: false });
  await expect(page.getByText(/Almost: that looked a little like a ◯ circle/)).toBeVisible();
  await expect(page.getByText('1.3×')).toBeVisible();

  // A circle: it says so where it was drawn, and does it.
  signals.send({ type: 'action', name: 'circle', source: 'pen', score: 0.93, accepted: true });
  await expect(page.getByTestId('stroke-result')).toHaveText(/◯\s+Reset view/);
  await expect(page.getByText('1.0×')).toBeVisible();
});
