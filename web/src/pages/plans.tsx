import { useState } from 'react';
import { Link } from 'umi';
import { Alert, Button, Card, Form, Input, InputNumber, List, Select, Space, Tag, Typography } from 'antd';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSpace, monday } from '@/services/v0';
import { describeError } from '@/services/workbench';

export default function PlansPage() {
  const { api, base, workspaceId } = useSpace();
  const cache = useQueryClient();
  const [form] = Form.useForm();
  const [selected, setSelected] = useState<string>();
  const plans = useQuery({ queryKey: ['plans', workspaceId], queryFn: async () => (await api.get<any[]>(`${base}/plans`)).data });
  const plan = plans.data?.find((p) => p.id === selected) || plans.data?.[0];
  const revisions = useQuery({ queryKey: ['plan-revisions', workspaceId, plan?.id, plan?.version], enabled: !!plan,
    queryFn: async () => (await api.get<any[]>(`${base}/plans/${plan.id}/revisions`)).data });
  const action = useMutation({ mutationFn: async ({ url, body }: { url: string; body: any }) => (await api.post(url, body)).data,
    onSuccess: async (data) => { setSelected(data.id); await cache.invalidateQueries(); } });
  return <Space direction="vertical" size="large" style={{ width: '100%' }}>
    <Typography.Title level={2}>周计划</Typography.Title>
    <Space wrap><Link to="/tasks">准备任务</Link>{plan && <Link to="/business-ai">获取周计划建议</Link>}</Space>
    <Alert type="info" message="确定性规则排程，默认保留20%缓冲；生成草稿不会覆盖已确认排程。" />
    {(plans.error || action.error) && <Alert type="error" message={describeError(plans.error || action.error)} />}
    <Card title="生成或重排草稿">
      <Form form={form} layout="inline" initialValues={{ week_start: monday(), timezone: 'Asia/Shanghai', budget_minutes: 600, buffer_percent: 20 }}
        onFinish={(values) => {
          const existing = plans.data?.find((p) => p.week_start === values.week_start && p.timezone === values.timezone);
          action.mutate({ url: `${base}/plans/draft`, body: { ...values, expected_version: existing?.version || null } });
        }}>
        <Form.Item name="week_start" label="周一" rules={[{ required: true }]}><Input type="date" /></Form.Item>
        <Form.Item name="timezone" label="时区" rules={[{ required: true }]}><Input /></Form.Item>
        <Form.Item name="budget_minutes" label="预算分钟"><InputNumber min={0} max={2400} precision={0} /></Form.Item>
        <Form.Item name="buffer_percent" label="缓冲%"><InputNumber min={0} max={100} precision={0} /></Form.Item>
        <Button htmlType="submit" type="primary" loading={action.isPending}>生成草稿</Button>
      </Form>
    </Card>
    <Select style={{ width: 360 }} placeholder="选择周计划" value={plan?.id} onChange={setSelected}
      options={plans.data?.map((p) => ({ value: p.id, label: `${p.week_start} · ${p.timezone}` }))} />
    {plan && <Card title={`${plan.week_start} 草稿`} extra={<Button type="primary" loading={action.isPending}
      disabled={!!plan.draft.violations.length} onClick={() => action.mutate({ url: `${base}/plans/${plan.id}/confirm`, body: { expected_version: plan.version } })}>确认此版本</Button>}>
      <p>可承诺容量 {plan.capacity_minutes} 分钟，草稿已排 {plan.draft.used_minutes} 分钟；已有 {revisions.data?.length || 0} 个确认修订。</p>
      {plan.draft.violations.map((v: string) => <Alert key={v} type="error" message={v} />)}
      <List header="承诺草稿（确认后生效）" dataSource={plan.draft.selected} renderItem={(id: string) => <List.Item>
        {plan.draft.tasks[id]?.title} <Tag>{plan.draft.tasks[id]?.remaining_minutes} 分钟</Tag>
      </List.Item>} />
      <List header="候选与未排入原因" dataSource={plan.draft.candidates} renderItem={(c: any) => <List.Item>{plan.draft.tasks[c.task_id]?.title}：{c.reason}</List.Item>} />
      <List header="拆分提示" dataSource={plan.draft.warnings} renderItem={(c: any) => <List.Item>{plan.draft.tasks[c.task_id]?.title}：{c.reason}</List.Item>} />
      {revisions.data?.length ? <details><summary>查看已确认历史快照</summary>{revisions.data.map((r) => <p key={r.id}>{r.created_at}：版本{r.snapshot.plan_version}，承诺 {r.snapshot.draft.used_minutes} 分钟</p>)}</details> : null}
    </Card>}
  </Space>;
}
