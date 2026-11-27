import { expect, test, type Page } from '@playwright/test';

async function login(page: Page) {
  // 本机凭据入口已下线，改为真实注册一个临时账号（独立 e2e 库，跑完不影响个人空间）
  const email = `v0-e2e-${Date.now()}@example.test`;
  await page.getByRole('button', { name: '创建账号' }).click();
  await page.getByLabel('昵称', { exact: true }).fill('V0实践者');
  await page.getByLabel('邮箱').fill(email);
  await page.getByLabel('密码', { exact: true }).fill('v0-e2e-long-password');
  await page.getByRole('button', { name: /^注\s*册$/ }).click();
}

test('真实服务：登录初始化、保存每日总结、导入和检索资料', async ({ page }) => {
  await page.goto('/setup');
  await login(page);
  await page.getByLabel('昵称', { exact: true }).fill('V0实践者');
  await page.getByLabel('首个目标', { exact: true }).fill('完成一次真实闭环');
  await page.getByRole('button', { name: '保存并完成初始化' }).click();
  await expect(page.getByRole('heading', { name: '个人资料', exact: true })).toBeVisible();
  await expect(page.getByLabel('昵称', { exact: true })).toHaveValue('V0实践者');

  const nav = page.getByRole('navigation', { name: '主导航' });
  await nav.getByRole('link', { name: '成长实践台', exact: true }).click();
  await page.getByRole('button', { name: '填写总结' }).click();
  await page.getByLabel('岗位学习', { exact: true }).fill('练习了容量估算。');
  await page.getByLabel('学习总时长（分钟）').fill('35');
  await page.getByRole('button', { name: '保存总结' }).click();
  await expect(page.getByText('学习 35 分钟', { exact: true })).toBeVisible();
  await page.reload();
  await page.getByRole('button', { name: '查看或编辑' }).click();
  await expect(page.getByRole('textbox', { name: '岗位学习', exact: true })).toHaveValue('练习了容量估算。');
  await page.getByRole('button', { name: '取消', exact: true }).click();

  await nav.getByRole('link', { name: '知识库', exact: true }).click();
  const chooser = page.waitForEvent('filechooser');
  await page.getByRole('button', { name: '选择资料' }).click();
  await (await chooser).setFiles({
    name: '容量规则.md',
    mimeType: 'text/markdown',
    buffer: Buffer.from('# 预算\n每周容量预留后可承诺480分钟。'),
  });
  await page.getByRole('button', { name: /^上\s*传$/ }).click();
  const document = page.getByRole('row').filter({ hasText: '容量规则.md' });
  await expect(document.getByRole('cell', { name: '可检索', exact: true })).toBeVisible();
  await document.getByRole('button', { name: /^版\s*本$/ }).click();
  const versions = page.getByRole('dialog', { name: /原文版本/ });
  await expect(versions.getByText('当前版本', { exact: true })).toBeVisible();
  const replacement = page.waitForEvent('filechooser');
  await versions.getByRole('button', { name: '选择更新文件' }).click();
  await (await replacement).setFiles({
    name: '容量规则更新.md',
    mimeType: 'text/markdown',
    buffer: Buffer.from('# 更新后的预算\n每周容量预留后可承诺360分钟。'),
  });
  await versions.getByRole('button', { name: '上传新版本' }).click();
  await expect(versions.getByText('v2 · 容量规则更新.md')).toBeVisible();
  await expect(versions.getByText('历史版本', { exact: true })).toBeVisible();
  await versions.getByRole('button', { name: 'Close' }).click();
  await page.getByRole('button', { name: '检索与问答' }).click();
  await page.getByPlaceholder('输入关键词').fill('360');
  await page.getByRole('button', { name: /^检\s*索$/ }).click();
  await expect(page.getByText(/每周容量预留后可承诺360分钟/)).toBeVisible();
});
