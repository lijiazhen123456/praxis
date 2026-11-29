import { connectLocally } from './sessionHelper';
﻿import { expect, test } from '@playwright/test';

// 页面测试使用受控API响应，不读取个人凭据、不写开发库。
// 真实PostgreSQL事务与授权由backend/tests/test_learning_workflow.py验证。
test.beforeEach(async ({ context }) => {
  let initialized = false;
  let projectImported = false;
  let profile = { display_name: '学习者', timezone: 'Asia/Shanghai', background: '',
    direction: 'FDE', weekly_minutes: 600, initialized: false };
  const task = { id: 'task-1', workspace_id: 'space-1', project_id: 'project-1', goal_id: null,
    title: '完成一次计划到验收的演示', description: '', status: 'todo', estimate_minutes: 60,
    remaining_minutes: 60, priority: 2, due_date: null, acceptance: ['保存操作记录'],
    version: 1, created_at: new Date().toISOString(), updated_at: new Date().toISOString() };
  const project = { id: 'project-1', goal_id: null, title: '成长实践台 V0',
    business_problem: '学习资料分散', value_hypothesis: '联结实践证据', acceptance: '无模型可用' };
  await context.route('**/api/**', async (route) => {
    const path = new URL(route.request().url()).pathname;
    const method = route.request().method();
    const json = (body: unknown, status = 200) => route.fulfill({ status, json: body });
    if (path.includes('/daily-summaries/')) return json(null);
    if (path.endsWith('/learning-plans/review-queue')) return json([]);
    if (path.endsWith('/learning-plans')) return json([]);
    if (path.endsWith('/news/article')) return json({ text: '这是完整正文，介绍模型更新的背景与详细方法。' });
    if (path.endsWith('/github-hot')) return json({ status: 'ready', items: [{
      name: 'example/trees', url: 'https://github.com/example/trees', description: 'Tree examples',
      stars: 100, forks: 12, language: 'Python', topics: ['trees'], license: 'MIT',
    }] });
    if (path.endsWith('/ai/discovery-history')) return json(null);
    if (path.endsWith('/ai/chat')) return json({
      id: 'chat-1', status: 'ready', model: 'test-model',
      result: { content: '这是树索引示例。\n\n可以用查询实验比较索引效果。', truncated: false },
    }, 202);
    if (path.endsWith('/news')) return json([
      { key: 'ai', label: 'AI 与模型', source: 'OpenAI', status: 'ready',
        items: [{ title: '模型更新公告', url: 'https://openai.com/news/', published_at: '2026-11-18T00:00:00Z' }] },
      { key: 'engineering', label: '开发工具', source: 'GitHub', status: 'unavailable', items: [] },
    ]);
    if (path.endsWith('/auth/login') || path.endsWith('/auth/register')) return json({ token: 'account-test-token' });
    if (path.endsWith('/me')) return json({ id: 'user-1', display_name: profile.display_name,
      workspaces: [{ id: 'space-1', name: '个人成长空间', role: 'owner' }] });
    if (path.endsWith('/context')) return json({ id: 'space-1', name: '个人成长空间', role: 'owner' });
    if (path.endsWith('/home')) return json({
      week_start: '2026-11-09', timezone: 'Asia/Shanghai',
      confirmed: { budget_minutes: 360, draft: { used_minutes: 240 } },
      next_task: task, open_session: { started_at: '2026-11-09T08:00:00Z' },
      blocked: [{ id: 'task-2', title: '验证扫描件检索' }],
      pending: [{ id: 'task-3', title: '核对 PDF 解析结果' }],
    });
    if (path.endsWith('/setup') || (path.endsWith('/profile') && method === 'PUT')) {
      const data = route.request().postDataJSON();
      initialized = true;
      profile = { ...profile, ...data, weekly_minutes: Number(data.weekly_hours) * 60, initialized };
      return json(profile);
    }
    if (path.endsWith('/profile')) return json(profile);
    if (['/dependencies', '/sessions', '/evidence', '/acceptances'].some((suffix) => path.endsWith(suffix))) return json([]);
    if (path.endsWith('/goals')) return json({ items: [], total: 0, page: 1, page_size: 100 });
    if (path.endsWith('/projects/import-system')) { projectImported = true; return json(project); }
    if (path.endsWith('/projects')) return json(projectImported ? [project] : []);
    if (path.endsWith('/projects/project-1')) return json(project);
    if (path.endsWith('/transitions')) {
      const data = route.request().postDataJSON();
      if (data.expected_version !== task.version) return json({ error: { code: 'TASK_VERSION_CONFLICT',
        message: '任务已被修改，请加载最新版本', fields: [] }, request_id: 'test-conflict' }, 409);
      task.status = data.target_status; task.version += 1;
      return json(task);
    }
    if (path.endsWith('/tasks/task-1')) return json(task);
    if (path.endsWith('/tasks')) {
      const status = new URL(route.request().url()).searchParams.get('status');
      const visible = projectImported && (status ? task.status === status : task.status !== 'archived');
      return json({ items: visible ? [task] : [], total: visible ? 1 : 0, page: 1, page_size: 20 });
    }
    if (path.endsWith('/health/live')) return json({ status: 'ok', service: '测试API', environment: 'test' });
    return json({ error: { message: '测试未定义的接口' } }, 404);
  });
});

async function connect(page: import('@playwright/test').Page, path: string) {
  await connectLocally(page, path);
}

test('账号首页在窄屏支持独立注册和登录', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto('/');
  await expect(page.getByText('健康生活', { exact: true })).toBeVisible();
  await expect(page.getByText('自定义扩展', { exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: '登录 日迹点' })).toBeVisible();
  await expect(page).toHaveTitle('日迹点 · Praxis');
  await expect(page.getByLabel('昵称')).toHaveCount(0);
  await page.getByRole('button', { name: '创建账号' }).click();
  await page.getByLabel('昵称').fill('实践者');
  await page.getByLabel('邮箱').fill('learner@example.test');
  await page.getByLabel('密码', { exact: true }).fill('short');
  await page.getByRole('button', { name: /^注\s*册$/ }).click();
  await expect(page.getByText('请输入至少 12 个字符的密码')).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  await page.getByLabel('密码', { exact: true }).fill('long-test-password');
  const registration = page.waitForRequest('**/auth/register');
  await page.getByRole('button', { name: /^注\s*册$/ }).click();
  expect((await registration).postDataJSON()).toMatchObject({ display_name: '实践者' });
  await expect(page.getByRole('heading', { name: '成长实践台' })).toBeVisible();
  await expect(page.getByRole('link', { name: '模型更新公告' })).toHaveCount(0);
  await page.getByRole('button', { name: '更新热点', exact: true }).click();
  await expect(page.getByRole('link', { name: '模型更新公告' })).toHaveAttribute('href', 'https://openai.com/news/');
  let modelRequests = 0;
  page.on('request', request => {
    if (request.method() === 'POST' && request.url().endsWith('/ai/chat')) modelRequests++;
  });
  await page.route('**/ai/discovery-history', route => route.fulfill({ json: null }));
  await page.getByRole('button', { name: '分析本栏热点' }).click();
  await expect(page.getByRole('textbox', { name: '聊天消息' })).toHaveValue(/自我成长/);
  await page.getByRole('button', { name: '关闭面板' }).click();
  await page.route('**/ai/discovery-history', route => route.fulfill({ json: {
    conversation_id: 'saved-discovery',
    run: { id: 'saved-analysis', status: 'ready', result: { content: '已保存的热点分析' } },
  } }));
  await page.getByRole('button', { name: '分析本栏热点' }).click();
  await expect(page.getByRole('log')).toContainText('已保存的热点分析');
  expect(modelRequests).toBe(0);
  await page.getByRole('button', { name: '关闭面板' }).click();
  await page.getByRole('combobox', { name: '资讯主题' }).focus();
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  await page.getByRole('button', { name: '更新 GitHub 热门项目' }).click();
  await expect(page.getByRole('link', { name: 'example/trees' })).toBeVisible();
  await page.locator('summary').filter({ hasText: '账户' }).click();
  await page.getByRole('button', { name: '断开连接' }).click();
  await page.getByRole('button', { name: '返回登录' }).click();
  await page.getByLabel('邮箱').fill('learner@example.test');
  await page.getByLabel('密码', { exact: true }).fill('long-test-password');
  const login = page.waitForRequest('**/auth/login');
  await page.getByRole('button', { name: /^登\s*录$/ }).click();
  expect((await login).postDataJSON()).not.toHaveProperty('display_name');
  await expect(page.getByRole('heading', { name: '成长实践台' })).toBeVisible();
});

test('热点和 GitHub 回看已收录内容无需再取源', async ({ page }) => {
  let newsCalls = 0, githubCalls = 0;
  await page.route('**/news?*', route => {
    const version = ++newsCalls;
    return route.fulfill({ json: [{ key: 'ai', label: 'AI 与模型', source: 'OpenAI',
      status: 'ready', items: [{ title: `热点档案 ${version}`, url: `https://example.test/news/${version}`,
        published_at: new Date().toISOString() }],
    }] });
  });
  await page.route('**/github-hot?*', route => {
    const version = ++githubCalls;
    return route.fulfill({ json: { status: 'ready', items: [{
      name: `example/archive-${version}`, url: `https://github.com/example/archive-${version}`,
      description: 'Archived repository', stars: 1, forks: 0, language: 'Python', topics: [],
    }] } });
  });
  await connect(page, '/');
  for (const version of [1, 2]) {
    await page.getByRole('button', { name: '更新热点', exact: true }).click();
    await expect(page.getByRole('link', { name: `热点档案 ${version}`, exact: true })).toBeVisible();
    await page.getByRole('button', { name: '更新 GitHub 热门项目' }).click();
    await expect(page.getByRole('link', { name: `example/archive-${version}`, exact: true })).toBeVisible();
  }
  await connect(page, '/');
  await page.getByRole('searchbox', { name: '搜索热点' }).fill('档案 1');
  await expect(page.getByRole('link', { name: '热点档案 1', exact: true })).toBeVisible();
  await expect(page.getByRole('link', { name: '热点档案 2', exact: true })).toBeHidden();
  await page.getByRole('searchbox', { name: '搜索仓库' }).fill('archive-1');
  await expect(page.getByRole('link', { name: 'example/archive-1', exact: true })).toBeVisible();
  await expect(page.getByRole('link', { name: 'example/archive-2', exact: true })).toBeHidden();
  expect([newsCalls, githubCalls]).toEqual([2, 2]);
});

test('成长实践台在窄屏展示周预算和处理入口', async ({ page }) => {
  await page.route('**/learning-plans', route => route.fulfill({ json:
    ['career', 'exam'].map((kind, index) => ({
      id: `today-${kind}`, kind, title: index ? '架构考试' : '数据岗位', status: 'active', sources: [],
      curriculum: { stages: [{ tasks: [
        { title: '回顾基础', minutes: 15 }, { title: index ? '做架构题' : '分析数据样本', minutes: 25 },
      ] }] },
      progress: { done: ['0-0', 'stale-task'] },
    })),
  }));
  await page.setViewportSize({ width: 360, height: 800 });
  await connect(page, '/missions');
  await expect(page).toHaveURL(/\/$/);
  for (const name of ['今日待办', '每日总结', '模块进度', '发现与学习']) {
    await expect(page.getByRole('heading', { name, exact: true })).toBeVisible();
  }
  const today = page.getByRole('region', { name: '今日待办' });
  await expect(today.getByRole('link', { name: /分析数据样本/ })).toHaveAttribute('href', '/career?plan=today-career');
  await expect(today.getByRole('link', { name: /做架构题/ })).toHaveAttribute('href', '/exam?plan=today-exam');
  const progress = page.getByRole('region', { name: '模块进度' });
  await expect(progress.getByText('1 / 2 项完成 · 1 项待办', { exact: true })).toHaveCount(2);
  for (const name of ['岗位成长', '考试备战', '英语学习', '健康生活']) {
    await expect(progress.getByRole('link', { name: new RegExp(name) })).toBeVisible();
  }
  await expect(page.getByRole('heading', { name: '成长实践台' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'example/trees' })).toHaveCount(0);
  await page.getByRole('button', { name: '更新 GitHub 热门项目' }).click();
  await page.getByRole('button', { name: '更新热点', exact: true }).click();
  await expect(page.getByRole('link', { name: 'example/trees' })).toBeVisible();
  await page.getByRole('button', { name: '分析这条消息' }).click();
  await expect(page.getByRole('textbox', { name: '聊天消息' })).toHaveValue(/模型更新公告[\s\S]*这是完整正文/);
  await page.getByRole('button', { name: '关闭面板' }).click();
  await page.screenshot({ path: 'test-results/praxis-today-mobile.png', fullPage: true });
  await page.getByRole('button', { name: '用 AI 分析', exact: true }).click();
  await expect(page.getByRole('textbox', { name: '聊天消息' })).toHaveValue(/example\/trees/);
  await expect(page.getByRole('button', { name: '发送消息' })).toBeDisabled();
  await page.getByRole('checkbox', { name: /同意将对话上下文/ }).check();
  const chatRequest = page.waitForRequest('**/ai/chat');
  await page.getByRole('button', { name: '发送消息' }).click();
  expect((await chatRequest).postDataJSON()).not.toHaveProperty('config');
  await expect(page.getByRole('log')).toContainText('这是树索引示例。');
  await expect(page.getByRole('log').locator(':scope > article[data-role="assistant"] p')).toHaveText([
    '这是树索引示例。', '可以用查询实验比较索引效果。',
  ]);
  await page.getByRole('button', { name: '关闭面板' }).click();
  await expect(page.getByText('已承诺 240 分钟 · 剩余 120 分钟')).toBeVisible();
  await page.getByText('需要处理 · 2 项', { exact: true }).click();
  await expect(page.getByText('已阻塞', { exact: true })).toBeVisible();
  await expect(page.getByText(/存在开放会话/)).toBeVisible();
  await expect(page.getByRole('link', { name: '查看记录' })).toHaveAttribute('href', '/evidence?task_id=task-3');
  const taskLink = page.getByRole('link', { name: /查看项目任务记录/ });
  await expect(taskLink).toHaveAttribute('href', '/evidence?task_id=task-1');
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  const navigation = page.getByRole('navigation', { name: '主导航' });
  await expect(navigation).toBeHidden();
  await page.getByRole('button', { name: '展开菜单' }).click();
  await expect(navigation.getByRole('link', { name: '成长实践台' })).toHaveAttribute('aria-current', 'page');
  await expect(navigation.getByText('练习与笔记', { exact: true })).toBeVisible();
  await expect(navigation.getByRole('link', { name: '初始化与资料' })).toHaveCount(0);
  await expect(navigation.getByRole('link', { name: '计划总览', exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: '收起菜单' }).click();
  await page.getByRole('button', { name: '展开菜单' }).click();
  await navigation.getByRole('link', { name: '个人设置', exact: true }).click();
  await expect(page).toHaveURL(/\/settings$/);
  await expect(navigation).toBeHidden();
  await page.setViewportSize({ width: 1280, height: 800 });
  await expect(navigation.getByRole('link', { name: '个人设置', exact: true })).toHaveAttribute('aria-current', 'page');
  await navigation.getByRole('link', { name: '成长实践台', exact: true }).click();
  await expect(page.getByText('已承诺 240 分钟 · 剩余 120 分钟')).toBeVisible();
  await page.getByRole('button', { name: '搜索页面' }).click();
  await page.getByRole('textbox', { name: '搜索页面', exact: true }).fill('招聘 应聘要求');
  await expect(page.getByRole('link', { name: /招聘岗位与面试/ })).toBeVisible();
  await page.keyboard.press('Escape');
  await page.screenshot({ path: 'test-results/praxis-today-desktop.png' });
});

test('笔记可保存并带入智能问答', async ({ page }) => {
  let records: object[] = [];
  await page.route('**/artifacts', route => route.fulfill({ json: records }));
  await page.route('**/notes', route => {
    const values = route.request().postDataJSON();
    records = [{ id: 'note-1', title: `[${values.kind}] ${values.title}`,
      summary: values.content, created_at: '2026-11-19T00:00:00Z', revision: 1 }];
    return route.fulfill({ status: 201, json: records[0] });
  });
  await connect(page, '/evidence');
  await page.getByRole('textbox', { name: '标题', exact: true }).fill('项目实践');
  await page.getByRole('textbox', { name: '正文' }).fill('先澄清数据权限和验收边界。');
  await page.getByRole('button', { name: '保存记录' }).click();
  await expect(page.getByText('记录已保存')).toBeVisible();
  await page.getByRole('link', { name: '带入智能问答' }).click();
  await expect(page.getByRole('textbox', { name: '聊天消息' })).toHaveValue(/先澄清数据权限和验收边界/);
});

test('主导航页面在桌面和手机宽度下无横向溢出', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await connect(page, '/');
  const nav = page.getByRole('navigation', { name: '主导航' });
  const paths = ['/', '/womens-health', '/module-builder', '/exam', '/career', '/travel', '/practice', '/evidence',
    '/assistant', '/knowledge', '/recruitment', '/settings'];
  for (const path of paths) {
    await page.setViewportSize({ width: 1440, height: 900 });
    if (path !== '/') {
      await nav.locator(`a[href="${path}"]`).click();
      await expect(page).toHaveURL(new RegExp(`${path}$`));
    }
    await expect(page.locator('main .loop-header h1').first()).toBeVisible();
    for (const width of [1440, 390]) {
      await page.setViewportSize({ width, height: 900 });
      await expect.poll(() => page.evaluate(() =>
        document.documentElement.scrollWidth - window.innerWidth
      ), { message: `${path} at ${width}px` }).toBeLessThanOrEqual(1);
    }
  }
});

test('初始化可保存，刷新后显示个人设置', async ({ page }) => {
  await connect(page, '/setup');
  const fields = page.locator('.profile-settings-fields').first();
  await page.setViewportSize({ width: 1440, height: 900 });
  await expect(fields).toHaveCSS('grid-template-columns', /^[\d.]+px [\d.]+px$/);
  await page.setViewportSize({ width: 390, height: 850 });
  await expect(fields).toHaveCSS('grid-template-columns', /^[\d.]+px$/);
  await page.getByLabel('昵称', { exact: true }).fill('实践者');
  await page.getByLabel('首个目标', { exact: true }).fill('完成成长实践台');
  await page.getByRole('button', { name: '保存并完成初始化' }).click();
  await expect(page.getByText('设置已保存', { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByLabel('昵称', { exact: true })).toHaveValue('实践者');
  await expect(page.getByRole('button', { name: '保存设置' })).toBeVisible();
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.getByRole('navigation', { name: '主导航' }).getByRole('link', { name: '个人设置' }).click();
  await page.getByRole('button', { name: '账户与凭据', exact: true }).click();
  await expect(page.getByRole('heading', { name: '个人资料', exact: true })).toBeVisible();
  await expect(page.getByLabel('首个目标', { exact: true })).toHaveCount(0);
  await expect(page.locator('main h1')).toHaveCount(1);
  await expect(page.getByLabel('昵称', { exact: true })).toHaveValue('实践者');
});

test('同一标签页恢复登录，接口拒绝后清除失效会话', async ({ page }) => {
  await connect(page, '/');
  await page.reload();
  await expect(page.getByRole('navigation', { name: '主导航' })).toBeVisible();
  await page.route('**/api/v1/profile', route => route.fulfill({ status: 401, json: {} }));
  await page.goto('/setup');
  await expect(page.getByText('当前登录已失效，请重新进入。')).toBeVisible();
  expect(await page.evaluate(() => sessionStorage.getItem('praxis.tab-session'))).toBeNull();
});

test('旧项目和旧任务链接进入现有工作区', async ({ page }) => {
  await connect(page, '/projects');
  await expect(page).toHaveURL(/\/career$/);
  await expect(page.getByRole('heading', { name: '岗位成长', exact: true })).toBeVisible();
  await connect(page, '/tasks?status=archived');
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole('heading', { name: '今日待办' })).toBeVisible();
});

test('聊天通过带鉴权的 SSE 更新结果', async ({ page }) => {
  const queued = { id: 'stream-1', status: 'queued', model: 'test-model', result: null };
  await page.route('**/ai/chat', route => route.fulfill({ status: 202, json: queued }));
  await page.route('**/ai/chat/stream-1', route => route.fulfill({ json: queued }));
  await page.route('**/ai/chat/stream-1/events', async route => {
    expect(route.request().headers().authorization).toContain('Bearer');
    const partial = { ...queued, status: 'running', result: { content: '流式', truncated: false } };
    const ready = { ...partial, status: 'ready', result: { content: '流式回答完成', truncated: false } };
    await route.fulfill({ contentType: 'text/event-stream',
      body: `event: run\ndata: ${JSON.stringify(partial)}\n\nevent: run\ndata: ${JSON.stringify(ready)}\n\n` });
  });
  await connect(page, '/');
  await page.getByRole('button', { name: '更新 GitHub 热门项目' }).click();
  await page.getByRole('button', { name: '用 AI 分析', exact: true }).click();
  await page.getByRole('checkbox', { name: /同意将对话上下文/ }).check();
  await page.getByRole('button', { name: '发送消息' }).click();
  await expect(page.getByRole('log')).toContainText('流式回答完成');
});

test('聊天可停止并发送下一条，保留已生成文字', async ({ page }) => {
  const partial = { id: 'stop-1', status: 'running', model: 'test', result: { content: '已生成的片段', truncated: false } };
  let calls = 0;
  await page.route('**/ai/chat', route => {
    if (++calls === 1) return route.fulfill({ json: partial, status: 202 });
    expect(route.request().postDataJSON().messages.at(-1).content).toBe('换个角度');
    return route.fulfill({ json: { ...partial, id: 'next-1', status: 'ready', result: { content: '第二条回复' } }, status: 202 });
  });
  await page.route('**/ai/chat/stop-1', route => route.fulfill({ json: partial }));
  await page.route('**/ai/chat/stop-1/events', route => route.fulfill({ contentType: 'text/event-stream', body: '' }));
  await page.route('**/ai/chat/stop-1/cancel', route => route.fulfill({ json: { ...partial, status: 'cancelled' } }));
  await connect(page, '/assistant');
  const input = page.getByRole('textbox', { name: '聊天消息' });
  await input.fill('先简单介绍');
  await page.getByRole('button', { name: '发送消息', exact: true }).click();
  await expect(page.getByRole('button', { name: '停止生成' })).toBeEnabled();
  await input.fill('换个角度');
  await page.getByRole('button', { name: '停止并发送' }).click();
  await expect(page.getByRole('log')).toContainText('第二条回复');
  await expect(page.getByRole('log')).toContainText('已生成的片段');
});

test('AI 群聊按所选模型顺序共享上一位的回复', async ({ page }) => {
  const submissions: { model_profile_id: string; messages: { content: string }[] }[] = [];
  await page.route('**/ai/model-config', route => route.fulfill({ json: { profiles: [
    { id: 'deepseek', model: 'DeepSeek Chat' }, { id: 'qwen', model: 'Qwen Chat' },
    { id: 'chatgpt', model: 'ChatGPT' },
  ] } }));
  await page.route('**/ai/chat', route => {
    const body = route.request().postDataJSON();
    submissions.push(body);
    return route.fulfill({ status: 202, json: { id: body.model_profile_id, status: 'ready',
      result: { content: `来自 ${body.model_profile_id} 的观点` } } });
  });
  await connect(page, '/assistant');
  await page.getByRole('button', { name: 'AI 群聊', exact: true }).click();
  for (const name of ['DeepSeek Chat', 'Qwen Chat', 'ChatGPT']) {
    await page.getByRole('checkbox', { name, exact: true }).check();
  }
  const composer = page.getByRole('textbox', { name: '发到群里' });
  await page.getByRole('button', { name: '帮我比较两种学习路线' }).click();
  await expect(composer).toHaveValue('帮我比较两种学习路线');
  await page.getByLabel('讨论方式').selectOption('brief');
  await composer.fill('如何学习数据库？');
  const send = page.getByRole('button', { name: '发送', exact: true });
  await expect(send).toBeDisabled();
  await page.getByRole('checkbox', { name: /同意将近期群聊/ }).check();
  await composer.press('Enter');
  await expect(page.getByRole('log')).toContainText('来自 chatgpt 的观点');
  expect(submissions.map(item => item.model_profile_id)).toEqual(['deepseek', 'qwen', 'chatgpt']);
  expect(submissions[0].messages[0].content).toContain('约 100 字');
  expect(submissions[1].messages[0].content).toContain('来自 deepseek 的观点');
  expect(submissions[2].messages[0].content).toContain('来自 qwen 的观点');
  expect(submissions[2].messages[0].content).toContain('如何学习数据库？');

  const activeRun = { id: 'group-stop', status: 'running', result: { content: '群聊片段' } };
  await page.route('**/ai/chat', route => {
    submissions.push(route.request().postDataJSON());
    return route.fulfill({ json: activeRun, status: 202 });
  });
  await page.route('**/ai/chat/group-stop', route => route.fulfill({ json: activeRun }));
  await page.route('**/ai/chat/group-stop/cancel', route => route.fulfill({ json: { ...activeRun, status: 'cancelled' } }));
  await composer.fill('请再补一个例子');
  await composer.press('Enter');
  await expect(page.getByRole('button', { name: '停止生成' })).toBeEnabled();
  await composer.fill('保留这条草稿');
  await page.getByRole('button', { name: '停止生成' }).click();
  await expect(page.getByRole('log')).toContainText('群聊片段');
  await expect(composer).toHaveValue('保留这条草稿');
  expect(submissions.map(item => item.model_profile_id)).toEqual(['deepseek', 'qwen', 'chatgpt', 'deepseek']);

});

test('个人设置用供应商预设保存 API Key，并测试指定模型', async ({ page }) => {
  const profiles: { id: string; model: string; base_url: string }[] = [];
  let tested = '';
  await page.route('**/ai/model-config', async route => {
    if (route.request().method() === 'GET') return route.fulfill({ json: { active: null, profiles } });
    const body = route.request().postDataJSON();
    expect(body).toMatchObject({ model: 'deepseek-v4-flash', base_url: 'https://api.deepseek.com', api_key: 'fixture-api-key', activate: false });
    expect(body).not.toHaveProperty('preset');
    profiles.push({ id: 'ds-fixture', model: body.model, base_url: body.base_url });
    return route.fulfill({ json: { saved: true } });
  });
  await page.route('**/ai/model-config/test?*', route => {
    tested = new URL(route.request().url()).searchParams.get('profile_id') || '';
    return route.fulfill({ json: { status: 'ready' } });
  });
  await connect(page, '/settings');
  await page.getByRole('button', { name: '模型设置', exact: true }).click();
  await page.getByRole('combobox', { name: '供应商' }).click();
  await page.getByText('DeepSeek', { exact: true }).click();
  await page.getByLabel('API Key', { exact: true }).fill('fixture-api-key');
  await page.getByRole('button', { name: '保存模型' }).click();
  await page.getByRole('button', { name: '测试连接', exact: true }).click();
  await expect(page.getByText('deepseek-v4-flash 连接成功')).toBeVisible();
  expect(tested).toBe('ds-fixture');
  await page.getByRole('link', { name: '智能问答', exact: true }).click();
  await page.getByRole('button', { name: 'AI 群聊', exact: true }).click();
  await expect(page.getByRole('checkbox', { name: 'deepseek-v4-flash', exact: true })).toBeVisible();
});

test('DK 词库按用途和原书页学习并手动更新词卡', async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window.speechSynthesis, 'speak', { value: (utterance: SpeechSynthesisUtterance) => {
      document.documentElement.dataset.dkSpeech = utterance.lang + ':' + utterance.text;
    } });
  });
  await page.route('**/dk-vocabulary/import', route => route.fulfill({ json: {
    words: ['boarding pass', 'airport', 'allergy'], entries: [{ word: 'boarding pass', pages: [52], categories: ['Air travel'] }, { word: 'airport', pages: [51] }, { word: 'allergy', pages: [53] }],
  } }));
  let cursor: unknown = null;
  await page.route('**/travel/dk-progress', route => {
    if (route.request().method() === 'PUT') cursor = route.request().postDataJSON();
    return route.fulfill({ json: cursor });
  });
  await page.route('**/travel/study-ai', route => route.fulfill({ status: 202, json: {
    id: 'dk-test', status: 'ready', result: { content: JSON.stringify({
      chinese: '登机牌', definition: 'A document that lets you board a flight.', ipa: '/ˈbɔrdɪŋ pæs/',
      dialogue: 'A: Please have your boarding pass ready.\nB: Here it is.', scene: '登机口', translation: '请准备好登机牌。',
    }) },
  } }));
  await connect(page, '/travel');
  await page.getByRole('tab', { name: '记忆卡' }).click();
  const library = page.getByRole('region', { name: 'DK 英语词库' });
  const card = library.getByRole('region', { name: '当前词卡' });
  await expect(library.getByRole('heading', { name: /DK 英语词库 · (62|9,274)/ })).toBeVisible();
  await expect(library.locator('.dk-card-grid')).toHaveCount(0);
  await library.getByText('导入词库与原声', { exact: true }).click();
  await library.getByLabel(/^导入 DK 词库/).setInputFiles({
    name: 'dk.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4'),
  });
  const categories = library.getByLabel('选择分类');
  for (const category of ['餐饮与食材', '健康与应急']) {
    await categories.selectOption({ value: category });
    await expect(card.getByRole('heading', { name: 'allergy', exact: true })).toBeVisible();
  }
  await categories.selectOption('Air travel');
  await expect(card.getByRole('heading', { name: 'boarding pass' })).toBeVisible();
  await categories.selectOption('原书第 52 页');
  await expect(card.getByRole('heading', { name: 'boarding pass' })).toBeVisible();
  await page.route('**/travel/study-ai/history', route => route.fulfill({ json: null }));
  const sent = page.waitForRequest('**/travel/study-ai', { timeout: 10_000 });
  await card.getByRole('button', { name: 'AI 解析单词', exact: true }).click();
  expect((await sent).postDataJSON()).toMatchObject({ refresh: false });
  await expect(card.getByRole('button', { name: '更新单词解析' })).toBeEnabled();
  const refresh = page.waitForRequest('**/travel/study-ai');
  await card.getByRole('button', { name: '更新单词解析' }).click();
  expect((await refresh).postDataJSON()).toMatchObject({ refresh: true });
  await expect(card.getByText('/ˈbɔrdɪŋ pæs/', { exact: true })).toBeVisible();
  await card.getByRole('button', { name: '回忆后翻面' }).click();
  await expect(card.getByText('登机牌', { exact: true })).toBeVisible();
  await card.getByRole('button', { name: '听场景对话' }).click();
  await expect(page.locator('html')).toHaveAttribute('data-dk-speech', 'en-US:Please have your boarding pass ready.\nHere it is.');
  await expect(card.getByRole('button', { name: '跟读录音' })).toBeVisible();
  await card.getByRole('button', { name: '很熟练' }).click();
  await expect(library.getByText(/很熟练 1 \/ 3/)).toBeVisible();
  await page.getByRole('tab', { name: '复盘' }).click();
  await page.getByRole('tab', { name: '记忆卡' }).click();
  await expect(library.getByText(/很熟练 1 \/ 3/)).toBeVisible();
  await expect(library.getByLabel('选择分类')).toHaveValue('原书第 52 页');
  expect(cursor).toMatchObject({ word: 'boarding pass', category: '原书第 52 页' });
});

test('英语周刊按栏目和来源日期排序', async ({ page }) => {
  await page.route('**/travel/weekly', route => route.fulfill({ json: { status: 'ready', items: [
    { title: '早期节目', url: 'https://example.com/old', published_at: '2026-11-02', category: '节目' },
    { title: '无日期节目', url: 'https://example.com/unknown', published_at: null, category: '节目' },
    { title: '最新节目', url: 'https://example.com/new', published_at: '2026-11-26', category: '节目' },
    { title: '阅读文章', url: 'https://example.com/read', published_at: '2026-11-24', category: '阅读' },
  ] } }));
  let refreshCount = 0;
  page.on('request', request => {
    if (request.method() === 'POST' && request.url().includes('/travel/weekly/refresh')) refreshCount++;
  });
  await connect(page, '/travel');
  await page.getByRole('tab', { name: '英语周刊' }).click();
  const column = page.getByRole('region', { name: '节目', exact: true });
  await expect(column).toBeHidden();
  await page.getByRole('button', { name: '查看历史' }).click();
  await expect(column.getByRole('link')).toHaveText(['最新节目', '早期节目', '无日期节目']);
  await page.getByLabel('发布日期').selectOption('oldest');
  await expect(column.getByRole('link')).toHaveText(['早期节目', '最新节目', '无日期节目']);
  await page.getByRole('combobox', { name: /^栏目/ }).selectOption('阅读');
  await expect(column).toHaveCount(0);
  await expect(page.getByRole('link', { name: '阅读文章' })).toBeVisible();
  await page.getByRole('button', { name: '收起历史' }).click();
  await expect(page.getByLabel('发布日期')).toBeHidden();
  await page.getByRole('button', { name: '查看历史' }).click();
  await expect(page.getByLabel('发布日期')).toHaveValue('oldest');
  expect(refreshCount).toBe(0);
});


test('周刊 200 期分页并保留收听位置和已读状态', async ({ page }) => {
  const items = Array.from({ length: 200 }, (_, index) => ({
    title: `节目 ${index + 1}`,
    url: `https://example.test/episode/${index + 1}`,
    audio_url: `https://example.test/audio/${index + 1}.mp3`,
    published_at: new Date(Date.now() - index * 86400000).toISOString(),
  }));
  await page.route('**/travel/weekly', route => route.fulfill({ json: { status: 'ready', items } }));
  await page.route('https://example.test/audio/**', route => route.abort());
  await connect(page, '/travel');
  await page.getByRole('tab', { name: '英语周刊' }).click();
  const history = page.getByRole('region', { name: '节目历史' });
  await expect(history).toBeHidden();
  await page.getByRole('button', { name: '查看历史' }).click();
  await expect(history.getByRole('link')).toHaveCount(10);
  await expect(history.locator('audio')).toHaveCount(0);
  await history.getByRole('button', { name: '下一页' }).click();
  await expect(history.getByRole('link', { name: '节目 11', exact: true })).toBeVisible();
  await history.getByRole('button', { name: '打开音频' }).first().click();
  await expect(history.locator('audio')).toHaveCount(1);
  await history.locator('audio').evaluate(audio => {
    Object.defineProperty(audio, 'currentTime', { value: 42, writable: true });
    audio.dispatchEvent(new Event('pause'));
  });
  await expect(page.getByRole('button', { name: '继续收听 · 节目 11', exact: true })).toBeVisible();
  await history.getByRole('button', { name: '标为已读' }).first().click();
  await expect(page.getByText('已读 1 / 200 · 未读 199')).toBeVisible();
  await page.getByRole('button', { name: '收起历史' }).click();
  await expect(history.locator('audio')).toHaveCount(0);
  await page.getByRole('button', { name: '继续收听 · 节目 11', exact: true }).click();
  await expect(history.getByLabel('当前节目')).toContainText('节目 11');
  const resumed = await history.locator('audio').evaluate(audio => {
    Object.defineProperty(audio, 'duration', { value: 360 });
    Object.defineProperty(audio, 'currentTime', { value: 0, writable: true });
    audio.dispatchEvent(new Event('loadedmetadata'));
    return (audio as HTMLAudioElement).currentTime;
  });
  expect(resumed).toBe(42);
  await history.getByLabel('时间范围').selectOption('week');
  await expect(history.getByRole('link', { name: '节目 11', exact: true })).toHaveCount(0);
  await history.getByLabel('时间范围').selectOption('all');
  await history.getByLabel('阅读状态').selectOption('read');
  await expect(history.getByRole('link')).toHaveText(['节目 11']);
  await connect(page, '/travel');
  await page.getByRole('tab', { name: '英语周刊' }).click();
  await expect(page.getByText('已读 1 / 200 · 未读 199')).toBeVisible();
  await expect(page.getByRole('button', { name: '继续收听 · 节目 11', exact: true })).toBeVisible();
});

test('学习记录可按关键词和日期筛选并分页', async ({ page }) => {
  await page.route('**/api/v1/workspaces/*/artifacts', route => route.fulfill({
    json: Array.from({ length: 13 }, (_, index) => ({
      id: `note-${index + 1}`,
      title: `[笔记] 记录 ${index + 1}`,
      summary: index === 12 ? '向量检索练习' : '日常练习',
      created_at: new Date(Date.now() - index * 86400000).toISOString(),
      revision: 1,
    })),
  }));
  await connect(page, '/evidence');
  await page.getByRole('button', { name: '下一页', exact: true }).click();
  await expect(page.getByRole('heading', { name: '[笔记] 记录 13', exact: true })).toBeVisible();
  await page.getByRole('searchbox', { name: '搜索学习记录' }).fill('向量检索');
  await expect(page.getByRole('heading', { name: '[笔记] 记录 13', exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: '[笔记] 记录 12', exact: true })).toBeHidden();
  await page.getByLabel('记录日期').selectOption('week');
  await expect(page.getByText('没有符合条件的学习记录。')).toBeVisible();
});

test('每日总结按日期补写和重新打开', async ({ page }) => {
  const records = new Map<string, unknown>();
  await page.route('**/daily-summaries/*', async route => {
    const day = new URL(route.request().url()).pathname.split('/').at(-1)!;
    if (route.request().method() === 'PUT') {
      records.set(day, { ...route.request().postDataJSON(), day,
        created_at: '2026-11-26T07:00:00Z', updated_at: '2026-11-26T07:00:00Z' });
    }
    await route.fulfill({ json: records.get(day) ?? null });
  });
  await connect(page, '/');
  await page.setViewportSize({ width: 390, height: 850 });
  await page.getByLabel('查找日期').fill('2026-11-25');
  await page.getByRole('button', { name: '填写总结' }).click();
  const dialog = page.getByRole('dialog', { name: '每日总结 · 2026-11-25' });
  await dialog.getByLabel('岗位学习').fill('练习 SQL 查询');
  await dialog.getByLabel('学习总时长（分钟）').fill('45');
  await dialog.getByLabel('锻炼时长（分钟）').fill('30');
  await dialog.getByLabel('情绪').selectOption('good');
  await dialog.getByRole('button', { name: '保存总结' }).click();
  await expect(dialog).toBeHidden();
  await expect(page.getByText('学习 45 分钟 · 锻炼 30 分钟 · 不错')).toBeVisible();
  await page.getByLabel('查找日期').fill('2026-11-24');
  await expect(page.getByRole('button', { name: '填写总结' })).toBeEnabled();
  await page.getByLabel('查找日期').fill('2026-11-25');
  await page.getByRole('button', { name: '查看或编辑' }).click();
  await expect(dialog.getByLabel('岗位学习')).toHaveValue('练习 SQL 查询');
  await expect(dialog.getByText(/创建于/)).toBeVisible();
});


test('健康生活从选题和资料卡到可导出的小红书草稿', async ({ page }) => {
  const modelRequests: string[] = [];
  page.on('request', request => {
    if (request.method() === 'POST' && request.url().includes('/ai/')) modelRequests.push(request.url());
  });
  await connect(page, '/womens-health');
  await expect(page.getByRole('heading', { name: '健康生活', exact: true })).toBeVisible();
  const editor = page.getByRole('group', { name: '编辑栏目' });
  await editor.getByRole('button', { name: '资料卡', exact: true }).click();
  await page.getByText('产品调研与参考来源', { exact: true }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.getByRole('button', { name: '收为资料卡' }).first().click();
  await page.getByRole('button', { name: '保存资料卡' }).click();
  await editor.getByRole('button', { name: '选题', exact: true }).click();
  await page.getByText('第一批选题灵感', { exact: true }).click();
  await page.getByRole('button', { name: '采用选题' }).first().click();
  await page.getByRole('button', { name: '保存选题' }).click();
  await page.getByRole('button', { name: '写小红书草稿' }).click();
  await page.getByRole('textbox', { name: '正文', exact: true }).fill('这是我的个人观察。');
  await page.getByRole('listbox', { name: '引用资料卡' }).selectOption({ label: 'Clue Encyclopedia' });
  await page.getByRole('button', { name: '保存小红书草稿' }).click();
  await connect(page, '/womens-health');
  await editor.getByRole('button', { name: '小红书草稿', exact: true }).click();
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: '导出 Markdown' }).click();
  const exported = await download;
  expect(exported.suggestedFilename()).toMatch(/\.md$/);
  const markdown = await (await import("node:fs/promises")).readFile(await exported.path(), "utf8");
  expect(markdown).toContain('这是我的个人观察。');
  expect(markdown).toContain('https://helloclue.com/articles');
  expect(modelRequests).toHaveLength(0);
});

test('模块构建器显示服务端轨迹并启用和停用健康助手', async ({ page }) => {
  const id = '82ab9185-6cb3-4c81-8fcf-8eb76f4b7270';
  const at = '2026-11-27T08:00:00Z';
  const spec = { title: '健康助手', summary: '运动记录', sections: [
    { id: 'exercise', title: '运动', description: '记录日期和时长', tool: 'records' },
  ] };
  const result = { spec, checks: [{ criterion: 1, section_id: 'exercise', note: '运行组件支持' }] };
  const run = { id, result, status: 'ready', created_at: at, model: 'test-model', module_id: null,
    criteria: ['按日期记录运动'], trace: [{ at, name: '发布质量门', status: 'accepted' }] };
  let built = false;
  let current: Record<string, unknown> | undefined;
  let entries: Record<string, unknown[]> = {};
  await page.route('**/generated-modules**', async route => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    if (path.endsWith('/builds') && req.method() === 'POST') {
      expect(req.postDataJSON()).toMatchObject({ criteria: run.criteria, allow_external: true });
      built = true;
      return route.fulfill({ json: run });
    }
    if (path.endsWith('/builds')) return route.fulfill({ json: built ? [run] : [] });
    if (path.includes('/builds/')) return route.fulfill({ json: run });
    if (path.includes('/release/')) {
      const { action } = req.postDataJSON();
      current = { id, version: action === 'publish' ? 1 : 2, status: action === 'disable' ? 'disabled' : 'active',
        release: id, releases: { [id]: { spec, published_at: at } }, events: [{ at, action, release: id }] };
      return route.fulfill({ json: current });
    }
    if (path.endsWith('/entries') && req.method() === 'POST') {
      entries = { exercise: [{ ...req.postDataJSON(), id: 'entry' }] };
      return route.fulfill({ json: entries.exercise[0] });
    }
    if (path.endsWith('/entries')) return route.fulfill({ json: entries });
    return route.fulfill({ json: current ? [current] : [] });
  });
  await connect(page, '/missions');
  const nav = page.getByRole('navigation', { name: '主导航' });
  await expect(nav.getByText('系统扩展', { exact: true })).toBeVisible();
  await nav.getByRole('link', { name: '构建知识模块', exact: true }).click();
  await expect(page).toHaveURL(/\/module-builder$/);
  await expect(page.getByRole('heading', { name: '构建知识模块', exact: true })).toBeVisible();
  await page.getByLabel('产品需求').fill('健康助手，用来记录运动');
  await page.getByRole('textbox', { name: /^验收条件/ }).fill(run.criteria[0]);
  await page.getByRole('checkbox', { name: /同意将需求/ }).check();
  await page.getByRole('button', { name: '发送需求并构建' }).click();
  await expect(page.getByRole('list', { name: '构建轨迹' })).toContainText('发布质量门');
  await expect(nav.getByRole('link', { name: '健康助手', exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: '确认启用此模块' }).click();
  await expect(nav.getByRole('link', { name: '健康助手', exact: true })).toBeVisible();
  await page.getByRole('button', { name: '搜索页面', exact: true }).click();
  const search = page.getByRole('dialog', { name: '快速前往' });
  await search.getByLabel('搜索页面').fill('健康助手');
  await expect(search.getByRole('link', { name: /健康助手/ })).toBeVisible();
  await page.keyboard.press('Escape');

  const runtime = page.getByRole('region', { name: '运行中的模块' });
  await runtime.getByLabel('记录日期').fill('2026-11-27');
  await runtime.getByLabel('记录内容').fill('步行');
  await runtime.getByLabel('分钟数（可选）').fill('30');
  await runtime.getByRole('button', { name: '保存记录' }).click();
  await expect(runtime.getByText(/步行.*30 分钟/)).toBeVisible();
  await nav.getByRole('link', { name: '成长实践台', exact: true }).click();
  const today = page.locator('.today-module-grid');
  await expect(today.getByRole('link', { name: /健康生活/ })).toBeVisible();
  await today.getByRole('link', { name: /健康助手/ }).click();
  await expect(page).toHaveURL(new RegExp('/modules/' + id + '$'));
  await expect(page.getByRole('heading', { name: '健康助手', exact: true, level: 1 })).toBeVisible();
  await expect(runtime.getByText(/步行.*30 分钟/)).toBeVisible();
  await page.getByRole('link', { name: '管理模块' }).click();
  await page.getByRole('button', { name: '健康助手 · 已启用' }).click();
  await page.getByRole('button', { name: '停用模块' }).click();
  await expect(runtime).toHaveCount(0);
  await expect(page.getByRole('button', { name: '重新启用' })).toBeVisible();
  await expect(nav.getByRole('link', { name: '健康助手', exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: '重新启用' }).click();
  await expect(nav.getByRole('link', { name: '健康助手', exact: true })).toBeVisible();
});
