// Browser-level smoke test for the P3 flow (upload -> stream -> citations).
//
// Scope is deliberate: the spec stubs `/api/**` with `page.route`, so it runs
// without a backend, an API key or a vector store. It covers what jsdom cannot
// honestly fake - a real browser `fetch` with a `ReadableStream` body, real
// `DOMParser`-backed Markdown sanitising and real layout. A full-stack run
// against uvicorn + Chroma stays tracked in docs/known_issues.md (KF-013/KF-015).
const { defineConfig, devices } = require('@playwright/test');

const PORT = Number(process.env.E2E_PORT || 3100);
const BASE_URL = `http://127.0.0.1:${PORT}`;

// `npx playwright install chromium` is the default. On a machine where that
// download is blocked or unusably slow, `E2E_CHANNEL=chrome` (or `msedge`) runs
// the same suite on an already installed browser.
const CHANNEL = process.env.E2E_CHANNEL;
const browserUse = CHANNEL
  ? { ...devices['Desktop Chrome'], channel: CHANNEL }
  : { ...devices['Desktop Chrome'] };

module.exports = defineConfig({
  testDir: './tests/e2e',
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  reporter: [['list']],
  use: {
    baseURL: BASE_URL,
    // Traces also write screencast/network chunks that Playwright only clears on
    // the next run; they are opt-in so repeated runs stay cheap and the output
    // directory stays small.
    trace: process.env.E2E_TRACE === '1' ? 'retain-on-failure' : 'off',
    video: 'off',
  },
  projects: [{ name: CHANNEL || 'chromium', use: browserUse }],
  webServer: {
    command: 'npm run start',
    url: BASE_URL,
    reuseExistingServer: !process.env.CI,
    timeout: 180_000,
    env: {
      PORT: String(PORT),
      HOST: '127.0.0.1',
      BROWSER: 'none',
      // Keeps react-scripts from blocking on an interactive prompt.
      CI: 'true',
    },
  },
});
