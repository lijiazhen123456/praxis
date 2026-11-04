import { useState } from 'react';
import { Alert, Button, Card, Form, Input, List, Popconfirm, Space, Table, Upload } from 'antd';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { downloadBlob, useSpace } from '@/services/v0';
import { describeError } from '@/services/workbench';

const states: Record<string,string> = { queued: '排队', processing: '处理中', ready: '可检索', failed: '失败', deleting: '清理中', deleted: '正文已清理', succeeded: '成功' };
export default function KnowledgePage() {
  const { api, base, workspaceId } = useSpace();
  const cache = useQueryClient();
  const [file, setFile] = useState<File>();
  const [form] = Form.useForm();
  const [query, setQuery] = useState('');
  const [embeddingRuns, setEmbeddingRuns] = useState<any[]>([]);
  const docs = useQuery({ queryKey: ['documents', workspaceId], queryFn: async () => (await api.get<any[]>(`${base}/documents`)).data, refetchInterval: 3000 });
  const jobs = useQuery({ queryKey: ['jobs', workspaceId], queryFn: async () => (await api.get<any[]>(`${base}/jobs`)).data, refetchInterval: 3000 });
  const results = useQuery({ queryKey: ['search', workspaceId, query], enabled: !!query,
    queryFn: async () => (await api.get<any[]>(`${base}/search`, { params: { q: query } })).data, refetchInterval: query ? 3000 : false });
  const action = useMutation({ mutationFn: async (operation: () => Promise<unknown>) => operation(), onSuccess: async () => { await cache.invalidateQueries(); } });
  return <Space direction="vertical" size="large" style={{ width: '100%' }}>
    <Alert type="info" message="支持UTF-8 TXT/Markdown关键词定位；向量化需单独同意外发资料，可能产生费用。请运行worker。" />
    {(action.error || docs.error || jobs.error || results.error) && <Alert type="error" message={describeError(action.error || docs.error || jobs.error || results.error)} />}
    <Card title="导入资料"><Form form={form} layout="inline" onFinish={(values) => action.mutate(async () => {
      if (!file) throw new Error('请选择文件');
      const data = new FormData(); data.append('file', file); data.append('title', values.title);
      await api.post(`${base}/documents`, data); form.resetFields(); setFile(undefined);
    })}>
      <Form.Item name="title" label="标题" rules={[{ required: true, whitespace: true }]}><Input maxLength={100} /></Form.Item>
      <Upload accept=".txt,.md" maxCount={1} beforeUpload={(f) => { setFile(f); return false; }} onRemove={() => setFile(undefined)}
        fileList={file ? [{ uid: 'current', name: file.name, status: 'done' }] : []}><Button>选择资料</Button></Upload>
      <Button type="primary" htmlType="submit" disabled={!file} loading={action.isPending}>上传</Button>
    </Form></Card>
    <Table<any> rowKey="id" dataSource={docs.data} columns={[
      { title: '标题', dataIndex: 'title' }, { title: '状态', dataIndex: 'status', render: (v) => states[v] || v },
      { title: '版本', dataIndex: 'active_version' }, { title: '操作', render: (_, d) => <Space>
        {!d.deleted_at && <><Button onClick={() => action.mutate(() => downloadBlob(api, `${base}/documents/${d.id}/download`, 'source.txt'))}>原文</Button>
          <Popconfirm title="将本资料正文发送至已配置的Embedding供应商，可能产生费用。确认向量化？" onConfirm={() => action.mutate(() => api.post(`${base}/documents/${d.id}/embeddings`, { consent_external_processing: true }))}><Button disabled={d.status !== 'ready'}>向量化</Button></Popconfirm>
          <Button onClick={() => action.mutate(async () => { const response = await api.get<any[]>(`${base}/documents/${d.id}/embeddings`); setEmbeddingRuns(response.data); })}>向量状态</Button>
          <Popconfirm title="删除后原文和检索片段将清理，历史引用失效，是否继续？" onConfirm={() => action.mutate(() => api.delete(`${base}/documents/${d.id}`))}><Button danger>删除</Button></Popconfirm></>}
      </Space> },
    ]} />
    <Card title="向量作业（点击向量状态刷新）"><List dataSource={embeddingRuns} renderItem={(r: any) => <List.Item>{r.status} · {r.vector_count}片段 · {r.config.model} · {r.error || ''}</List.Item>} /></Card>
    <Card title="处理任务"><List dataSource={jobs.data} renderItem={(j: any) => <List.Item>
      <Space direction="vertical"><span>{states[j.status] || j.status} · {j.id}</span>{j.error && <span>{j.error}</span>}</Space>
      {j.status === 'failed' && <Button loading={action.isPending} onClick={() => action.mutate(() => api.post(`${base}/jobs/${j.id}/retry`))}>重试</Button>}
    </List.Item>} /></Card>
    <Card title="检索原文"><Input.Search placeholder="输入关键词" maxLength={100} enterButton="检索" onSearch={(v) => setQuery(v.trim())} loading={results.isFetching} />
      <List dataSource={results.data || []} locale={{ emptyText: query ? '没有匹配原文，不会生成无依据答案' : '请输入关键词' }} renderItem={(r: any) => <List.Item>
        <Space direction="vertical"><strong>{r.title} · v{r.document_version} · 第{r.locator.line_start}–{r.locator.line_end}行</strong><pre style={{ whiteSpace: 'pre-wrap' }}>{r.content}</pre>
          <Button onClick={() => action.mutate(() => downloadBlob(api, `${base}/documents/${r.document_id}/download`, 'source.txt'))}>下载核对原文</Button></Space>
      </List.Item>} />
    </Card>
  </Space>;
}
