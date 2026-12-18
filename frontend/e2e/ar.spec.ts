import { expect, test } from '@playwright/test';
import { giveModule, openModule, resetModules, startSignedIn, tap } from './helpers';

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

  await page.keyboard.press('Backspace'); // swipe right = back to the module list
  await expect(page.getByRole('heading', { name: 'My modules' })).toBeVisible();
  // The ArUco sweep and the second video stream are real work: they must stop.
  expect(sent[sent.length - 1]).toContain('"ar":false');
});
