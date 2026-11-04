import { useMemo, useState } from 'react';
import { Alert, Button, Card, Descriptions, Drawer, Select, Space, Table } from 'antd';
import { Link } from 'umi';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSession } from '@/contexts/session';
import { createApi } from '@/services/http';
import { describeError } from '@/services/workbench';
import { allGoals } from '@/services/projects';
import type { Project } from '@/services/projects';

export default function ProjectsPage() {
  const { token, workspaceId } = useSession();
  const api = useMemo(() => createApi({ token, workspaceId }), [token, workspaceId]);
  const cache = useQueryClient();
  const base = `/workspaces/${workspaceId}/projects`;
  const [goalId, setGoalId] = useState<string>();
  const [selected, setSelected] = useState<string>();
  const projects = useQuery({ queryKey: ['projects', workspaceId],
    queryFn: async ({ signal }) => (await api.get<Project[]>(base, { signal })).data });
  const goals = useQuery({ queryKey: ['goal-options', workspaceId],
    queryFn: ({ signal }) => allGoals({ token, workspaceId }, signal) });
  const detail = useQuery({ queryKey: ['project', workspaceId, selected], enabled: !!selected,
    queryFn: async ({ signal }) => (await api.get<Project>(`${base}/${selected}`, { signal })).data });
  const importing = useMutation({
    mutationFn: async () => (await api.post<Project>(`${base}/import-system`, { goal_id: goalId || null })).data,
    onSuccess: async () => {
      await cache.invalidateQueries({ queryKey: ['projects', workspaceId] });
      await cache.invalidateQueries({ queryKey: ['tasks', workspaceId] });
    },
  });
  return <Space direction="vertical" size="large" style={{ width: '100%' }}>
    <Card title="本系统实践项目"><Space wrap>
      <Select allowClear showSearch optionFilterProp="label" style={{ width: 260 }}
        placeholder="关联目标（可选）" value={goalId} onChange={setGoalId} loading={goals.isFetching}
        options={goals.data?.map((g) => ({ value: g.id, label: g.title }))} />
      <Button type="primary" loading={importing.isPending} onClick={() => importing.mutate()}>导入成长实践台项目</Button>
    </Space>
      {goals.error && <Alert type="warning" message={describeError(goals.error)} action={<Button onClick={() => goals.refetch()}>重试目标加载</Button>} />}
      {importing.error && <Alert type="error" message={describeError(importing.error)} />}
      {importing.isSuccess && <Alert type="success" message="项目已就绪，重复导入不会创建副本" />}
    </Card>
    {projects.error && <Alert type="error" message={describeError(projects.error)} action={<Button onClick={() => projects.refetch()}>重试</Button>} />}
    <Table<Project> rowKey="id" loading={projects.isFetching} dataSource={projects.data}
      locale={{ emptyText: '还没有项目，请先导入上方模板' }} columns={[
        { title: '项目', dataIndex: 'title' },
        { title: '操作', render: (_, p) => <Space><Button type="link" onClick={() => setSelected(p.id)}>详情</Button>
          <Link to={`/tasks?project_id=${p.id}`}>项目任务</Link></Space> },
      ]} />
    <Drawer title="项目详情" open={!!selected} onClose={() => setSelected(undefined)} width={560}>
      {detail.isFetching && <p>加载中……</p>}
      {detail.error && <Alert type="error" message={describeError(detail.error)} />}
      {detail.data && <Descriptions bordered column={1}>
        <Descriptions.Item label="名称">{detail.data.title}</Descriptions.Item>
        <Descriptions.Item label="业务问题">{detail.data.business_problem}</Descriptions.Item>
        <Descriptions.Item label="价值假设">{detail.data.value_hypothesis}</Descriptions.Item>
        <Descriptions.Item label="验收">{detail.data.acceptance}</Descriptions.Item>
      </Descriptions>}
    </Drawer>
  </Space>;
}
