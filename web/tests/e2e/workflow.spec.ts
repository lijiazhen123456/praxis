import { expect, test } from '@playwright/test';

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
    if (path.endsWith('/me')) return json({ id: 'user-1', display_name: profile.display_name,
      workspaces: [{ id: 'space-1', name: '个人成长空间', role: 'owner' }] });
    if (path.endsWith('/context')) return json({ id: 'space-1', name: '个人成长空间', role: 'owner' });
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
  await page.goto(path);
  await page.getByPlaceholder('本机访问凭据').fill('ui-test-token');
  await page.getByRole('button', { name: /^进\s*入$/ }).click();
  await expect(page.getByText('成长实践台 · 个人成长空间')).toBeVisible();
}

test('初始化可保存，刷新后显示个人设置', async ({ page }) => {
  await connect(page, '/setup');
  await page.getByLabel('昵称', { exact: true }).fill('实践者');
  await page.getByLabel('首个目标', { exact: true }).fill('完成成长实践台');
  await page.getByRole('button', { name: '保存并完成初始化' }).click();
  await expect(page.getByText('保存成功', { exact: true })).toBeVisible();
  await page.reload();
  await page.getByPlaceholder('本机访问凭据').fill('ui-test-token');
  await page.getByRole('button', { name: /^进\s*入$/ }).click();
  await expect(page.getByLabel('昵称', { exact: true })).toHaveValue('实践者');
  await expect(page.getByRole('button', { name: '保存设置' })).toBeVisible();
});

test('项目任务导航、开始和归档筛选', async ({ page }) => {
  await connect(page, '/projects');
  await page.getByRole('button', { name: '导入成长实践台项目' }).click();
  await page.getByRole('link', { name: '项目任务' }).click();
  await expect(page).toHaveURL(/project_id=project-1/);
  await page.getByRole('button', { name: '查看详情' }).click();
  await page.getByRole('button', { name: '开始任务', exact: true }).click();
  await expect(page.getByRole('button', { name: '标记阻塞' })).toBeVisible();
  await page.getByPlaceholder('操作原因，阻塞和归档时必填').fill('范围调整');
  await page.getByRole('button', { name: /^归\s*档$/ }).click();
  await expect(page.getByRole('button', { name: /^归\s*档$/ })).toHaveCount(0);
  await page.keyboard.press('Escape');
  await expect(page.getByText('暂无任务，点击右上角创建')).toBeVisible();
  // 完整刷新会清除内存凭据，因此需要重新连接。
  await connect(page, '/tasks?status=archived');
  await expect(page.getByText('完成一次计划到验收的演示')).toBeVisible();
});

test('两个页面保留旧版本，冲突后需主动刷新', async ({ page, context }) => {
  await connect(page, '/projects');
  await page.getByRole('button', { name: '导入成长实践台项目' }).click();
  await page.getByRole('link', { name: '项目任务' }).click();
  await page.getByRole('button', { name: '查看详情' }).click();
  const other = await context.newPage();
  await connect(other, '/tasks');
  await other.getByRole('button', { name: '查看详情' }).click();
  await page.getByRole('button', { name: '开始任务', exact: true }).click();
  await other.getByRole('button', { name: '开始任务', exact: true }).click();
  await expect(other.getByRole('button', { name: '加载最新版本' })).toBeVisible();
  await expect(other.getByRole('button', { name: /开始任务$/ })).toBeDisabled();
  await other.getByRole('button', { name: '加载最新版本' }).click();
  await expect(other.getByRole('button', { name: '标记阻塞' })).toBeVisible();
});
