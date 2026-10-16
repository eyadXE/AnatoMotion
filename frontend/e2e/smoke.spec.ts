import { expect, test, type Page } from '@playwright/test';

/** Moves the simulated pen onto an element and pinch-taps it (left click = pinch-tap in dev mode). */
async function tap(page: Page, text: string | RegExp) {
  const el = page.getByRole('button', { name: text }).first();
  await expect(el).toBeVisible();
  const box = (await el.boundingBox())!;
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 4 });
  await page.waitForTimeout(100);
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
}

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() =>
    localStorage.setItem('anatomotion.state', JSON.stringify({ calibrated: true, tutorialDone: true, lastOrgan: null })),
  );
});

test('Home → Library → Viewer → select part → Back', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));

  await page.goto('/');
  await expect(page.getByRole('button', { name: 'Start studying' })).toBeVisible({ timeout: 10_000 });

  await tap(page, 'Start studying');
  await expect(page.getByRole('heading', { name: 'Choose an organ' })).toBeVisible();
  await expect(page.getByRole('button', { name: /^Open / })).toHaveCount(6);

  await tap(page, 'Open Heart');
  await expect(page.getByText('Organ overview')).toBeVisible();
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
  await expect(page.getByRole('heading', { name: 'Choose an organ' })).toBeVisible();

  // swipe right (Backspace in dev mode) = Back to home
  await page.keyboard.press('Backspace');
  await expect(page.getByRole('button', { name: 'Start studying' })).toBeVisible();
  expect(errors).toEqual([]);
});

test('Open palm opens the pause menu; Exit asks for confirmation', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('button', { name: 'Start studying' })).toBeVisible({ timeout: 10_000 });
  await page.keyboard.press('m'); // palm hold
  await expect(page.getByRole('dialog', { name: 'Paused' })).toBeVisible();
  await tap(page, 'Resume');
  await expect(page.getByRole('dialog', { name: 'Paused' })).toBeHidden();

  await page.waitForTimeout(450); // select cooldown
  await tap(page, 'Exit');
  await expect(page.getByRole('dialog')).toContainText('Exit AnatoMotion?');
  await tap(page, 'Cancel');
  await expect(page.getByRole('dialog')).toBeHidden();
});
