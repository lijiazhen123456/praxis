import { useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, history } from 'umi';
import axios from 'axios';
import { Alert, Button, Card, Checkbox, Form, Input, InputNumber, Popconfirm, Select, Space,
  Table, Tag, Typography } from 'antd';
import { useSpace } from '@/services/v0';

type Task = { title: string; estimate_minutes: number; acceptance: string[] };
type Result = { summary: string; tasks: Task[] };
type InputValues = { goal: string; background: string; weekly_hours: number; weeks: number; allow_external: boolean };
type Run = {
  id: string; status: string; version: number; input: Omit<InputValues, 'allow_external'>;
  draft: Result | null; result: Result | null; goal_id: string | null;
  confirmation: { count: number; task_ids: string[] } | null;
  model: string; prompt_version: string; prompt_hash: string; created_at: string;
  elapsed_ms: number | null; usage: { total_tokens: number } | null;
  estimated_cost: string | null; pricing: { currency: string };
  charged_tokens: number; error_message: string | null;
};
const labels: Record<string, string> = {
  queued: '排队中', running: '生成中', ready: '待确认', confirmed: '已创建任务',
  failed: '生成失败', unknown: '结果未知', cancelled: '已取消',
};
function errorText(error: unknown) {
  if (axios.isAxiosError(error)) {
    return error.response?.data?.error?.message || error.response?.data?.detail ||
      '网络或等待响应异常。请刷新历史核对，避免重复生成。';
  }
  return '操作失败，请重试。';
}
export default function AIBreakdownPage() {
  const { base } = useSpace();
  return <AIWorkbench key={base} />;
}
function AIWorkbench() {
  const { api, base } = useSpace();
  const cache = useQueryClient();
  const [runId, setRunId] = useState<string | null>(() => new URLSearchParams(window.location.search).get('run'));
  const [page, setPage] = useState(1);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [form] = Form.useForm<InputValues>();
  const weeklyHours = Form.useWatch('weekly_hours', form);
  const weeks = Form.useWatch('weeks', form);
  const budgetMinutes = weeklyHours * 60 * weeks;
  const lock = useRef(false);
  const ticketKey = `ai-generation-ticket:${base}`;
  const runs = useQuery({
    queryKey: ['ai-runs', base, page],
    queryFn: async () => (await api.get(`${base}/ai/runs`, { params: { page, page_size: 10 } })).data,
    refetchInterval: 30000,
  });
  const usage = useQuery({ queryKey: ['ai-usage', base],
    queryFn: async () => (await api.get(`${base}/ai/usage`)).data, refetchInterval: 50000 });
  const detail = useQuery<Run>({
    queryKey: ['ai-run', base, runId], enabled: !!runId,
    queryFn: async () => (await api.get(`${base}/ai/runs/${runId}`)).data,
    refetchInterval: query => ['queued', 'running'].includes(query.state.data?.status || '') ? 1500 : false,
  });
  const goals = useQuery<{ id: string; title: string }[]>({
    queryKey: ['ai-goals', base], queryFn: async () => {
      const items: { id: string; title: string }[] = [];
      let p = 1;
      while (true) {
        const { data } = await api.get(`${base}/goals`, { params: { page: p, page_size: 100, status: 'active' } });
        items.push(...data.items);
        if (items.length >= data.total || !data.items.length) return items;
        p += 1;
      }
    },
  });
  function openRun(id: string) {
    setRunId(id);
    history.replace(`/ai-breakdown?run=${id}`);
  }
  async function generate(values: InputValues, failedRunId?: string) {
    if (lock.current) return;
    lock.current = true; setBusy(true); setError('');
    const storageKey = failedRunId ? `${ticketKey}:retry:${failedRunId}` : ticketKey;
    try {
      const fingerprintBytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(JSON.stringify(values)));
      const fingerprint = Array.from(new Uint8Array(fingerprintBytes), b => b.toString(16).padStart(2, '0')).join('');
      let ticket: { fingerprint: string; id: string } | null = null;
      try { ticket = JSON.parse(sessionStorage.getItem(storageKey) || 'null'); } catch { /* use a new ticket */ }
      if (ticket?.fingerprint !== fingerprint) ticket = { fingerprint, id: crypto.randomUUID() };
      // 只保留请求标识和摘要，不在浏览器存储输入正文或密钥。
      sessionStorage.setItem(storageKey, JSON.stringify(ticket));
      const { data } = await api.post<Run>(`${base}/ai/goal-breakdown`, { ...values, request_id: ticket!.id });
      openRun(data.id);
      await Promise.all([
        cache.invalidateQueries({ queryKey: ['ai-runs', base] }),
        cache.invalidateQueries({ queryKey: ['ai-usage', base] }),
      ]);
    } catch (err) { setError(errorText(err)); }
    finally { lock.current = false; setBusy(false); }
  }
  function retryRun(run: Run) {
    const { goal, background, weekly_hours, weeks = 1 } = run.input;
    return generate({ goal, background, weekly_hours, weeks, allow_external: true }, run.id);
  }
  return <Space direction="vertical" size="large" style={{ width: '100%', maxWidth: 1100 }}>
    <Typography.Title level={2}>AI 任务草稿与生成历史</Typography.Title>
    <Alert type="info" showIcon message="生成在后台执行，刷新后可从历史继续。输入仅在你同意后发送给模型服务。" />
    {usage.data && <Typography.Text>
      今日（UTC）：生成 {usage.data.calls}/{usage.data.call_limit ?? '未配置'} 次；
      Token已用或预留 {usage.data.tokens_charged_or_reserved}/{usage.data.token_limit ?? '未配置'}。
      未知用量保留预留额度，费用按配置单价估算。
      估算费用限额：{usage.data.cost_limit ? `${usage.data.cost_limit} ${usage.data.currency}` : '未启用'}。
    </Typography.Text>}
    {usage.isError && <Alert type="warning" message="调用预算暂时无法加载" />}
    <Card title="生成新草稿">
      <Form<InputValues> form={form} layout="vertical" initialValues={{ weekly_hours: 6, weeks: 1, allow_external: false }} onFinish={values => generate(values)} disabled={busy}>
        <Form.Item name="goal" label="学习目标" rules={[{ required: true, whitespace: true }]}
          extra={budgetMinutes > 0
            ? `本次总预算 ${budgetMinutes} 分钟（每周 ${weeklyHours} 小时 × ${weeks} 周）。请将目标范围控制在这段时间内。`
            : '填写每周可用小时和计划周期后，这里会显示本次总预算。'}>
          <Input.TextArea rows={2} maxLength={1000} placeholder="例如：完成 Umi 路由入门，拆成几个能在本次预算内完成的小任务" />
        </Form.Item>
        <Form.Item name="background" label="当前基础" rules={[{ required: true, whitespace: true }]}>
          <Input.TextArea rows={2} maxLength={2000} />
        </Form.Item>
        <Form.Item name="weekly_hours" label="每周可用小时" rules={[{ required: true, type: 'integer', min: 1, max: 40 }]}>
          <InputNumber min={1} max={40} precision={0} />
        </Form.Item>
        <Form.Item name="weeks" label="本次计划周期（周，以此字段为准）" rules={[{ required: true, type: 'integer', min: 1, max: 12 }]}>
          <InputNumber min={1} max={12} precision={0} />
        </Form.Item>
        <Form.Item name="allow_external" valuePropName="checked" rules={[{
          validator: (_, value) => value ? Promise.resolve() : Promise.reject(new Error('请先同意外发本次输入')),
        }]}><Checkbox>同意将本次目标、基础、时间发送给配置的模型服务</Checkbox></Form.Item>
        <Button type="primary" htmlType="submit" loading={busy}>提交生成（相同输入重试复用原请求）</Button>
        <Button style={{ marginLeft: 8 }} disabled={busy} onClick={() => {
          sessionStorage.removeItem(ticketKey);
          setError('已开始新一轮：下次提交将创建新运行并消耗额度。');
        }}>开始新一轮生成</Button>
      </Form>
    </Card>
    {error && <Alert type="warning" showIcon message={error} />}
    <Card title="生成历史" extra={<Button onClick={() => runs.refetch()}>刷新历史</Button>}>
      {runs.isError ? <Alert type="error" message="历史加载失败，请重试" /> :
        <Table<Run> rowKey="id" loading={runs.isPending} dataSource={runs.data?.items || []}
          pagination={{ current: page, pageSize: 10, total: runs.data?.total || 0, onChange: setPage }}
          columns={[
            { title: '目标', render: (_, run) => String(run.input.goal) },
            { title: '状态', render: (_, run) => <Tag>{labels[run.status]}</Tag> },
            { title: '模型', dataIndex: 'model' },
            { title: '时间', render: (_, run) => new Date(run.created_at).toLocaleString() },
            { title: '操作', render: (_, run) => <Button onClick={() => openRun(run.id)}>查看</Button> },
          ]} />}
    </Card>
    {runId && detail.isPending && <Card loading />}
    {detail.isError && <Alert type="error" message="运行不存在、无权访问或网络异常" action={<Button onClick={() => detail.refetch()}>重试</Button>} />}
    {detail.data && <Card title={`运行状态：${labels[detail.data.status]}`}>
      <Typography.Paragraph>模型：{detail.data.model}；Prompt：{detail.data.prompt_version}；
        耗时：{detail.data.elapsed_ms === null ? '尚无' : `${detail.data.elapsed_ms}ms`}；
        Token：{detail.data.usage?.total_tokens ?? `未知，预留${detail.data.charged_tokens}`}；
        估算费用：{detail.data.estimated_cost === null ? '未配置单价或用量未知' : `${detail.data.estimated_cost} ${detail.data.pricing.currency}`}
      </Typography.Paragraph>
      <Typography.Paragraph>
        原始目标：{String(detail.data.input.goal)}；基础：{String(detail.data.input.background)}；
        每周 {String(detail.data.input.weekly_hours)} 小时，周期 {String(detail.data.input.weeks)} 周。
      </Typography.Paragraph>
      {detail.data.error_message && <Alert type="error" message={detail.data.error_message} />}
      {detail.data.status === 'failed' && <Popconfirm
        title="重试生成？"
        description="将原始输入重新发送给模型服务，新运行会占用生成额度。"
        okText="同意并重试" cancelText="取消" disabled={busy}
        onConfirm={() => detail.data && retryRun(detail.data)}>
        <Button disabled={busy}>重试生成</Button>
      </Popconfirm>}
      {['failed', 'unknown'].includes(detail.data.status) && !detail.data.usage &&
        <ReconcileUsage key={`${detail.data.id}:${detail.data.version}`} run={detail.data}
          onSaved={async () => { await detail.refetch(); await usage.refetch(); }} />}

      {detail.data.status === 'queued' && <Button onClick={async () => {
        try { await api.post(`${base}/ai/runs/${runId}/cancel`); await detail.refetch(); }
        catch (err) { setError(errorText(err)); }
      }}>取消排队</Button>}
      {detail.data.status === 'running' && <Alert type="info" message="Worker正在生成。关闭页面不会取消；超时或中断不会自动重试。" />}
      {detail.data.status === 'confirmed' && <Alert type="success" message={`已创建 ${detail.data.confirmation?.count} 条任务`} description={<Link to="/tasks">查看正式任务</Link>} />}
      {detail.data.draft && <DraftEditor key={`${detail.data.id}:${detail.data.version}`}
        run={detail.data} goals={goals.data || []} goalError={goals.isError}
        onRefresh={async () => { await detail.refetch(); await cache.invalidateQueries(); }} />}
    </Card>}
  </Space>;
}
function DraftEditor({ run, goals, goalError, onRefresh }: {
  run: Run; goals: { id: string; title: string }[]; goalError: boolean; onRefresh: () => Promise<void>;
}) {
  const { api, base } = useSpace();
  const [tasks, setTasks] = useState<Task[]>(run.draft!.tasks);
  const [selected, setSelected] = useState<number[]>(tasks.map((_, i) => i));
  const [goal, setGoal] = useState<string | undefined>(run.goal_id || undefined);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const lock = useRef(false);
  const readOnly = run.status !== 'ready';
  const total = tasks.filter((_, i) => selected.includes(i)).reduce((sum, task) => sum + task.estimate_minutes, 0);
  const budget = Number(run.input.weekly_hours) * 60 * Number(run.input.weeks);
  function edit(index: number, patch: Partial<Task>) {
    setTasks(current => current.map((task, i) => i === index ? { ...task, ...patch } : task));
  }
  async function save(confirm: boolean) {
    if (lock.current) return;
    if (!selected.length || (confirm && !goal)) { setError('请选择任务，确认前必须选择目标。'); return; }
    lock.current = true; setBusy(true); setError('');
    try {
      const chosen = tasks.filter((_, i) => selected.includes(i));
      const { data: saved } = await api.put<Run>(`${base}/ai/runs/${run.id}/draft`, {
        expected_version: run.version, goal_id: goal || null, tasks: chosen,
      });
      if (confirm) {
        await api.post(`${base}/ai/task-drafts/confirm`, {
          request_id: run.id, run_id: run.id, expected_version: saved.version,
          goal_id: goal, tasks: saved.draft!.tasks,
        });
      }
      await onRefresh();
    } catch (err) {
      setError(errorText(err));
      // 不自动覆盖用户输入；通过“重新加载”核对冲突或未知提交结果。
    } finally { lock.current = false; setBusy(false); }
  }
  return <Space direction="vertical" style={{ width: '100%' }}>
    <Typography.Paragraph>{run.draft!.summary}</Typography.Paragraph>
    <Typography.Text>已选任务总耗时 {total} 分钟 / 周期预算 {budget} 分钟。编辑后请保存草稿；未保存修改刷新会丢失。</Typography.Text>
    {goalError && <Alert type="error" message="目标列表加载失败，可稍后刷新页面重试" />}
    <Select style={{ width: '100%' }} value={goal} disabled={readOnly || busy} onChange={setGoal}
      placeholder="选择进行中的归属目标" options={goals.map(g => ({ value: g.id, label: g.title }))} />
    {tasks.map((task, index) => <Card key={index} title={<Checkbox checked={selected.includes(index)}
      disabled={readOnly || busy} onChange={event => setSelected(current => event.target.checked
        ? [...current, index] : current.filter(i => i !== index))}>任务 {index + 1}</Checkbox>}>
      <Space direction="vertical" style={{ width: '100%' }}>
        <Input aria-label={`任务${index + 1}标题`} value={task.title} maxLength={100} disabled={readOnly || busy}
          onChange={event => edit(index, { title: event.target.value })} />
        <InputNumber aria-label={`任务${index + 1}耗时`} value={task.estimate_minutes} min={1} max={2400}
          precision={0} disabled={readOnly || busy} onChange={value => edit(index, { estimate_minutes: value || 0 })} />
        <Input.TextArea aria-label={`任务${index + 1}验收标准`} value={task.acceptance.join('\n')}
          disabled={readOnly || busy} rows={3} onChange={event => edit(index, { acceptance: event.target.value.split('\n') })} />
      </Space>
    </Card>)}
    {error && <Alert type="error" message={error} />}
    {!readOnly && <Space>
      <Button disabled={busy} onClick={() => save(false)}>保存草稿（仅保留勾选任务）</Button>
      <Button type="primary" loading={busy} disabled={!goal || total > budget} onClick={() => save(true)}>确认创建</Button>
      <Button disabled={busy} onClick={onRefresh}>重新加载最新草稿</Button>
    </Space>}
  </Space>;
}

function ReconcileUsage({ run, onSaved }: { run: Run; onSaved: () => Promise<void> }) {
  const { api, base } = useSpace();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  return <Card title="人工核对未知用量">
    <Typography.Paragraph>先到供应商控制台核对，填写实际Token和核对依据。本操作只登记账目，不恢复生成。不要凭猜测填写零用量。</Typography.Paragraph>
    <Form layout="inline" disabled={busy} onFinish={async values => {
      setBusy(true); setError('');
      try {
        await api.post(`${base}/ai/runs/${run.id}/reconcile-usage`, { ...values, expected_version: run.version });
        await onSaved();
      } catch (err) { setError(errorText(err)); }
      finally { setBusy(false); }
    }}>
      <Form.Item name="prompt_tokens" label="输入Token" rules={[{ required: true, type: 'integer', min: 0 }]}><InputNumber min={0} precision={0} /></Form.Item>
      <Form.Item name="completion_tokens" label="输出Token" rules={[{ required: true, type: 'integer', min: 0 }]}><InputNumber min={0} precision={0} /></Form.Item>
      <Form.Item name="note" label="核对依据" rules={[{ required: true, whitespace: true }]}><Input maxLength={500} /></Form.Item>
      <Button htmlType="submit" loading={busy}>登记已核对用量</Button>
    </Form>
    {error && <Alert type="error" message={error} />}
  </Card>;
}
