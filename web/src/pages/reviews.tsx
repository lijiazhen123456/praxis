import { useState } from 'react';
import { Alert, Button, Card, Descriptions, Form, Input, List, Select, Space } from 'antd';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { monday, useSpace } from '@/services/v0';
import { describeError } from '@/services/workbench';

export default function ReviewsPage() {
  const { api, base, workspaceId } = useSpace();
  const cache = useQueryClient();
  const [selected, setSelected] = useState<string>();
  const [summary, setSummary] = useState('');
  const [actions, setActions] = useState('');
  const reviews = useQuery({ queryKey: ['reviews', workspaceId], queryFn: async () => (await api.get<any[]>(`${base}/reviews`)).data });
  const review = reviews.data?.find((r) => r.id === selected);
  const mutation = useMutation({ mutationFn: async ({ url, data }: { url: string; data: any }) => (await api.post(url, data)).data,
    onSuccess: async (r) => { setSelected(r.id); setSummary(r.summary); setActions(r.next_actions.join('\n')); await cache.invalidateQueries(); } });
  return <Space direction="vertical" size="large" style={{ width: '100%' }}>
    <Alert type="info" message="复盘基于输入快照，完全手工编辑。确认后不可原地修改；再次生成将建立新修订，下一周行动只保存为草稿。" />
    {(mutation.error || reviews.error) && <Alert type="error" message={describeError(mutation.error || reviews.error)} />}
    <Card title="创建复盘快照"><Form layout="inline" initialValues={{ week_start: monday(), timezone: 'Asia/Shanghai' }} onFinish={(values) => mutation.mutate({ url: `${base}/reviews/draft`, data: values })}>
      <Form.Item name="week_start" label="周一" rules={[{ required: true }]}><Input type="date" /></Form.Item>
      <Form.Item name="timezone" label="时区" rules={[{ required: true }]}><Input /></Form.Item>
      <Button htmlType="submit" loading={mutation.isPending}>生成输入快照</Button>
    </Form></Card>
    <Select style={{ width: 440 }} value={selected} placeholder="选择复盘修订" onChange={(id) => { const r = reviews.data?.find((v) => v.id === id); setSelected(id); setSummary(r.summary); setActions(r.next_actions.join('\n')); }}
      options={reviews.data?.map((r) => ({ value: r.id, label: `${r.week_start} · 修订${r.revision} · ${r.status === 'confirmed' ? '已确认' : '草稿'}` }))} />
    {review && <Card title="复盘内容">
      <Descriptions column={1}><Descriptions.Item label="实际计时分钟">{review.snapshot.actual_minutes}</Descriptions.Item><Descriptions.Item label="验收记录数">{review.snapshot.accepted_count}</Descriptions.Item><Descriptions.Item label="计划修订数">{review.snapshot.plan_revisions.length}</Descriptions.Item></Descriptions>
      <Input.TextArea rows={6} value={summary} disabled={review.status === 'confirmed'} onChange={(e) => setSummary(e.target.value)} placeholder="哪些完成了、哪些延期了、为什么、下周如何改进" maxLength={10000} />
      <Input.TextArea rows={3} value={actions} disabled={review.status === 'confirmed'} onChange={(e) => setActions(e.target.value)} placeholder="下一周行动草稿，每行一项；采纳前不创建任务" />
      <Button type="primary" disabled={review.status === 'confirmed' || !summary.trim()} loading={mutation.isPending}
        onClick={() => mutation.mutate({ url: `${base}/reviews/${review.id}/confirm`, data: { expected_version: review.version, summary, next_actions: actions.split('\n').map((v) => v.trim()).filter(Boolean) } })}>确认并冻结复盘</Button>
      <details><summary>核对快照中的计划、会话和证据引用</summary><pre style={{ whiteSpace: 'pre-wrap' }}>{JSON.stringify(review.snapshot, null, 2)}</pre></details>
    </Card>}
  </Space>;
}
