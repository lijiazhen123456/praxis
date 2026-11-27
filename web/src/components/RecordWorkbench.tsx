import { useEffect, useMemo, useState } from 'react';
import axios from 'axios';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { history, Link, useLocation } from 'umi';
import { createApi } from '@/services/http';
import { allGoals } from '@/services/projects';
import type { Project } from '@/services/projects';
import { Alert, Button, Card, Descriptions, Drawer, Form, Input, InputNumber,
  Modal, Select, Space, Table, Typography } from 'antd';
import { useSession } from '@/contexts/session';
import { client, describeError, statusLabels } from '@/services/workbench';
import type { Page, RecordItem } from '@/services/workbench';
import TaskWorkflow from '@/components/TaskWorkflow';

interface Values {
  title: string; description?: string; target_date?: string;
  status?: string; reason?: string; remaining_minutes?: number; goal_id?: string; project_id?: string; priority?: number; due_date?: string; estimate_minutes?: number; acceptance?: string;
}

export default function RecordWorkbench({ kind }: { kind: 'goals' | 'tasks' }) {
  const { token, workspaceId } = useSession();
  const api = useMemo(() => client({ token, workspaceId }, kind), [token, workspaceId, kind]);
  const isTask = kind === 'tasks';
  const noun = isTask ? '任务' : '目标';
  const [form] = Form.useForm<Values>();
  const cache = useQueryClient();
  const location = useLocation();
  const params = new URLSearchParams(location.search);
  const n = Number(params.get('page') || 1);
  const page = Number.isInteger(n) && n > 0 ? n : 1;
  const projectId = isTask ? params.get('project_id') || undefined : undefined;
  const goalId = isTask ? params.get('goal_id') || undefined : undefined;
  const taskId = isTask ? params.get('task_id') : null;
  const status = params.get('status') || undefined;
  function filters(values: Record<string, string | undefined>) {
    const next = new URLSearchParams(location.search);
    Object.entries(values).forEach(([key, value]) => { if (value) next.set(key, value); else next.delete(key); });
    history.push({ pathname: location.pathname, search: next.toString() ? `?${next}` : '' });
  }
  const root = useMemo(() => createApi({ token, workspaceId }), [token, workspaceId]);
  const [reason, setReason] = useState('');
  const [changing, setChanging] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [saving, setSaving] = useState(false);
  const [opening, setOpening] = useState(false);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(false);
  const [detail, setDetail] = useState<RecordItem | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);

  useEffect(() => {
    if (!taskId) return;
    const controller = new AbortController();
    setDetail(null);
    setReason('');
    setConflict(false);
    setError(null);
    api.get<RecordItem>(`/${encodeURIComponent(taskId)}`, { signal: controller.signal })
      .then(({ data }) => { if (!controller.signal.aborted) setDetail(data); })
      .catch((err) => { if (!controller.signal.aborted) setError(describeError(err)); });
    return () => controller.abort();
  }, [api, taskId]);

  const list = useQuery({ queryKey: [kind, workspaceId, { page, projectId, goalId, status }],
    queryFn: async ({ signal }) => (await api.get<Page>('', { signal, params: { page, page_size: 20,
      ...(isTask ? { project_id: projectId, goal_id: goalId, status } : { status }) } })).data });
  const items = list.data?.items || [];
  const total = list.data?.total || 0;
  const loading = list.isFetching;
  const goalQuery = useQuery({ queryKey: ['goal-options', workspaceId], enabled: isTask && (open || !!detail),
    queryFn: ({ signal }) => allGoals({ token, workspaceId }, signal) });
  const goals = goalQuery.data || [];
  const goalsLoading = goalQuery.isFetching;
  const goalsError = goalQuery.error ? describeError(goalQuery.error) : null;
  const projects = useQuery({ queryKey: ['projects', workspaceId], enabled: isTask,
    queryFn: async ({ signal }) => (await root.get<Project[]>(`/workspaces/${workspaceId}/projects`, { signal })).data });

  async function save(values: Values) {
    setSaving(true); setSaveError(null);
    const body = {
      title: values.title.trim(), description: values.description?.trim() || '',
      ...(isTask ? {
        goal_id: values.goal_id?.trim() || null,
        project_id: values.project_id || null, priority: values.priority ?? 3, due_date: values.due_date || null,
        estimate_minutes: values.estimate_minutes,
        acceptance: (values.acceptance || '').split('\n').map((v) => v.trim()).filter(Boolean),
      } : { target_date: values.target_date || null }),
    };
    try {
      if (editing && detail) {
        const extra = isTask ? { remaining_minutes: values.remaining_minutes } : { status: values.status, reason: values.reason || '' };
        const response = await api.patch<RecordItem>(`/${detail.id}`, { ...body, ...extra, expected_version: detail.version });
        setDetail(response.data);
      } else { await api.post('', body); }
      setOpen(false); form.resetFields(); filters({ page: '1' });
      await cache.invalidateQueries({ queryKey: [kind, workspaceId] });
      if (!isTask) await cache.invalidateQueries({ queryKey: ['goal-options', workspaceId] });
    } catch (err) { setSaveError(describeError(err)); }
    finally { setSaving(false); }
  }

  async function showDetail(id: string) {
    setOpening(true); setError(null);
    try { setDetail((await api.get<RecordItem>(`/${id}`)).data); setConflict(false); }
    catch (err) { setError(describeError(err)); }
    finally { setOpening(false); }
  }

  async function transition(target: string) {
    if (!detail) return;
    setChanging(true); setError(null);
    try {
      const { data } = await api.post<RecordItem>(`/${detail.id}/transitions`, {
        expected_version: detail.version, target_status: target, reason,
      });
      setDetail(data); setReason(''); setConflict(false);
      await cache.invalidateQueries({ queryKey: ['tasks', workspaceId] });
    } catch (err) {
      setError(describeError(err));
      if (axios.isAxiosError(err) && err.response?.status === 409) setConflict(true);
    } finally { setChanging(false); }
  }
  const actions: Record<string, [string, string][]> = {
    todo: [['doing', '开始任务'], ['archived', '归档']],
    doing: [['blocked', '标记阻塞'], ['pending_acceptance', '提交待验收'], ['archived', '归档']],
    blocked: [['doing', '继续处理'], ['archived', '归档']],
    pending_acceptance: [['doing', '退回处理'], ['archived', '归档']],
    done: [['doing', '重新打开'], ['archived', '归档']], archived: [],
  };
  return <Space direction="vertical" size="large" style={{ width: '100%' }}>
    <Typography.Title level={2}>{noun}</Typography.Title>
    {isTask && <Space wrap><Link to="/ai-breakdown">用 AI 拆解任务</Link><Link to="/plans">安排周计划</Link></Space>}
    {error && <Alert type="error" showIcon message={error} />}
    {list.error && <Alert type="error" message={describeError(list.error)} action={<Button onClick={() => list.refetch()}>重试</Button>} />}
    {<Space wrap><Select style={{ width: 180 }} allowClear value={status} placeholder="默认隐藏已归档"
      onChange={(value) => filters({ status: value, page: '1' })}
      options={(isTask ? ['todo', 'doing', 'blocked', 'pending_acceptance', 'done', 'archived'] : ['active', 'paused', 'completed', 'archived']).map((v) => ({ value: v, label: statusLabels[v] }))} />
      {(projectId || goalId) && <Button onClick={() => filters({ project_id: undefined, goal_id: undefined, page: '1' })}>清除关联筛选</Button>}
    </Space>}
    <Card title={`我的${noun}`} extra={<Space>
      <Button onClick={() => list.refetch()}>刷新</Button>
      <Button type="primary" onClick={() => { setEditing(false); form.resetFields(); const p = projects.data?.find((item) => item.id === projectId); form.setFieldsValue({ priority: 3, project_id: projectId, goal_id: p?.goal_id || goalId }); setSaveError(null); setOpen(true); }}>新建{noun}</Button>
    </Space>}>
      <Table<RecordItem> rowKey="id" dataSource={items} loading={loading}
        locale={{ emptyText: `暂无${noun}，点击右上角创建` }}
        pagination={{ current: page, pageSize: 20, total, showSizeChanger: false, onChange: (value) => filters({ page: String(value) }) }}
        columns={[
          { title: '标题', dataIndex: 'title' },
          { title: '状态', dataIndex: 'status', render: (value: string) => statusLabels[value] || value },
          { title: isTask ? '估时（分钟）' : '期限', dataIndex: isTask ? 'estimate_minutes' : 'target_date', render: (v) => v ?? '未设置' },
          { title: '操作', render: (_, item) => <Button type="link" disabled={opening}
            onClick={() => {
              if (isTask && item.id !== taskId) filters({ task_id: item.id });
              else { setReason(''); setDetail(null); void showDetail(item.id); }
            }}>查看详情</Button> },
        ]} />
    </Card>
    <Modal title={`${editing ? '编辑' : '新建'}${noun}`} open={open} confirmLoading={saving} closable={!saving}
      maskClosable={false} cancelButtonProps={{ disabled: saving }}
      onOk={() => form.submit()} onCancel={() => setOpen(false)}>
      <Form form={form} layout="vertical" onFinish={save}>
        {saveError && <Alert type="error" showIcon message={saveError} />}
        <Form.Item name="title" label="标题" rules={[{ required: true, whitespace: true, message: '请输入标题' }]}>
          <Input maxLength={100} showCount />
        </Form.Item>
        <Form.Item name="description" label="描述"><Input.TextArea maxLength={2000} rows={3} showCount /></Form.Item>
        {isTask ? <>
          {goalsError && <Alert type="warning" message="目标加载失败，可重试或暂不关联"
            description={goalsError} action={<Button onClick={() => goalQuery.refetch()}>重试</Button>} />}
          {projects.error && <Alert type="warning" message={describeError(projects.error)} action={<Button onClick={() => projects.refetch()}>重试项目加载</Button>} />}
          <Form.Item name="project_id" label="关联项目（可选）"><Select allowClear loading={projects.isFetching}
            options={projects.data?.map((p) => ({ value: p.id, label: p.title }))}
            onChange={(id) => { const p = projects.data?.find((item) => item.id === id); if (p?.goal_id) form.setFieldValue('goal_id', p.goal_id); }} /></Form.Item>
          <Form.Item name="priority" label="优先级"><Select options={[1,2,3,4,5].map((v) => ({ value: v, label: `${v}${v === 1 ? ' - 最高' : v === 5 ? ' - 最低' : ''}` }))} /></Form.Item>
          <Form.Item name="due_date" label="截止日期（可选）"><Input type="date" /></Form.Item>
          <Form.Item name="goal_id" label="关联目标（可选）">
            <Select allowClear showSearch loading={goalsLoading} optionFilterProp="label"
              placeholder="选择目标，也可以暂不关联"
              options={goals.map((goal) => ({ value: goal.id, label: goal.title }))} />
          </Form.Item>
          {editing && <Form.Item name="remaining_minutes" label="重新评估剩余分钟" rules={[{ required: true }]}><InputNumber min={0} max={10080} precision={0} /></Form.Item>}
          <Form.Item name="estimate_minutes" label="预计分钟" rules={[{ required: true, message: '请输入预计分钟' }]}>
            <InputNumber min={1} max={10080} precision={0} />
          </Form.Item>
          <Form.Item name="acceptance" label="验收条件（每行一条）" rules={[{ required: true, whitespace: true, message: '至少填写一条验收条件' }]}>
            <Input.TextArea rows={3} />
          </Form.Item>
        </> : <Form.Item name="target_date" label="目标日期"><Input type="date" /></Form.Item>}
      </Form>
    </Modal>
    <Drawer title={`${noun}详情`} open={detail !== null} onClose={() => {
      if (changing) return;
      setDetail(null);
      if (taskId) filters({ task_id: undefined });
    }} width={520}>
      {detail && (!isTask || ['todo','doing','blocked'].includes(detail.status)) && <Button style={{ marginBottom: 16 }} onClick={() => {
        setEditing(true); setSaveError(null); form.resetFields();
        form.setFieldsValue({ ...detail, target_date: detail.target_date || undefined, project_id: detail.project_id || undefined,
          goal_id: detail.goal_id || undefined, due_date: detail.due_date || undefined, acceptance: detail.acceptance?.join('\n') }); setOpen(true);
      }}>编辑内容</Button>}
      {isTask && detail && <Space direction="vertical" style={{ width: '100%', marginBottom: 20 }}>
        {error && <Alert type="error" message={error} />}
        {conflict && <Alert type="warning" message="详情已过期，已保留操作原因。请加载最新版本后重新决定。"
          action={<Button loading={opening} onClick={() => showDetail(detail.id)}>加载最新版本</Button>} />}
        <Input.TextArea value={reason} onChange={(e) => setReason(e.target.value)} maxLength={1000} placeholder="操作原因，阻塞和归档时必填" />
        <Space wrap>{(actions[detail.status] || []).map(([target, label]) => <Button key={target}
          danger={target === 'archived'} disabled={conflict || changing} loading={changing} onClick={() => transition(target)}>{label}</Button>)}</Space>
      </Space>}
      {detail && <Descriptions bordered column={1}>
        {!isTask && <Descriptions.Item label="相关任务"><Link to={`/tasks?goal_id=${detail.id}`}>查看目标任务</Link></Descriptions.Item>}
        <Descriptions.Item label="标题">{detail.title}</Descriptions.Item>
        <Descriptions.Item label="状态">{statusLabels[detail.status]}</Descriptions.Item>
        <Descriptions.Item label="描述"><span style={{ whiteSpace: 'pre-wrap' }}>{detail.description || '未填写'}</span></Descriptions.Item>
        {isTask ? <>
          <Descriptions.Item label="关联项目">{projects.data?.find((p) => p.id === detail.project_id)?.title || '未关联'}</Descriptions.Item>
          <Descriptions.Item label="优先级">{detail.priority}</Descriptions.Item>
          <Descriptions.Item label="截止日期">{detail.due_date || '未设置'}</Descriptions.Item>
          <Descriptions.Item label="关联目标">{detail.goal_id ? (goals.find((g) => g.id === detail.goal_id)?.title || '目标不可用或加载中') : '未关联'}</Descriptions.Item>
          <Descriptions.Item label="预计 / 剩余分钟">{detail.estimate_minutes} / {detail.remaining_minutes}</Descriptions.Item>
          <Descriptions.Item label="验收条件"><ul>{detail.acceptance?.map((v, i) => <li key={i}>{v}</li>)}</ul></Descriptions.Item>
        </> : <Descriptions.Item label="期限">{detail.target_date || '未设置'}</Descriptions.Item>}
        <Descriptions.Item label="版本">{detail.version}</Descriptions.Item>
        <Descriptions.Item label="更新时间">{new Date(detail.updated_at).toLocaleString()}</Descriptions.Item>
      </Descriptions>}
      {isTask && detail && <TaskWorkflow key={detail.id} task={detail} onChanged={() => showDetail(detail.id)} />}
    </Drawer>
  </Space>;
}
