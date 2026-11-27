import { expect, test } from '@playwright/test';

for (const workflow of [false, true]) {
test(workflow ? '知识库工作流可恢复断点、展示轨迹并追问' : '自然语言检索后可重排和查看引用回答', async ({ page, context }) => {
  let submitted = 0;
  let resumed = false;
  const source = { chunk_id: 'c1', document_id: 'd1', title: 'Python笔记',
    document_version: 1, locator: { line_start: 1, line_end: 3 }, content: '先练习变量与函数。' };
  await context.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/auth/login') || path.endsWith('/auth/register')) return route.fulfill({ json: { token: 'account-test-token' } });
    const json = (body: unknown, status = 200) => route.fulfill({ json: body, status });
    if (path.endsWith('/me')) return json({ id: 'user-1', display_name: '学习者', workspaces: [{ id: 'space-1', name: '个人空间', role: 'owner' }] });
    if (path.endsWith('/context')) return json({ id: 'space-1', name: '个人空间', role: 'owner' });
    if (path.endsWith('/documents') || path.endsWith('/jobs')) return json([]);
    if (path.endsWith('/search/runs/search-1/ai')) {
      const body = route.request().postDataJSON();
      expect(body.consent_external_processing).toBe(true);
      if (body.mode === 'answer') {
        expect(body.workflow).toBe(workflow);
        expect(body.rerank_id).toBe(workflow ? undefined : 'rank-1');
      }
      return json({ id: body.mode === 'rerank' ? 'rank-1' : 'answer-1', status: 'queued' }, 202);
    }
    if (path.endsWith('/search/ai/rank-1')) return json({ id: 'rank-1', status: 'ready', items: [source] });
    if (path.endsWith('/search/ai/answer-1/resume')) {
      expect(route.request().postDataJSON().consent_external_processing).toBe(true);
      resumed = true;
      return json({ id: 'answer-1', status: 'queued' }, 202);
    }
    const steps = [{ node: 'retrieve', tool: 'document_search', source_numbers: [1] }];
    if (path.endsWith('/search/ai/answer-1') && workflow && !resumed) return json({
      id: 'answer-1', status: 'unknown', resumable: true, workflow_steps: steps,
    });
    if (path.endsWith('/search/ai/answer-1')) return json({
      id: 'answer-1', status: 'ready', claims: [{ text: '可以从变量开始。', quote: source.content, citation: source }],
      ...(workflow ? { workflow_steps: [...steps, { node: 'answer', status: 'passed' }] } : {}),
    });
    if (path.endsWith('/search/runs')) {
      submitted += 1;
      const body = route.request().postDataJSON();
      expect(body.query).toBe(submitted === 1 ? '如何学习Python' : '第二步是什么');
      if (submitted === 2) expect(body.previous_answer_id).toBe('answer-1');
      expect(body.consent_external_processing).toBe(true);
      expect(body.request_id).toBeTruthy();
      return json({ id: `search-${submitted}`, status: 'queued' }, 202);
    }
    if (path.endsWith('/search/runs/search-1')) return json({ id: 'search-1', status: 'ready', usage: { total_tokens: 6 }, retrieval: { items: [{ chunk_id: 'c1', document_id: 'd1', title: 'Python笔记', document_version: 1, locator: { line_start: 1, line_end: 3 }, ranks: { vector: 1 }, content: '先练习变量与函数。' }] } });
    return json({}, 404);
  });
  await page.goto('/knowledge');
  await page.getByRole('button', { name: '使用本机访问凭据' }).click();
  await page.getByPlaceholder('本机访问凭据').fill('test-token');
  await page.getByRole('button', { name: /^进\s*入$/ }).click();
  await page.getByRole('button', { name: '检索与问答', exact: true }).click();
  await page.getByPlaceholder('描述你想查找的内容，返回相关原文片段').fill('如何学习Python');
  const button = page.getByRole('button', { name: '混合检索', exact: true });
  await expect(button).toBeDisabled();
  await page.getByRole('checkbox', { name: '同意将查询文字发送至Embedding供应商，可能产生费用' }).check();
  await button.click();
  await expect(page.getByText('先练习变量与函数。')).toBeVisible();
  expect(submitted).toBe(1);
  const answer = page.getByRole('button', { name: '生成带引用回答' });
  await expect(answer).toBeDisabled();
  await page.getByRole('checkbox', { name: '同意将查询与候选原文发送给聊天模型，可能产生费用' }).check();
  await page.getByRole('button', { name: '模型重排', exact: true }).click();
  await expect(page.getByText('重排 · 已完成')).toBeVisible();
  if (workflow) await page.getByRole('checkbox', { name: '使用工具调用与自检工作流' }).check();
  await answer.click();
  if (workflow) {
    await page.getByRole('button', { name: /从断点恢复/ }).click();
    await page.getByText('工具调用与状态流转').click();
    await expect(page.getByText(/document_search/)).toBeVisible();
  }
  await expect(page.getByText('可以从变量开始。')).toBeVisible();
  await expect(page.getByRole('button', { name: /Python笔记 · v1/ })).toBeVisible();
  await page.getByRole('button', { name: '基于此回答继续追问' }).click();
  await page.getByPlaceholder('描述你想查找的内容，返回相关原文片段').fill('第二步是什么');
  await expect(button).toBeDisabled();
  await page.getByRole('checkbox', { name: '同意将查询文字发送至Embedding供应商，可能产生费用' }).check();
  await button.click();
  await expect.poll(() => submitted).toBe(2);
});
}
