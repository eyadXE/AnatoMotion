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
 */
export default defineConfig({
  testDir: 'e2e',
  timeout: 60_000,
  // One worker: every test talks to the same vision service and the same
  // accounts, so running them in parallel makes them race over shared state
  // (two tests signing in as the teacher, one overwriting the other's profile).
  workers: 1,
  use: {
    baseURL: 'http://127.0.0.1:5175',
    channel: 'chrome',
    viewport: { width: 1920, height: 1080 },
    launchOptions: { args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] },
  },
  webServer: [
    {
      command: 'uv run anatomotion-vision --no-camera --dev --config config/e2e.yaml',
      cwd: '../backend',
      url: 'http://127.0.0.1:8766/health',
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: 'VITE_DEV_INPUT=1 VITE_VISION_HOST=127.0.0.1:8766 npx vite --port 5175 --strictPort',
      url: 'http://127.0.0.1:5175',
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
});
