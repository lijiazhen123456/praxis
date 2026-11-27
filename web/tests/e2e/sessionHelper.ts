import { expect, type Page } from '@playwright/test';

/**
 * 账号登录：页面只保留邮箱 + 密码两种入口，本机凭据模式已下线。
 * 各 spec 的 mock 需要放行 /auth/login 与 /auth/register（返回 { token }）。
 */
export async function connectLocally(
  page: Page,
  path: string,
  email = 'e2e@example.test',
  password = 'e2e-test-password',
) {
  await page.goto(path);
  const saved = await page.evaluate(() => sessionStorage.getItem('praxis.tab-session') !== null);
  if (!saved) {
    await page.getByLabel('邮箱').fill(email);
    await page.getByLabel('密码', { exact: true }).fill(password);
    await page.getByRole('button', { name: /^登\s*录$/ }).click();
  }
  await expect(page.getByRole('banner')).toBeVisible();
}
