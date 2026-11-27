import { useRef, useState } from 'react';
import { Alert, Button, Card, Checkbox, Form, Input, List, Popconfirm, Select, Space, Tag, Typography } from 'antd';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useLocation } from 'umi';
import { useSpace } from '@/services/v0';
import { describeError } from '@/services/workbench';

const modes = {
  plan: '周计划建议', review: '周复盘建议', skill: '技能差距与评级', agent: '固定流程进度检查',
  tool: '单步工具调用', dynamic: '动态 Agent', team: '多 Agent 协作',
};
type Mode = keyof typeof modes;
type Values = { mode: Mode; goal_id?: string; focus?: string; allow_external: boolean };
type Source =
  | { kind: 'plan'; week: string; capacity_minutes: number; planned_minutes?: number; tasks: { title: string; remaining_minutes: number }[] }
  | { kind: 'review'; week: string; status: string; actual_minutes: number; accepted_count: number; summary: string; planned_minutes?: number | null }
  | { kind: 'skill'; code: string; name: string; goal: string; target_level: number; self_level?: number; latest_rating?: number; rating_gap?: number }
  | { kind: 'evidence'; task: string; result: string };
type Run = {
  id: string; mode: Mode; status: string; created_at: string; error_message?: string;
  sources: Source[]; tools: { name: string; count: number }[];
  trace?: { type: 'tool' | 'model'; name: string; step?: number; decision?: 'tool_call' | 'answer'; count?: number; elapsed_ms?: number; tokens?: number | null }[];
  loop?: {
    contract: string; mode: Mode; reason: string; detail: string;
    model_calls: number; tool_calls: number;
    budget_model_calls: number; budget_tool_steps: number;
    finish_reason?: string | null; truncated: boolean;
  } | null;
  result?: {
    summary: string; actions: { text: string; sources: number[] }[];
    ratings: { skill_code: string; level: number; reason: string; sources: number[] }[];
  };
};
const statuses: Record<string, string> = { queued: '排队中', running: '生成中', ready: '已完成', failed: '失败', unknown: '结果未知' };
const toolNames: Record<string, string> = {
  read_latest_plan: '读取最新周计划', read_latest_review: '读取最新复盘',
  read_goal_skills_and_accepted_evidence: '读取目标技能与已验收证据',
};
const roles: Record<string, string> = { analyst: '分析员', reviewer: '复核员', editor: '汇总员' };
const loopReasons: Record<string, string> = {
  model_finished: '模型提前结束（未用尽工具步数）',
  tool_steps_exhausted: '工具步数用尽，强制收尾',
  team_handoff: '多角色移交完成',
};
const workflowHelp: Partial<Record<Mode, string>> = {
  tool: '模型选择一个只读工具，再用结果回答。最多 2 次模型调用。',
  dynamic: '模型读取第一个结果后，可选择继续查另一项或直接回答。最多 3 次模型调用。',
  team: '分析员取证，复核员检查依据，汇总员修订结果。最多 5 次模型调用。',
};

function sourceText(source: Source) {
  switch (source.kind) {
    case 'plan': return `${source.week} 周计划 · 容量 ${source.capacity_minutes} 分钟 · 已安排 ${source.planned_minutes ?? '未知'} 分钟`;
    case 'review': return `${source.week} 复盘 · 实际 ${source.actual_minutes} 分钟 · 验收 ${source.accepted_count} 项`;
    case 'skill': return `${source.goal} · ${source.name} · 目标 ${source.target_level} 级 · 自评 ${source.self_level ?? '未填写'}`;
    case 'evidence': return `${source.task} · ${source.result}`;
  }
}

export default function BusinessAIPage() {
  const { base } = useSpace();
  return <BusinessWorkbench key={base} />;
}

function BusinessWorkbench() {
  const { api, base, workspaceId } = useSpace();
  const cache = useQueryClient();
  const [form] = Form.useForm<Values>();
  const requestedMode = new URLSearchParams(useLocation().search).get('mode');
  const initialMode = requestedMode === 'review' || requestedMode === 'skill' ? requestedMode : 'plan';
  const mode = Form.useWatch('mode', form) ?? initialMode;
  const [selected, setSelected] = useState<string>();
  const [confirmed, setConfirmed] = useState<string>();
  const ticket = useRef<{ input: string; id: string }>();
  const metrics = useQuery({
    queryKey: ['ai-job-metrics', workspaceId], enabled: false,
    queryFn: async () => (await api.get<{
      hours: number; queues: Record<string, Record<string, number>>;
      chat_wait_p95_ms: number | null; chat_elapsed_p95_ms: number | null; chat_reported_tokens: number;
    }>(`${base}/ai/job-metrics`)).data,
  });
  const history = useQuery({
    queryKey: ['business-ai', workspaceId],
    queryFn: async () => (await api.get<Run[]>(`${base}/ai/business-runs`)).data,
    refetchInterval: query => query.state.data?.some(run => ['queued', 'running'].includes(run.status)) ? 1500 : false,
  });
  const detail = useQuery({
    queryKey: ['business-ai-run', workspaceId, selected], enabled: !!selected,
    queryFn: async () => (await api.get<Run>(`${base}/ai/business-runs/${selected}`)).data,
    refetchInterval: query => ['queued', 'running'].includes(query.state.data?.status ?? '') ? 1500 : false,
  });
  const goals = useQuery({
    queryKey: ['business-ai-goals', workspaceId], enabled: mode === 'skill',
    queryFn: async () => {
      const items: { id: string; title: string }[] = [];
      for (let page = 1; ; page += 1) {
        const { data } = await api.get(`${base}/goals`, { params: { page, page_size: 100, status: 'active' } });
        items.push(...data.items);
        if (!data.items.length || items.length >= data.total) return items;
      }
    },
  });
  const submit = useMutation({
    mutationFn: async (values: Values) => {
      const body = { ...values, goal_id: values.mode === 'skill' ? values.goal_id : undefined };
      const input = JSON.stringify(body);
      if (ticket.current?.input !== input) ticket.current = { input, id: crypto.randomUUID() };
      return (await api.post<Run>(`${base}/ai/business-runs`, { ...body, request_id: ticket.current.id })).data;
    },
    onSuccess: async run => {
      ticket.current = undefined;
      setSelected(run.id);
      cache.setQueryData(['business-ai-run', workspaceId, run.id], run);
      await cache.invalidateQueries({ queryKey: ['business-ai', workspaceId] });
    },
  });
  const confirmReview = useMutation({
    mutationFn: (id: string) => api.post(`${base}/ai/business-runs/${id}/confirm-review`),
    onSuccess: (_, id) => {
      setConfirmed(id);
      void cache.invalidateQueries({ queryKey: ['reviews', workspaceId] });
    },
  });
  const run = detail.data;
  const error = submit.error || history.error || detail.error || goals.error || confirmReview.error;
  return <Space direction="vertical" size="large" style={{ width: '100%', maxWidth: 1100 }}>
    <Typography.Title level={2}>AI 建议</Typography.Title>
    <Card title="后台作业" extra={<Button loading={metrics.isFetching} onClick={() => metrics.refetch()}>查看近 24 小时</Button>}>
      {metrics.error && <Alert type="error" message={describeError(metrics.error)} />}
      {metrics.data && <>
        <List dataSource={Object.entries(metrics.data.queues)} renderItem={([queue, counts]) =>
          <List.Item>{({ chat: '聊天', documents: '资料', embeddings: '向量化', search: '检索' } as Record<string, string>)[queue]} · {
            Object.entries(counts).map(([status, count]) => `${statuses[status] ?? status} ${count}`).join('，') || '无作业'
          }</List.Item>} />
        <span>聊天排队 P95 {metrics.data.chat_wait_p95_ms?.toFixed(0) ?? '—'} ms · 处理 P95 {
          metrics.data.chat_elapsed_p95_ms?.toFixed(0) ?? '—'} ms · 已报告 Token {metrics.data.chat_reported_tokens}</span>
      </>}
    </Card>
    <Card title="生成建议">
      <Form form={form} layout="vertical" initialValues={{ mode: initialMode, allow_external: false }}
        disabled={submit.isPending} onFinish={(values: Values) => submit.mutate(values)}>
        <Form.Item name="mode" label="业务场景">
          <Select options={Object.entries(modes).map(([value, label]) => ({ value, label }))} />
        </Form.Item>
        {mode === 'skill' && <Form.Item name="goal_id" label="目标" rules={[{ required: true }]} preserve={false}>
          <Select loading={goals.isFetching} options={goals.data?.map(goal => ({ value: goal.id, label: goal.title }))} />
        </Form.Item>}
        {mode === 'plan' && <p>读取最新周计划与已排任务。请先在<Link to="/plans">周计划</Link>生成草稿。</p>}
        {mode === 'review' && <p>读取已有复盘快照中的计时与验收数据。</p>}
        {mode === 'agent' && <p>执行两项只读检查，查看最新周计划和复盘，生成下一步建议。</p>}
        {workflowHelp[mode] && <p>{workflowHelp[mode]}</p>}
        <Form.Item name="focus" label="希望重点关注（可选）">
          <Input maxLength={300} placeholder={workflowHelp[mode] ? '例如：本周计划是否超出容量？如果需要，请结合复盘判断。' : undefined} />
        </Form.Item>
        <Form.Item name="allow_external" valuePropName="checked" rules={[{
          validator: (_, value) => value ? Promise.resolve() : Promise.reject(new Error('请先同意发送本次摘要')),
        }]}>
          <Checkbox>同意将本场景的业务摘要和补充说明发送给模型服务，可能产生费用</Checkbox>
        </Form.Item>
        <Button htmlType="submit" type="primary" loading={submit.isPending}>生成建议</Button>
      </Form>
    </Card>
    {error && <Alert type="error" showIcon message={describeError(error)} />}
    <Card title="最近建议">
      <List loading={history.isPending} dataSource={history.data} renderItem={item => <List.Item
        actions={[<Button key="view" onClick={() => setSelected(item.id)}>查看</Button>]}>
        <Space>{modes[item.mode]}<Tag>{statuses[item.status] ?? item.status}</Tag>{new Date(item.created_at).toLocaleString()}</Space>
      </List.Item>} />
    </Card>
    {selected && detail.isPending && <Card loading />}
    {run && <Card title={`${modes[run.mode]} · ${statuses[run.status] ?? run.status}`}>
      {run.error_message && <Alert type="error" message={run.error_message} />}
      {run.result && <>
        <Typography.Paragraph>{run.result.summary}</Typography.Paragraph>
        <List header="行动建议" dataSource={run.result.actions} renderItem={item =>
          <List.Item>{item.text}（来源 {item.sources.join('、')}）</List.Item>} />
        {!!run.result.ratings.length && <List header="评级建议" dataSource={run.result.ratings} renderItem={item =>
          <List.Item>{item.skill_code} · {item.level === 0 ? '待验证' : `建议 ${item.level} 级`} · {item.reason}（来源 {item.sources.join('、')}）</List.Item>} />}
      </>}
      <List header="来源快照" dataSource={run.sources} renderItem={(source, index) =>
        <List.Item><Space direction="vertical">
          <span>{index + 1}. {sourceText(source)}</span>
          {source.kind === 'plan' && source.tasks.map((task, position) =>
            <span key={position}>{task.title} · 剩余 {task.remaining_minutes} 分钟</span>)}
          {source.kind === 'review' && source.summary && <span>{source.summary}</span>}
          {source.kind === 'review' && source.planned_minutes != null && <span>计划 {source.planned_minutes} 分钟</span>}
          {source.kind === 'skill' && source.latest_rating != null &&
            <span>最近人工评级 {source.latest_rating} 级 · 距目标 {source.rating_gap} 级</span>}
        </Space></List.Item>} />
      {run.mode === 'agent' && <List header="只读检查记录" dataSource={run.tools} renderItem={tool =>
        <List.Item>{toolNames[tool.name]} · 找到 {tool.count} 条记录</List.Item>} />}
      {!!run.trace?.length && <List header="执行记录" dataSource={run.trace} renderItem={step => <List.Item>
        {step.type === 'tool'
          ? `${step.step ? `第 ${step.step} 步 · ` : ''}${toolNames[step.name]} · 返回 ${step.count} 条记录`
          : `${step.step ? `第 ${step.step} 步 · ` : ''}${roles[step.name]} · ${step.decision === 'tool_call' ? '请求工具' : '给出答复'} · 模型调用 ${step.elapsed_ms} ms · Token ${step.tokens ?? '未知'}`}
      </List.Item>} />}
      {run.loop && <Space direction="vertical">
        <Typography.Text strong>循环终止</Typography.Text>
        <span>
          {loopReasons[run.loop.reason] ?? run.loop.reason} · 模型调用 {run.loop.model_calls}/{run.loop.budget_model_calls} · 工具调用 {run.loop.tool_calls}/{run.loop.budget_tool_steps}
        </span>
        {run.loop.truncated && <Alert type="warning" showIcon
          message={`最终答复被供应商截断（finish_reason=${run.loop.finish_reason ?? 'length'}），建议缩小关注点后重试`} />}
      </Space>}
      {run.status === 'ready' && run.mode === 'plan' && <Link to="/plans">前往周计划核对并确认</Link>}
      {run.status === 'ready' && run.mode === 'skill' && <Link to="/skills">前往技能评级人工复核</Link>}
      {run.status === 'ready' && run.mode === 'review' && run.sources[0]?.kind === 'review' && run.sources[0].status === 'draft' &&
        (confirmed === run.id ? <Alert type="success" message="复盘已确认" /> : <Popconfirm
          title="确认使用本次建议提交复盘？" description="确认后该复盘不可原地修改。"
          onConfirm={() => confirmReview.mutateAsync(run.id)}>
          <Button loading={confirmReview.isPending}>确认复盘</Button>
        </Popconfirm>)}
    </Card>}
  </Space>;
}
