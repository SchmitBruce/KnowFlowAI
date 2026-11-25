// Browser-level smoke test for the P3 flow (upload -> stream -> citations).
//
// Scope is deliberate: the spec stubs `/api/**` with `page.route`, so it runs
// without a backend, an API key or a vector store. It covers what jsdom cannot
// honestly fake - a real browser `fetch` with a `ReadableStream` body, real
// `DOMParser`-backed Markdown sanitising and real layout. A full-stack run
// against uvicorn + Chroma stays tracked in docs/known_issues.md (KF-015/KF-021).
const fs = require('fs');

const { defineConfig, devices } = require('@playwright/test');

const PORT = Number(process.env.E2E_PORT || 3100);
const BASE_URL = `http://127.0.0.1:${PORT}`;

// Which browser to drive.
//
// Preferred order is "whatever this machine already has", because
// `npx playwright install chromium` downloads ~130 MB from a CDN that may be
// blocked or unusably slow (it was here: two attempts made no progress past a
// `__dirlock`). Edge is preinstalled on every Windows 11 machine, so on this
// platform the suite runs with no download and no configuration at all.
//
// `E2E_CHANNEL` still wins when set, so CI can pin a browser; `E2E_CHANNEL=bundled`
// forces Playwright's own Chromium (what a bare `npx playwright install` provides).
const SYSTEM_BROWSERS = [
  {
    channel: 'msedge',
    paths: [
      'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
      'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
      '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
      '/opt/microsoft/msedge/msedge',
    ],
  },
  {
    channel: 'chrome',
    paths: [
      'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
      'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
      '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
      '/usr/bin/google-chrome',
    ],
  },
];

function detectChannel() {
  const requested = process.env.E2E_CHANNEL;
  if (requested === 'bundled' || requested === 'chromium') return undefined;
  if (requested) return requested;
  const found = SYSTEM_BROWSERS.find(({ paths }) => paths.some((file) => fs.existsSync(file)));
  return found && found.channel;
}

const CHANNEL = detectChannel();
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
