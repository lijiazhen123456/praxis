import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests/e2e',
  fullyParallel: false,
  use: { baseURL: 'http://127.0.0.1:8011', headless: true, trace: 'retain-on-failure',
    channel: process.env.E2E_CHANNEL || undefined },
  webServer: {
    command: 'node tests/e2e/serve.mjs',
    url: 'http://127.0.0.1:8011',
    env: { PORT: '8011', HOST: '127.0.0.1', BROWSER: 'none' },
    reuseExistingServer: false,
    timeout: 120000,
  },
});
