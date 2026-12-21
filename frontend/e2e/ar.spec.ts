import { expect, test } from '@playwright/test';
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
  await expect(page.getByText(/Hold an organ card up to the camera/)).toBeVisible();
  await expect(page.getByText(/Point at a structure to name it/)).toBeHidden();
  expect(requests.some((p) => p.includes('"ar":true'))).toBe(true);

  // No webcam here, so the stream never sends a frame. It must say so rather
  // than leaving a black rectangle with no explanation.
  await expect(page.getByText(/No camera picture/)).toBeVisible({ timeout: 10_000 });

  await tap(page, /AR view on/);
  await expect(page.getByText(/Hold an organ card up to the camera/)).toBeHidden();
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
  await expect(page.getByText(/Hold an organ card up/)).toBeVisible();

  await tap(page, 'Back'); // the Back button: there is no back gesture any more
  await expect(page.getByRole('heading', { name: 'My modules' })).toBeVisible();
  // The ArUco sweep and the second video stream are real work: they must stop.
  expect(sent[sent.length - 1]).toContain('"ar":false');
});

test('the organ belongs to the card: it can be swapped, pinned and resized', async ({ page, request }) => {
  await resetModules(request);
  await giveModule(request, 'nour', 'heart');
  const signals = await Signals.on(page);
  await startSignedIn(page, request, 'nour', 'study123');
  await openModule(page, /Open the Heart module/);
  await page.waitForTimeout(2000); // model load
  signals.ownFrames = true;
  signals.stream(cardFrame(null), 30);
  await tap(page, /AR view off/);
  await expect(page.getByText(/Hold an organ card up/)).toBeVisible();

  /** How much of the 3D layer is organ: everything else in it is transparent. */
  const organPixels = async () => {
    await page.waitForTimeout(700); // the pose eases in
    return page.evaluate(
      () =>
        new Promise<number>((resolve) =>
          requestAnimationFrame(() => {
            const gl = document.querySelector<HTMLCanvasElement>('canvas[data-engine]')!;
            const copy = document.createElement('canvas');
            copy.width = 480;
            copy.height = 270;
            const ctx = copy.getContext('2d', { willReadFrequently: true })!;
            ctx.drawImage(gl, 0, 0, 480, 270);
            const { data } = ctx.getImageData(0, 0, 480, 270);
            let n = 0;
            for (let i = 3; i < data.length; i += 4) if (data[i]! > 40) n++;
            resolve(n);
          }),
        ),
    );
  };

  // No card, no organ.
  expect(await organPixels()).toBe(0);

  signals.stream(cardFrame('heart'), 30);
  await expect(page.getByText(/On your Heart/)).toBeVisible();
  const heart = await organPixels();
  expect(heart).toBeGreaterThan(200);

  // Another card is another organ - the card decides, not the open module.
  signals.stream(cardFrame('brain'), 30);
  await expect(page.getByText(/On your Brain/)).toBeVisible();
  await page.waitForTimeout(1500); // the brain loads
  const brain = await organPixels();
  expect(brain).toBeGreaterThan(200);
  expect(brain).not.toBe(heart);

  // Pinned, the card can be put down...
  await tap(page, /Pin the organ here/);
  signals.stream(cardFrame(null), 30);
  await expect(page.getByText(/Pinned in place/)).toBeVisible();
  const pinned = await organPixels();
  expect(Math.abs(pinned - brain) / brain).toBeLessThan(0.05);

  // ...and it can still be made bigger, then smaller again.
  await tap(page, /Make the organ bigger/);
  await expect(page.getByText(/× life size/)).toBeVisible();
  const bigger = await organPixels();
  expect(bigger).toBeGreaterThan(pinned * 1.3);
  await tap(page, /Make the organ smaller/);
  expect(await organPixels()).toBeLessThan(bigger * 0.8);

  // Let go, and with no card in view there is no organ either.
  await tap(page, /Unpin/);
  expect(await organPixels()).toBe(0);
});
