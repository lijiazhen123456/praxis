import { expect, test } from '@playwright/test';

test('AI草稿可保存、刷新恢复并确认，已确认草稿不重复创建', async ({ page, context }) => {
  let run: any = null;
  let confirmations = 0;
  await context.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname;
    const method = route.request().method();
    const json = (body: unknown, status = 200) => route.fulfill({ json: body, status });
    if (path.endsWith('/me')) return json({ id: 'user-1', display_name: '学习者',
      workspaces: [{ id: 'space-1', name: '个人成长空间', role: 'owner' }] });
    if (path.endsWith('/context')) return json({ id: 'space-1', name: '个人成长空间', role: 'owner' });
    if (path.endsWith('/goals')) return json({ items: [{ id: 'goal-1', title: '接口实践' }], total: 1 });
    if (path.endsWith('/ai/usage')) return json({ calls: run ? 1 : 0, call_limit: 20,
      tokens_charged_or_reserved: 300, token_limit: 200000, configured: true });
    if (path.endsWith('/ai/goal-breakdown')) {
      const input = route.request().postDataJSON();
      run = { id: 'run-1', status: 'ready', version: 3, input, goal_id: null,
        model: 'test-model', prompt_version: 'goal-breakdown-v2', created_at: new Date().toISOString(),
        usage: { total_tokens: 300 }, elapsed_ms: 100, estimated_cost: null,
        pricing: { currency: 'CNY' }, result: null, confirmation: null, error_message: null,
        draft: { summary: '先编写再验证', tasks: [{ title: '原始任务', estimate_minutes: 30, acceptance: ['返回成功'] }] } };
      return json(run, 202);
    }
    if (path.endsWith('/ai/runs')) return json({ items: run ? [run] : [], total: run ? 1 : 0 });
    if (path.endsWith('/runs/run-1/draft') && method === 'PUT') {
      const data = route.request().postDataJSON();
      expect(data.expected_version).toBe(run.version);
      run = { ...run, version: run.version + 1, goal_id: data.goal_id,
        draft: { ...run.draft, tasks: data.tasks } };
      return json(run);
    }
    if (path.endsWith('/task-drafts/confirm')) {
      const data = route.request().postDataJSON();
      expect(data.run_id).toBe(run.id);
      expect(data.expected_version).toBe(run.version);
      confirmations += 1;
      run = { ...run, status: 'confirmed', version: run.version + 1,
        confirmation: { count: 1, task_ids: ['task-1'] } };
      return json(run.confirmation);
    }
    if (path.endsWith('/runs/run-1')) return json(run);
    return json({ error: { message: '未定义接口' } }, 404);
  });
  async function login() {
    await page.getByPlaceholder('本机访问凭据').fill('test-token');
    await page.getByRole('button', { name: /^进\s*入$/ }).click();
  }
  await page.goto('/ai-breakdown');
  await login();
  await page.getByLabel('学习目标', { exact: true }).fill('学习接口');
  await page.getByLabel('当前基础', { exact: true }).fill('会Python');
  await page.getByRole('checkbox', { name: '同意将本次目标、基础、时间发送给配置的模型服务' }).check();
  await page.getByRole('button', { name: '提交生成（相同输入重试复用原请求）' }).click();
  await expect(page.getByLabel('任务1标题')).toHaveValue('原始任务');
  await page.getByLabel('任务1标题').fill('修改后的任务');
  await page.getByRole('combobox').click();
  await page.getByTitle('接口实践').click();
  await page.getByRole('button', { name: '保存草稿（仅保留勾选任务）' }).click();
  await expect.poll(() => run.draft.tasks[0].title).toBe('修改后的任务');
  await page.reload();
  await login();
  await expect(page.getByLabel('任务1标题')).toHaveValue('修改后的任务');
  await page.getByRole('button', { name: '确认创建', exact: true }).click();
  await expect(page.getByText('已创建 1 条任务', { exact: true })).toBeVisible();
  await page.reload();
  await login();
  await expect(page.getByText('已创建 1 条任务', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: '确认创建', exact: true })).toHaveCount(0);
  expect(confirmations).toBe(1);
});
