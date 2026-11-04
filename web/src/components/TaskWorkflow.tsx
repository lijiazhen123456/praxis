import { useState } from 'react';
import { Alert, Button, Card, Checkbox, Input, Select, Space } from 'antd';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'umi';
import { allTasks, useSpace } from '@/services/v0';
import { describeError } from '@/services/workbench';
import type { RecordItem } from '@/services/workbench';

export default function TaskWorkflow({ task, onChanged }: { task: RecordItem; onChanged: () => Promise<void> }) {
  const { api, base, workspaceId } = useSpace();
  const cache = useQueryClient();
  const [parent, setParent] = useState<string>();
  const [confirmed, setConfirmed] = useState(false);
  const [note, setNote] = useState('');
  const [checks, setChecks] = useState<number[]>([]);
  const [reason, setReason] = useState('');
  const [commandKey, setCommandKey] = useState(() => crypto.randomUUID());
  const tasks = useQuery({ queryKey: ['task-options', workspaceId], queryFn: () => allTasks(api, base) });
  const dependencies = useQuery({ queryKey: ['dependencies', workspaceId], queryFn: async () => (await api.get<any[]>(`${base}/dependencies`)).data });
  const sessions = useQuery({ queryKey: ['sessions', workspaceId], queryFn: async () => (await api.get<any[]>(`${base}/sessions`)).data, refetchInterval: 5000 });
  const evidence = useQuery({ queryKey: ['task-evidence', workspaceId, task.id], queryFn: async () => (await api.get<any[]>(`${base}/evidence`, { params: { task_id: task.id } })).data });
  const action = useMutation({ mutationFn: async ({ url, body, remove }: { url: string; body?: any; remove?: boolean }) => remove ? api.delete(url) : api.post(url, body),
    onSuccess: async () => { await cache.invalidateQueries(); await onChanged(); setCommandKey(crypto.randomUUID()); } });
  const opened = sessions.data?.find((s) => !s.ended_at);
  return <Space direction="vertical" style={{ width: '100%', marginTop: 20 }}>
    {(action.error || dependencies.error || sessions.error || evidence.error) && <Alert type="error" message={describeError(action.error || dependencies.error || sessions.error || evidence.error)} />}
    <Card size="small" title="前置任务">
      {dependencies.data?.filter((d) => d.task_id === task.id).map((d) => <p key={d.depends_on_id}>
        {tasks.data?.find((t) => t.id === d.depends_on_id)?.title || '前置任务'}
        <Button type="link" loading={action.isPending} onClick={() => action.mutate({ url: `${base}/tasks/${task.id}/dependencies/${d.depends_on_id}`, remove: true })}>移除</Button>
      </p>)}
      <Space><Select style={{ width: 230 }} value={parent} onChange={setParent} placeholder="选择前置任务"
        options={tasks.data?.filter((t) => t.id !== task.id).map((t) => ({ value: t.id, label: t.title }))} />
        <Button disabled={!parent} loading={action.isPending} onClick={() => action.mutate({ url: `${base}/tasks/${task.id}/dependencies`, body: { depends_on_id: parent } })}>添加依赖</Button></Space>
    </Card>
    <Card size="small" title="执行会话">
      {opened ? <Space direction="vertical">
        <p>从 {new Date(opened.started_at).toLocaleString()} 开始计时，刷新后可恢复。</p>
        <Checkbox checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)}>已核对离线和中断区间，确认结束计时</Checkbox>
        <Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="中断说明或会话备注" />
        <Button disabled={!confirmed} loading={action.isPending} onClick={() => action.mutate({ url: `${base}/sessions/${opened.id}/end`, body: { confirmed, note } })}>结束会话</Button>
      </Space> : <Button disabled={task.status !== 'doing'} loading={action.isPending}
        onClick={() => action.mutate({ url: `${base}/sessions/start`, body: { task_id: task.id } })}>开始计时</Button>}
    </Card>
    <Card size="small" title="证据与验收">
      <p>已关联 {evidence.data?.length || 0} 项证据。<Link to={`/evidence?task_id=${task.id}`}>提交或查看证据</Link></p>
      {task.status === 'pending_acceptance' && <Space direction="vertical">
        <Checkbox.Group value={checks} onChange={(values) => setChecks(values as number[])}
          options={task.acceptance?.map((text, index) => ({ value: index, label: text }))} />
        <Input.TextArea value={reason} onChange={(e) => setReason(e.target.value)} placeholder="逐条复核后的验收理由" maxLength={2000} />
        <Button type="primary" disabled={!evidence.data?.length || !reason.trim() || checks.length !== task.acceptance?.length}
          loading={action.isPending} onClick={() => action.mutate({ url: `${base}/tasks/${task.id}/accept`, body: {
            expected_version: task.version, command_key: commandKey,
            checks: task.acceptance?.map((_, index) => checks.includes(index)),
            evidence_ids: evidence.data?.map((item) => item.id), reason,
          } })}>确认验收并完成任务</Button>
      </Space>}
    </Card>
  </Space>;
}
