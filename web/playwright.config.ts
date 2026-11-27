import { defineConfig } from '@playwright/test';

const port = process.env.PRAXIS_E2E_PORT || '8011';
const baseURL = `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: './tests/e2e',
  fullyParallel: false,
  timeout: 60000,
  workers: 2,
  use: { baseURL, headless: true, trace: 'retain-on-failure',
    channel: process.env.E2E_CHANNEL || undefined },
  webServer: {
    command: 'node tests/e2e/serve.mjs',
    url: baseURL,
    env: { PORT: port, HOST: '127.0.0.1', BROWSER: 'none' },
    reuseExistingServer: false,
    timeout: 120000,
  },
});
