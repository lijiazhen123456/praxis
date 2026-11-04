import { useState } from 'react';
import { Alert, Button, Card, Form, Input, List, Select, Space, Upload } from 'antd';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocation } from 'umi';
import { allTasks, downloadBlob, useSpace } from '@/services/v0';
import { describeError } from '@/services/workbench';

export default function EvidencePage() {
  const { api, base, workspaceId } = useSpace();
  const location = useLocation();
  const [taskId, setTaskId] = useState<string | undefined>(new URLSearchParams(location.search).get('task_id') || undefined);
  const [file, setFile] = useState<File>();
  const [form] = Form.useForm();
  const cache = useQueryClient();
  const tasks = useQuery({ queryKey: ['task-options', workspaceId], queryFn: () => allTasks(api, base) });
  const versions = useQuery({ queryKey: ['artifacts', workspaceId], queryFn: async () => (await api.get<any[]>(`${base}/artifacts`)).data });
  const records = useQuery({ queryKey: ['evidence', workspaceId], queryFn: async () => (await api.get<any[]>(`${base}/evidence`)).data });
  const history = useQuery({ queryKey: ['acceptances', workspaceId, taskId], enabled: !!taskId,
    queryFn: async () => (await api.get<any[]>(`${base}/tasks/${taskId}/acceptances`)).data });
  const action = useMutation({ mutationFn: async (operation: () => Promise<unknown>) => operation(),
    onSuccess: async () => { await cache.invalidateQueries(); } });
  async function submit(values: any) {
    let artifact;
    if (file) {
      const body = new FormData(); body.append('file', file); body.append('title', values.title); body.append('summary', values.summary);
      if (values.previous_version_id) body.append('previous_version_id', values.previous_version_id);
      artifact = (await api.post(`${base}/artifacts/upload`, body)).data;
    } else {
      artifact = (await api.post(`${base}/artifacts/link`, { title: values.title, summary: values.summary, uri: values.uri,
        previous_version_id: values.previous_version_id || null })).data;
    }
    if (taskId) await api.post(`${base}/evidence`, { task_id: taskId, artifact_version_id: artifact.id, run_result: values.run_result });
    form.resetFields(); setFile(undefined);
  }
  const selected = records.data?.filter((e) => !taskId || e.task_id === taskId) || [];
  return <Space direction="vertical" size="large" style={{ width: '100%' }}>
    <Alert type="info" message="证据只在个人空间可见。修订产物创建新版本，历史验收保留原版本；外部链接不会由服务器自动抓取。" />
    {(action.error || records.error || versions.error || tasks.error) && <Alert type="error" message={describeError(action.error || records.error || versions.error || tasks.error)} />}
    <Select style={{ width: 400 }} allowClear placeholder="选择关联任务" value={taskId} onChange={setTaskId}
      options={tasks.data?.map((t) => ({ value: t.id, label: t.title }))} />
    <Card title="提交产物与证据"><Form form={form} layout="vertical" onFinish={(values) => action.mutate(() => submit(values))} disabled={action.isPending}>
      <Form.Item name="title" label="产物标题" rules={[{ required: true, whitespace: true }]}><Input maxLength={100} /></Form.Item>
      <Form.Item name="summary" label="可复现摘要" rules={[{ required: true, whitespace: true }]}><Input.TextArea rows={3} maxLength={5000} /></Form.Item>
      <Form.Item name="uri" label="外部链接（上传文件时可留空）" rules={file ? [] : [{ required: true, type: 'url', message: '填写HTTP链接或上传文件' }]}><Input /></Form.Item>
      <Upload beforeUpload={(f) => { setFile(f); return false; }} onRemove={() => setFile(undefined)} fileList={file ? [{ uid: 'current', name: file.name, status: 'done' }] : []} maxCount={1}><Button>选择报告文件（最多10MB）</Button></Upload>
      <Form.Item name="previous_version_id" label="修订已有产物（可选）"><Select allowClear options={versions.data?.map((a) => ({ value: a.id, label: `${a.title} · v${a.revision}` }))} /></Form.Item>
      {taskId && <Form.Item name="run_result" label="运行结果与验收说明" rules={[{ required: true, whitespace: true }]}><Input.TextArea maxLength={5000} /></Form.Item>}
      <Button type="primary" htmlType="submit" loading={action.isPending}>保存产物{taskId ? '并关联任务' : ''}</Button>
    </Form></Card>
    <Card title="任务证据"><List dataSource={selected} renderItem={(e: any) => {
      const a = versions.data?.find((v) => v.id === e.artifact_version_id);
      return <List.Item><Space direction="vertical"><strong>{a?.title || '产物'} · v{a?.revision}</strong><p>{e.run_result}</p><p>{a?.summary}</p>
        {a?.object_key ? <Button onClick={() => action.mutate(() => downloadBlob(api, `${base}/artifacts/${a.id}/download`, 'artifact.bin'))}>下载原版本</Button> : a?.uri && <a href={a.uri} target="_blank" rel="noreferrer">打开外部链接</a>}
      </Space></List.Item>;
    }} /></Card>
    <Card title="不可变验收历史"><List dataSource={history.data || []} renderItem={(a: any) => <List.Item>{a.created_at} · {a.reason} · {a.snapshot.evidence.length} 项证据</List.Item>} /></Card>
  </Space>;
}
