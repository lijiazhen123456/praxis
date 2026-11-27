import { expect, test } from '@playwright/test';

test('旧 AI 任务拆解入口进入智能问答', async ({ page, context }) => {
  let run: any = null;
  let confirmations = 0;
  await context.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/auth/login') || path.endsWith('/auth/register')) return route.fulfill({ json: { token: 'account-test-token' } });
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
    await page.getByLabel('邮箱').fill('e2e@example.test');
    await page.getByLabel('密码', { exact: true }).fill('e2e-test-password');
    await page.getByRole('button', { name: /^登\s*录$/ }).click();
  }
  await page.goto('/ai-breakdown');
  await login();
  await expect(page).toHaveURL(/\/assistant$/);
  await expect(page.getByRole('heading', { name: '智能问答', exact: true })).toBeVisible();
});
