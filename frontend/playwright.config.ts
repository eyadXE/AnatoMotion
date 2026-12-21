import { defineConfig } from '@playwright/test';

/**
 * End-to-end smoke tests with the dev mouse adapter (SPEC §11).
 *
 * Two servers of its own: a vision service on **port 8766** with its own
 * account data (`config/e2e.yaml`), and the app pointed at it through
 * `VITE_VISION_HOST`. Both matter - an earlier version reused whatever service
 * was already running on 8765, so a test run edited real accounts and deleted
 * real assignments.
 *
 * The service runs with `--no-camera`, so there is no webcam and the dev mouse
 * simulator stands in for the pen and gestures.
 *
 * `E2E_SLOT=1` moves everything to a second set of ports and accounts, so two
 * halves of the suite can run at the same time (`scripts/test-all.sh --e2e`).
 */
const slot = Number(process.env.E2E_SLOT ?? 0);
const visionPort = 8766 + slot;
const appPort = 5175 + slot;
const config = slot === 0 ? 'config/e2e.yaml' : `config/e2e-${slot + 1}.yaml`;

export default defineConfig({
  testDir: 'e2e',
  outputDir: `test-results/slot-${slot}`,
  timeout: 60_000,
  // One worker: every test talks to the same vision service and the same
  // accounts, so running them in parallel makes them race over shared state
  // (two tests signing in as the teacher, one overwriting the other's profile).
  workers: 1,
  use: {
    baseURL: `http://127.0.0.1:${appPort}`,
    channel: 'chrome',
    viewport: { width: 1920, height: 1080 },
    launchOptions: { args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] },
  },
  webServer: [
    {
      command: `uv run anatomotion-vision --no-camera --dev --config ${config}`,
      cwd: '../backend',
      url: `http://127.0.0.1:${visionPort}/health`,
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: `VITE_DEV_INPUT=1 VITE_VISION_HOST=127.0.0.1:${visionPort} npx vite --port ${appPort} --strictPort`,
      url: `http://127.0.0.1:${appPort}`,
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
});
