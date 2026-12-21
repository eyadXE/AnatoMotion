import { expect, test, type APIRequestContext, type Page } from '@playwright/test';
import { giveModule, openModule, resetModules, startSignedIn, tap } from './helpers';
import { Signals, cardFrame } from './signals';

/**
 * Item 3 end to end: the AR view switches the viewer over to the camera image.
 *
 * There is no webcam in CI, so the stream cannot show anything - what is
 * checked here is the wiring: the toggle exists, it asks the service to start
 * looking for an anchor, the backdrop and the explanation appear, and turning
 * it off puts the normal 3D view back. The pose maths has its own unit tests
 * (`useAnchor.test.ts`) and the marker pose recovery is covered in
 * `backend/tests/test_anchor.py`.
 */

test('the AR view can be switched on and off from the view tools', async ({ page, request }) => {
  const requests: string[] = [];
  page.on('websocket', (ws) =>
    ws.on('framesent', (f) => {
      if (typeof f.payload === 'string' && f.payload.includes('"ar"')) requests.push(f.payload);
    }),
  );

  await resetModules(request);
  await giveModule(request, 'nour', 'heart');
  await startSignedIn(page, request, 'nour', 'study123');
  await openModule(page, /Open the Heart module/);
  await page.waitForTimeout(2500); // model load

  // Off by default: the ordinary 3D view, with its pointing hint.
  await expect(page.getByText(/Point at a structure to name it/)).toBeVisible();

  await tap(page, /AR view off/);
  await expect(page.getByText(/Make a fist and move it/)).toBeVisible();
  await expect(page.getByText(/Point at a structure to name it/)).toBeHidden();
  expect(requests.some((p) => p.includes('"ar":true'))).toBe(true);

  // No webcam here, so the stream never sends a frame. It must say so rather
  // than leaving a black rectangle with no explanation.
  await expect(page.getByText(/No camera picture/)).toBeVisible({ timeout: 10_000 });

  await tap(page, /AR view on/);
  await expect(page.getByText(/Make a fist and move it/)).toBeHidden();
  await expect(page.getByText(/Point at a structure to name it/)).toBeVisible();
  expect(requests.some((p) => p.includes('"ar":false'))).toBe(true);
});

test('leaving the viewer switches the AR search off again', async ({ page, request }) => {
  const sent: string[] = [];
  page.on('websocket', (ws) =>
    ws.on('framesent', (f) => {
      if (typeof f.payload === 'string' && f.payload.includes('"ar"')) sent.push(f.payload);
    }),
  );

  await resetModules(request);
  await giveModule(request, 'omar', 'heart');
  await startSignedIn(page, request, 'omar', 'study123');
  await openModule(page, /Open the Heart module/);
  await page.waitForTimeout(2000);
  await tap(page, /AR view off/);
  await expect(page.getByText(/Make a fist and move it/)).toBeVisible();

  await tap(page, 'Back'); // the Back button: there is no back gesture any more
  await expect(page.getByRole('heading', { name: 'My modules' })).toBeVisible();
  // The ArUco sweep and the second video stream are real work: they must stop.
  expect(sent[sent.length - 1]).toContain('"ar":false');
});

/** The 3D layer alone, small: everything in it that is not organ is transparent. */
async function organLayer(page: Page): Promise<number[]> {
  await page.waitForTimeout(700); // the pose eases in
  return page.evaluate(
    () =>
      new Promise<number[]>((resolve) =>
        requestAnimationFrame(() => {
          const gl = document.querySelector<HTMLCanvasElement>('canvas[data-engine]')!;
          const copy = document.createElement('canvas');
          copy.width = 240;
          copy.height = 135;
          const ctx = copy.getContext('2d', { willReadFrequently: true })!;
          ctx.drawImage(gl, 0, 0, 240, 135);
          resolve(Array.from(ctx.getImageData(0, 0, 240, 135).data));
        }),
      ),
  );
}

/** How much of the layer is organ. */
const organPixels = async (page: Page) => (await organLayer(page)).filter((v, i) => i % 4 === 3 && v > 40).length;

/** The share of the layer that differs between two looks at it. */
const changed = (a: number[], b: number[]) => a.filter((v, i) => Math.abs(v - b[i]!) > 12).length / a.length;

async function openAr(page: Page, request: APIRequestContext) {
  await resetModules(request);
  await giveModule(request, 'nour', 'heart');
  const signals = await Signals.on(page);
  await startSignedIn(page, request, 'nour', 'study123');
  await openModule(page, /Open the Heart module/);
  await page.waitForTimeout(2000); // model load
  signals.ownFrames = true;
  signals.stream(cardFrame(null), 30);
  await tap(page, /AR view off/);
  await expect(page.getByText(/Make a fist and move it/)).toBeVisible();
  return signals;
}

test('the organ stands still in the room, and turns and zooms by hand', async ({ page, request }) => {
  const signals = await openAr(page, request);

  // No card anywhere, and the organ is there - and it does not move.
  await page.mouse.move(300, 990); // off the model, so nothing is highlighted
  const still = await organPixels(page);
  expect(still).toBeGreaterThan(200);
  const before = await organLayer(page);
  // It stands to the left, whole, and leaves the middle to the person's face.
  const columns = before.flatMap((v, i) => (i % 4 === 3 && v > 40 ? [((i - 3) / 4) % 240] : []));
  expect(Math.min(...columns) / 240).toBeGreaterThan(0.01);
  expect(Math.max(...columns) / 240).toBeLessThan(0.45);
  expect(changed(before, await organLayer(page))).toBe(0);

  // A card waved about does nothing to it.
  signals.stream(cardFrame('brain'), 30);
  expect(changed(before, await organLayer(page))).toBe(0);
  signals.stream(cardFrame(null), 30);

  // A fist turns it.
  for (let i = 0; i < 10; i++) signals.send({ ...cardFrame(null), rotateDelta: { dx: 0.03, dy: 0 } });
  expect(changed(before, await organLayer(page))).toBeGreaterThan(0.02);

  // A pinch brings it nearer.
  for (let i = 0; i < 10; i++) signals.send({ ...cardFrame(null), zoomDelta: 0.05 });
  expect(await organPixels(page)).toBeGreaterThan(still * 1.4);
});

test('following the card is a choice: the organ sits on it, swaps with it, and resizes', async ({ page, request }) => {
  const signals = await openAr(page, request);
  const standing = await organPixels(page);
  await tap(page, /follow an organ card/);
  await expect(page.getByText(/Hold an organ card up/)).toBeVisible();
  expect(await organPixels(page)).toBe(0); // no card, no organ

  signals.stream(cardFrame('heart'), 30);
  await expect(page.getByText(/On your Heart/)).toBeVisible();
  const heart = await organPixels(page);
  expect(heart).toBeGreaterThan(50);

  // Every tool is on screen, with the most of them the viewer ever shows.
  const stage = (await page.locator('main').boundingBox())!;
  for (const name of [/Zoom in/, /Zoom out/, /Reset view/, /Make the organ bigger/, /Flip it/, /Show inside/]) {
    const box = (await page.getByRole('button', { name }).boundingBox())!;
    expect(box.y, `${name} is cut off`).toBeGreaterThanOrEqual(stage.y);
    expect(box.y + box.height, `${name} is cut off`).toBeLessThanOrEqual(stage.y + stage.height);
  }

  // Another card is another organ - the card decides, not the open module.
  signals.stream(cardFrame('brain'), 30);
  await expect(page.getByText(/On your Brain/)).toBeVisible();
  await page.waitForTimeout(1500); // the brain loads
  const brain = await organPixels(page);
  expect(brain).toBeGreaterThan(50);
  expect(brain).not.toBe(heart);

  await tap(page, /Make the organ bigger/);
  await expect(page.getByText(/× life size/)).toBeVisible();
  expect(await organPixels(page)).toBeGreaterThan(brain * 1.3);

  // Back to standing still: the module's own organ, where it was.
  await tap(page, /let the organ stand still/);
  await page.waitForTimeout(1500);
  const again = await organPixels(page);
  expect(Math.abs(again - standing) / standing).toBeLessThan(0.1);
});
