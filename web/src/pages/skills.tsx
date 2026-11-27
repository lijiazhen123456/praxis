import { useState } from 'react';
import { Link } from 'umi';
import { Alert, Button, Card, Form, Input, InputNumber, List, Select, Space, Table, Typography } from 'antd';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { allGoals } from '@/services/projects';
import { useSpace } from '@/services/v0';
import { describeError } from '@/services/workbench';

export default function SkillsPage() {
  const space = useSpace(); const { api, base, workspaceId } = space;
  const cache = useQueryClient();
  const [goalId, setGoalId] = useState<string>();
  const goals = useQuery({ queryKey: ['goal-options', workspaceId], queryFn: () => allGoals(space) });
  const skills = useQuery({ queryKey: ['skills', workspaceId], queryFn: async () => (await api.get<any[]>(`${base}/skills`)).data });
  const gaps = useQuery({ queryKey: ['gaps', workspaceId, goalId], enabled: !!goalId, queryFn: async () => (await api.get<any[]>(`${base}/goals/${goalId}/skills`)).data });
  const evidence = useQuery({ queryKey: ['evidence', workspaceId], queryFn: async () => (await api.get<any[]>(`${base}/evidence`)).data });
  const ratings = useQuery({ queryKey: ['ratings', workspaceId], queryFn: async () => (await api.get<any[]>(`${base}/ratings`)).data });
  const action = useMutation({ mutationFn: async ({ url, data }: { url: string; data: any }) => api.post(url, data), onSuccess: async () => { await cache.invalidateQueries(); } });
  const options = skills.data?.map((s) => ({ value: s.code, label: `${s.code} ${s.name}` }));
  return <Space direction="vertical" size="large" style={{ width: '100%' }}>
    <Typography.Title level={2}>技能评级</Typography.Title>
    <Link to="/business-ai?mode=skill">查看技能差距与评级建议</Link>
    <Alert type="info" message="自评和证据评级分开保存；没有证据保持待验证。新目标默认绑定C04，可在此补充目标技能。学习时长不会自动提升等级。" />
    {(action.error || gaps.error || skills.error || ratings.error) && <Alert type="error" message={describeError(action.error || gaps.error || skills.error || ratings.error)} />}
    <Select style={{ width: 400 }} placeholder="选择目标查看能力差距" value={goalId} onChange={setGoalId} options={goals.data?.map((g) => ({ value: g.id, label: g.title }))} />
    {goalId && <Card title="关联目标技能与自评"><Form layout="inline" initialValues={{ target_level: 1 }} onFinish={(values) => action.mutate({ url: `${base}/goals/${goalId}/skills`, data: values })}>
      <Form.Item name="skill_code" label="技能" rules={[{ required: true }]}><Select style={{ width: 230 }} options={options} /></Form.Item>
      <Form.Item name="target_level" label="目标等级"><InputNumber min={1} max={3} precision={0} /></Form.Item>
      <Form.Item name="self_level" label="自评（可空）"><InputNumber min={0} max={3} precision={0} /></Form.Item>
      <Button htmlType="submit" loading={action.isPending}>保存</Button>
    </Form>
      <Table<any> rowKey="id" dataSource={gaps.data} pagination={false} columns={[
        { title: '技能', dataIndex: 'skill_code' }, { title: '目标', dataIndex: 'target_level' },
        { title: '自评', dataIndex: 'self_level', render: (v) => v ?? '未填写' },
        { title: '证据评级', dataIndex: 'verified_level', render: (v) => v ?? '待验证' },
        { title: '差距', dataIndex: 'gap', render: (v) => v ?? '待验证' },
      ]} />
    </Card>}
    <Card title="人工复核证据评级"><Form layout="vertical" initialValues={{ rubric_version: 'manual-v1', level: 1 }}
      onFinish={(values) => action.mutate({ url: `${base}/ratings`, data: values })}>
      <Form.Item name="evidence_id" label="证据" rules={[{ required: true }]}><Select options={evidence.data?.map((e) => ({ value: e.id, label: e.run_result.slice(0, 80) }))} /></Form.Item>
      <Form.Item name="skill_code" label="技能" rules={[{ required: true }]}><Select options={options} /></Form.Item>
      <Form.Item name="level" label="证据等级"><InputNumber min={0} max={3} precision={0} /></Form.Item>
      <Form.Item name="rubric_version" label="量表版本" rules={[{ required: true }]}><Input maxLength={40} /></Form.Item>
      <Form.Item name="reason" label="逐技能复核理由" rules={[{ required: true, whitespace: true }]}><Input.TextArea maxLength={2000} /></Form.Item>
      <Button htmlType="submit" loading={action.isPending}>保存正式评级记录</Button>
    </Form></Card>
    <Card title="评级历史"><List dataSource={ratings.data} renderItem={(r: any) => <List.Item>{r.skill_code} · L{r.level} · {r.rubric_version} · {r.reason} · {r.created_at}</List.Item>} /></Card>
    <Card title="自定义技能"><Form layout="inline" onFinish={(values) => action.mutate({ url: `${base}/skills`, data: values })}>
      <Form.Item name="code" label="代码" rules={[{ required: true, pattern: /^custom_[a-z0-9_]{1,30}$/ }]}><Input placeholder="custom_python" /></Form.Item>
      <Form.Item name="name" label="名称" rules={[{ required: true, whitespace: true }]}><Input maxLength={100} /></Form.Item>
      <Button htmlType="submit" loading={action.isPending}>创建技能</Button>
    </Form></Card>
    <List header="系统技能只读；自定义技能可归档" dataSource={skills.data}
      renderItem={(skill: any) => <List.Item>{skill.code} · {skill.name}
        {!skill.system && <Button loading={action.isPending} onClick={() => action.mutate({ url: `${base}/skills/${skill.id}/archive`, data: {} })}>归档自定义技能</Button>}
      </List.Item>} />
  </Space>;
}
