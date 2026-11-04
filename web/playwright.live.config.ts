import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests/live', workers: 1, timeout: 90000,
  expect: { timeout: 15000 },
  use: { baseURL: 'http://127.0.0.1:8011', headless: true, channel: process.env.E2E_CHANNEL || undefined,
    trace: 'retain-on-failure' },
  webServer: [
    { command: 'uv run --directory ../backend python -m scripts.e2e_server',
      url: 'http://127.0.0.1:8012/health/ready', timeout: 120000,
      env: { DB_NAME: 'praxis_e2e_test', OBJECT_ROOT: 'var/e2e-objects' }, reuseExistingServer: false },
    { command: 'node tests/e2e/serve.mjs', url: 'http://127.0.0.1:8011',
      env: { E2E_API_ORIGIN: 'http://127.0.0.1:8012' }, reuseExistingServer: false },
  ],
});
