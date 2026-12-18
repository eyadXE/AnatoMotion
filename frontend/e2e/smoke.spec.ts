import { expect, test } from '@playwright/test';
import { giveModule, openModule, resetModules, startSignedIn, tap } from './helpers';

// Every study-stage test begins signed in as a student who has already
// calibrated: the camera and the gestures are what these tests are about.
test('Home → My modules → Viewer → select part → Back', async ({ page, request }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));

  await resetModules(request);
  await giveModule(request, 'nour', 'heart');
  await startSignedIn(page, request, 'nour', 'study123');

  // A student has one door: their own modules. The library is the teacher's.
  await openModule(page, /Open the Heart module/);
  await expect(page.getByText('Organ overview')).toBeVisible({ timeout: 20_000 });
  await page.waitForTimeout(3000); // model load

  // point at the middle of the 3D stage, then pinch-tap the part under the cursor
  const stage = (await page.locator('canvas').boundingBox())!;
  const x = stage.x + stage.width * 0.45;
  const y = stage.y + stage.height * 0.5;
  await page.mouse.move(x, y, { steps: 5 });
  await page.waitForTimeout(400);
  await page.mouse.click(x, y);
  await expect(page.getByText('Selected structure')).toBeVisible();
  const partName = await page.locator('aside h2').textContent();
  expect(partName).not.toBe('Heart');

  // dwell also works: hold still on a tab
  const tab = (await page.getByRole('button', { name: 'Clinical' }).boundingBox())!;
  await page.mouse.move(tab.x + tab.width / 2, tab.y + tab.height / 2, { steps: 3 });
  await expect(page.getByRole('heading', { name: 'Clinical relevance' })).toBeVisible({ timeout: 3000 });

  await tap(page, 'Back');
  await expect(page.getByRole('heading', { name: 'My modules' })).toBeVisible();

  // There is no back gesture any more: the Back button is the way out.
  await tap(page, 'Back');
  await expect(page.getByRole('button', { name: /My modules/ })).toBeVisible();
  expect(errors).toEqual([]);
});

test('a student is offered no way into the library', async ({ page, request }) => {
  // R1: a student only ever sees what their teacher gave them. The library is
  // the teacher's lecture chooser. (That a student who reaches it anyway is
  // sent to their modules is checked in LibraryScreen's own unit test - there
  // is no navigation left here that can get them there to try it.)
  await resetModules(request);
  await startSignedIn(page, request, 'omar', 'study123');
  await expect(page.getByRole('button', { name: 'Start studying' })).toHaveCount(0);
  await expect(page.getByRole('heading', { name: /Choose a module to teach/ })).toHaveCount(0);
});

test('Open palm opens the pause menu; Exit asks for confirmation', async ({ page, request }) => {
  await startSignedIn(page, request, 'omar', 'study123');
  await page.keyboard.press('m'); // thumbs-up = the menu
  await expect(page.getByRole('dialog', { name: 'Paused' })).toBeVisible();
  await tap(page, 'Resume');
  await expect(page.getByRole('dialog', { name: 'Paused' })).toBeHidden();

  await page.waitForTimeout(450); // select cooldown
  await tap(page, 'Exit');
  await expect(page.getByRole('dialog')).toContainText('Exit AnatoMotion?');
  await tap(page, 'Cancel');
  await expect(page.getByRole('dialog')).toBeHidden();
});
