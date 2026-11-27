import { useEffect, useRef, useState } from 'react';
import { Link, useLocation } from 'umi';
import { Alert, Button, Card, Checkbox, Form, Input, InputNumber, List, Modal, Popconfirm, Select, Space, Table, Tag, Upload } from 'antd';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { downloadBlob, useSpace } from '@/services/v0';
import KnowledgeAI from '@/components/KnowledgeAI';
import MarkdownReader, { isMarkdownFile, readMarkdown } from '@/components/MarkdownReader';
import { describeError } from '@/services/workbench';

const states: Record<string,string> = { queued: '排队', processing: '处理中', ready: '可检索', failed: '失败', deleting: '清理中', deleted: '正文已清理', succeeded: '成功' };
type DocumentPlan = { id: string; title: string; kind: 'exam' | 'career' };
type AnswerEntry = {
  id: string; search_id: string; threshold: number; question: string; status: string;
  previous_answer_id?: string;
};
type AnswerThread = {
  items: (AnswerEntry & { answer: { status: string; message?: string; claims?: { text: string }[] } })[];
  older_offset: number | null;
};
type EmbeddingRun = {
  id: string; status: string; vector_count: number; total_chunks?: number;
  config: { model: string }; error?: string; can_resume?: boolean; ambiguous_batch?: boolean;
};
type FileVersion = {
  revision: number; original_filename?: string; sha256: string; published_at?: string;
  job_status?: string;
};
const functionNames = { exam: '考试备战', career: '岗位成长' };
export default function KnowledgePage() {
  const location = useLocation();
  const incoming = location.state as { jobSearch?: string; jobQuestion?: string } | null;
  const { api, base, workspaceId, workspaces = [] } = useSpace();
  const canEdit = workspaces.find(space => space.id === workspaceId)?.role !== 'viewer';
  const copyTargets = workspaces.filter(space => space.id !== workspaceId && space.role !== 'viewer');
  const [copySource, setCopySource] = useState<{ id: string; title: string }>();
  const [destination, setDestination] = useState<string>();
  const [copyNotice, setCopyNotice] = useState('');
  const cache = useQueryClient();
  const [versionSource, setVersionSource] = useState<{ id: string; title: string }>();
  const [replacement, setReplacement] = useState<File>();
  const [versionNotice, setVersionNotice] = useState('');
  const versionsUrl = `${base}/documents/${versionSource?.id}/versions`;
  const versions = useQuery({
    queryKey: ['document-versions', workspaceId, versionSource?.id], enabled: !!versionSource,
    queryFn: async () => (await api.get<{ active_revision: number; items: FileVersion[] }>(versionsUrl)).data,
    refetchInterval: request => request.state.data?.items.some(item => ['queued', 'processing'].includes(item.job_status ?? '')) ? 2500 : false,
  });
  const activeFileRevision = versions.data?.active_revision;
  const updateFile = useMutation({
    mutationFn: async (operation: { file: File } | { restoredRevision: number }) => {
      if (!activeFileRevision) throw new Error('请先刷新版本信息');
      if ('file' in operation) {
        if (operation.file.size > 1024 ** 3) throw new Error('文件不能超过 1 GB');
        const data = new FormData();
        data.set('file', operation.file);
        data.set('expected_revision', String(activeFileRevision));
        return (await api.post<{ job_id?: string }>(versionsUrl, data, { timeout: 0 })).data;
      }
      return (await api.post<{ job_id?: string }>(`${versionsUrl}/${operation.restoredRevision}/restore`, {
        expected_revision: activeFileRevision,
      })).data;
    },
    onSuccess: result => {
      setReplacement(undefined);
      setVersionNotice(result.job_id ? '已排队。解析成功后自动切换原文和可检索内容。' : '当前原文已是这一版本。');
      void cache.invalidateQueries({ queryKey: ['document-versions', workspaceId, versionSource?.id] });
      void cache.invalidateQueries({ queryKey: ['jobs', workspaceId] });
    },
  });
  const copy = useMutation({
    mutationFn: async ({ documentId, targetId }: { documentId: string; targetId: string }) =>
      (await api.post<{ duplicate: boolean }>(`${base}/documents/${documentId}/copy`, {
        destination_workspace_id: targetId,
      }, { timeout: 0 })).data,
    onSuccess: (result, { targetId }) => {
      const name = copyTargets.find(space => space.id === targetId)?.name ?? '目标空间';
      setCopyNotice(result.duplicate ? `${name}已有相同内容的资料。` : `资料已复制到${name}，正在目标空间排队解析。`);
      setCopySource(undefined);
      void cache.invalidateQueries({ queryKey: ['documents', targetId] });
      void cache.invalidateQueries({ queryKey: ['jobs', targetId] });
    },
  });
  const [view, setView] = useState<'library' | 'search' | 'jobs'>(incoming?.jobSearch || incoming?.jobQuestion ? 'search' : 'library');
  const [file, setFile] = useState<File>();
  const [sourceKind, setSourceKind] = useState('all');
  const [sourcePlan, setSourcePlan] = useState('all');
  const [reader, setReader] = useState<{ key: string; filename: string; load: () => Promise<string> }>();
  const readerCard = useRef<HTMLDivElement>(null);
  const [form] = Form.useForm();
  const [query, setQuery] = useState(incoming?.jobSearch ?? '');
  const [embeddingDocument, setEmbeddingDocument] = useState<{ id: string; workspaceId: string }>();
  const embeddingRuns = useQuery({
    queryKey: ['embedding-runs', workspaceId, embeddingDocument?.id],
    enabled: view === 'jobs' && embeddingDocument?.workspaceId === workspaceId,
    queryFn: async () => (await api.get<EmbeddingRun[]>(`${base}/documents/${embeddingDocument?.id}/embeddings`)).data,
    refetchInterval: query => query.state.data?.some(run => ['running', 'queued'].includes(run.status)) ? 2500 : false,
  });
  const [previousAnswer, setPreviousAnswer] = useState<{ id: string; workspaceId: string }>();
  const previousAnswerId = previousAnswer?.workspaceId === workspaceId ? previousAnswer?.id : undefined;
  const [question, setQuestion] = useState(incoming?.jobQuestion ?? '');
  const [consent, setConsent] = useState(false);
  const [threshold, setThreshold] = useState(0.35);
  const [searchId, setSearchId] = useState<string>();
  const [historyOffset, setHistoryOffset] = useState(0);
  const [openedAnswer, setOpenedAnswer] = useState<{ id: string; workspaceId: string }>();
  const [thread, setThread] = useState<{ id: string; workspaceId: string; offset: number }>();
  const answerHistory = useQuery({
    queryKey: ['knowledge-answers', workspaceId, historyOffset],
    queryFn: async () => (await api.get<AnswerEntry[]>(`${base}/search/answers`, { params: { offset: historyOffset } })).data,
  });
  const threadResult = useQuery({
    queryKey: ['knowledge-answers', workspaceId, 'thread', thread?.id, thread?.offset],
    enabled: view === 'search' && thread?.workspaceId === workspaceId,
    queryFn: async () => (await api.get<AnswerThread>(`${base}/search/answers/${thread?.id}/thread`, {
      params: { offset: thread?.offset },
    })).data,
  });
  const reviewKey = `${workspaceId}:${searchId}:${threshold}`;
  const [pendingRequest, setPendingRequest] = useState<{id: string; query: string; previousAnswerId?: string}>();
  // 轮询读取作业状态，模型调用仅由后台 worker 发起。
  const natural = useQuery({ queryKey: ['natural-search', workspaceId, searchId, threshold], enabled: !!searchId,
    queryFn: async () => (await api.get<any>(`${base}/search/runs/${searchId}`, { params: { min_similarity: threshold } })).data,
    refetchInterval: (q) => ['queued', 'running'].includes(q.state.data?.status) ? 1500 : false });
  const submitSearch = useMutation({ mutationFn: async () => {
    const text = question.trim();
    // 提交响应丢失时复用同一请求 ID，避免同一查询重复计费。
    const request = pendingRequest?.query === text && pendingRequest.previousAnswerId === previousAnswerId ? pendingRequest : { id: crypto.randomUUID(), query: text, previousAnswerId };
    setPendingRequest(request);
    return (await api.post<any>(`${base}/search/runs`, { request_id: request.id, query: request.query, previous_answer_id: request.previousAnswerId, consent_external_processing: consent })).data;
  }, onSuccess: (run) => { setSearchId(run.id); setOpenedAnswer(undefined); setPendingRequest(undefined); setPreviousAnswer(undefined); } });

  const jobs = useQuery({
    queryKey: ['jobs', workspaceId],
    queryFn: async () => (await api.get<any[]>(`${base}/jobs`)).data,
    refetchInterval: (query) => query.state.data?.some(job =>
      job.status === 'queued' || job.status === 'processing') ? 3000 : false,
  });
  const hasActiveJobs = jobs.data?.some(job => job.status === 'queued' || job.status === 'processing') ?? false;
  const docs = useQuery({
    queryKey: ['documents', workspaceId],
    queryFn: async () => (await api.get<any[]>(`${base}/documents`)).data,
    refetchInterval: hasActiveJobs ? 3000 : false,
  });
  const previouslyActive = useRef(false);
  useEffect(() => {
    // 作业先于资料列表停止轮询时，补刷一次资料以显示最终状态。
    if (previouslyActive.current && !hasActiveJobs) {
      void cache.invalidateQueries({ queryKey: ['documents', workspaceId] });
      void cache.invalidateQueries({ queryKey: ['document-versions', workspaceId] });
      void cache.invalidateQueries({ queryKey: ['evaluation-chunks', workspaceId] });
      void cache.invalidateQueries({ queryKey: ['natural-search', workspaceId] });
      void cache.invalidateQueries({ queryKey: ['knowledge-ai', workspaceId] });
      void cache.invalidateQueries({ queryKey: ['knowledge-answers', workspaceId] });
    }
    previouslyActive.current = hasActiveJobs;
  }, [cache, hasActiveJobs, workspaceId]);
  const results = useQuery({ queryKey: ['search', workspaceId, query], enabled: !!query,
    queryFn: async () => (await api.get<any[]>(`${base}/search`, { params: { q: query } })).data, refetchInterval: query ? 3000 : false });
  const action = useMutation({ mutationFn: async (operation: () => Promise<unknown>) => operation(), onSuccess: async () => { await cache.invalidateQueries(); } });
  async function saveMarkdownCopy(copy: File) {
    const data = new FormData();
    data.set('file', copy);
    data.set('title', copy.name.replace(/\.md$/i, '').slice(0, 100));
    await api.post(`${base}/documents`, data, { timeout: 0 });
    await cache.invalidateQueries({ queryKey: ['documents', workspaceId] });
    await cache.invalidateQueries({ queryKey: ['jobs', workspaceId] });
  }
  function openAnswer(item: AnswerEntry) {
    setSearchId(item.search_id);
    setThreshold(item.threshold);
    setOpenedAnswer({ id: item.id, workspaceId });
    setPreviousAnswer(undefined);
    setConsent(false);
    setPendingRequest(undefined);
  }
  const documentPlans = new Map<string, DocumentPlan>();
  for (const document of docs.data ?? []) {
    for (const plan of (document.learning_plans ?? []) as DocumentPlan[]) documentPlans.set(plan.id, plan);
  }
  const visibleDocuments = (docs.data ?? []).filter(document => {
    const plans: DocumentPlan[] = document.learning_plans ?? [];
    if (sourceKind === 'unlinked') return !plans.length;
    return sourceKind === 'all' && sourcePlan === 'all' || plans.some(plan =>
      (sourceKind === 'all' || plan.kind === sourceKind) && (sourcePlan === 'all' || plan.id === sourcePlan));
  });
  return <main className="mission-stack knowledge-workspace">
    <header className="loop-header">
      <div className="loop-header-copy"><h1>知识库</h1><p className="loop-subtitle">按功能和计划查找资料、阅读原文与检索知识点。</p></div>
    </header>
    <nav className="mission-segmented" aria-label="知识库视图">
      <button type="button" onClick={() => setView('library')} aria-pressed={view === 'library'}>资料与阅读</button>
      <button type="button" onClick={() => setView('search')} aria-pressed={view === 'search'}>检索与问答</button>
      <button type="button" onClick={() => setView('jobs')} aria-pressed={view === 'jobs'}>处理状态</button>
    </nav>
    {(action.error || docs.error || jobs.error || results.error) && <Alert type="error" message={describeError(action.error || docs.error || jobs.error || results.error)} />}
    {!canEdit && <Alert type="info" message="当前空间为只读，可阅读、下载和检索原文。" />}
    {copyNotice && <Alert type="success" message={copyNotice} closable onClose={() => setCopyNotice('')} />}
    <Modal title="复制资料到空间" open={!!copySource} okText="确认复制" cancelText="取消"
      confirmLoading={copy.isPending} okButtonProps={{ disabled: !destination }}
      onCancel={() => { if (!copy.isPending) setCopySource(undefined); }}
      onOk={() => { if (copySource && destination) copy.mutate({ documentId: copySource.id, targetId: destination }); }}>
      <p>{copySource?.title}的原文将复制到目标空间，目标空间成员可以阅读。副本会独立解析和管理。</p>
      {copy.error && <Alert type="error" message={describeError(copy.error)} />}
      <Select aria-label="目标空间" placeholder="选择可编辑的目标空间" value={destination} onChange={setDestination}
        style={{ width: '100%' }} options={copyTargets.map(space => ({ value: space.id, label: space.name }))} />
    </Modal>
    <Modal title={`原文版本${versionSource ? ` · ${versionSource.title}` : ''}`} open={!!versionSource} footer={null}
      onCancel={() => { if (!updateFile.isPending) setVersionSource(undefined); }}>
      {versionNotice && <Alert type="success" message={versionNotice} />}
      {(versions.error || updateFile.error) && <Alert type="error" message={describeError(versions.error || updateFile.error)} />}
      {canEdit && activeFileRevision && <Space wrap style={{ margin: '12px 0' }}>
        <Upload accept=".txt,.md,.doc,.docx,.pdf" maxCount={1} disabled={updateFile.isPending}
          beforeUpload={file => { setReplacement(file); return false; }} onRemove={() => setReplacement(undefined)}
          fileList={replacement ? [{ uid: 'replacement', name: replacement.name, status: 'done' }] : []}>
          <Button>选择更新文件</Button>
        </Upload>
        <Button type="primary" disabled={!replacement} loading={updateFile.isPending}
          onClick={() => { if (replacement) updateFile.mutate({ file: replacement }); }}>上传新版本</Button>
      </Space>}
      <List loading={versions.isFetching} dataSource={versions.data?.items} renderItem={item => {
        const active = activeFileRevision === item.revision;
        return <List.Item actions={item.published_at ? [<Button key="download"
          onClick={() => action.mutate(() => downloadBlob(api, `${versionsUrl}/${item.revision}/download`, 'source.txt'))}>下载</Button>,
          ...(!active && canEdit ? [<Popconfirm key="restore" title="将这份历史原文作为新版本重新解析？"
            onConfirm={() => updateFile.mutate({ restoredRevision: item.revision })}>
            <Button disabled={updateFile.isPending}>恢复为当前版本</Button>
          </Popconfirm>] : []),
        ] : []}>
          <List.Item.Meta title={`v${item.revision} · ${item.original_filename || '原始资料'}`}
            description={<Tag>{active ? '当前版本' : item.published_at ? '历史版本' : states[item.job_status ?? ''] ?? '待解析'}</Tag>} />
        </List.Item>;
      }} />
    </Modal>
    <section className="knowledge-view" hidden={view !== 'library'}>
    {canEdit && <Card title="导入资料"><Form form={form} layout="inline" onFinish={(values) => action.mutate(async () => {
      if (!file) throw new Error('请选择文件');
      if (file.size > 1024 ** 3) throw new Error('文件不能超过 1 GB');
      const data = new FormData(); data.append('file', file); data.append('title', values.title);
      await api.post(`${base}/documents`, data, { timeout: 0 }); form.resetFields(); setFile(undefined);
    })}>
      <Form.Item name="title" label="标题" rules={[{ required: true, whitespace: true }]}><Input maxLength={100} /></Form.Item>
      <Upload accept=".txt,.md,.doc,.docx,.pdf" maxCount={1} beforeUpload={(f) => { setFile(f); if (!form.getFieldValue('title')) form.setFieldValue('title', f.name.replace(/\.[^.]+$/, '').slice(0, 100)); return false; }} onRemove={() => setFile(undefined)}
        fileList={file ? [{ uid: 'current', name: file.name, status: 'done' }] : []}><Button>选择资料</Button></Upload>
      <Button type="primary" htmlType="submit" disabled={!file} loading={action.isPending}>上传</Button>
    </Form><p style={{ marginTop: 12 }}>单份文件最多 1 GB。扫描版 PDF 会在后台尝试简体中文和英文 OCR，可在处理状态中查看结果。</p></Card>}
    <Card ref={readerCard} title="Markdown 阅读与编辑" extra={reader && <Button onClick={() => setReader(undefined)}>关闭文档</Button>}>
      <label>打开已下载的 Markdown <input type="file" accept=".md,.markdown" onChange={event => {
        const local = event.target.files?.[0];
        if (local) setReader({ key: crypto.randomUUID(), filename: local.name, load: () => readMarkdown(local) });
        event.target.value = '';
      }} /></label>
      {reader && <MarkdownReader key={reader.key} filename={reader.filename} load={reader.load} saveCopy={canEdit ? saveMarkdownCopy : undefined} />}
    </Card>
    <Card title="资料目录" extra={<span>{visibleDocuments.length} 份资料</span>}>
    <div className="flex flex-wrap gap-3 mb-4">
      <Select aria-label="按所属功能筛选" value={sourceKind} style={{ minWidth: 136 }} onChange={value => { setSourceKind(value); setSourcePlan('all'); }}
        options={[{ value: 'all', label: '全部功能' }, { value: 'exam', label: '考试备战' }, { value: 'career', label: '岗位成长' }, { value: 'unlinked', label: '未关联计划' }]} />
      <Select aria-label="按所属计划筛选" value={sourcePlan} disabled={sourceKind === 'unlinked'} style={{ minWidth: 180 }} onChange={setSourcePlan}
        options={[{ value: 'all', label: '全部计划' }, ...[...documentPlans.values()].filter(plan => sourceKind === 'all' || plan.kind === sourceKind).map(plan => ({ value: plan.id, label: plan.title }))]} />
    </div>
    <Table<any> rowKey="id" size="middle" scroll={{ x: 960 }} dataSource={visibleDocuments} columns={[
      { title: '标题', dataIndex: 'title', render: (title, d) => <>{title}{d.copy_origin && <Tag>空间副本</Tag>}</> },
      { title: '所属功能', render: (_, d) => {
        const kinds = new Set((d.learning_plans ?? []).map((plan: DocumentPlan) => plan.kind)) as Set<DocumentPlan['kind']>;
        return kinds.size ? [...kinds].map(kind => <Tag key={kind}>{functionNames[kind]}</Tag>) : '独立资料';
      } },
      { title: '所属计划', render: (_, d) => (d.learning_plans as DocumentPlan[] | undefined)?.length
        ? <div className="flex flex-wrap gap-2">{(d.learning_plans as DocumentPlan[]).map(plan => <Link key={plan.id} to={`/${plan.kind}?plan=${plan.id}`}>{plan.title}</Link>)}</div>
        : '未关联' },
      { title: '原始文件名', dataIndex: 'original_filename', render: (value) => value || '未记录' }, { title: '状态', dataIndex: 'status', render: (v) => states[v] || v },
      { title: '原文版本', dataIndex: 'file_revision', render: revision => `v${revision ?? 1}` }, { title: '操作', render: (_, d) => <Space wrap>
        {!d.deleted_at && <><Button onClick={() => action.mutate(() => downloadBlob(api, `${base}/documents/${d.id}/download`, 'source.txt'))}>原文</Button>
          <Button onClick={() => {
            setReplacement(undefined); setVersionNotice(''); updateFile.reset(); setVersionSource({ id: d.id, title: d.title });
          }}>版本</Button>
          {isMarkdownFile(d.original_filename) && <Button onClick={() => {
            setReader({
              key: d.id, filename: d.original_filename,
              load: async () => readMarkdown((await api.get<Blob>(`${base}/documents/${d.id}/download`, { responseType: 'blob' })).data),
            });
            readerCard.current?.scrollIntoView({ block: 'start' });
          }}>阅读 Markdown</Button>}
          {canEdit && copyTargets.length > 0 && <Button onClick={() => {
            setDestination(undefined); copy.reset(); setCopyNotice(''); setCopySource({ id: d.id, title: d.title });
          }}>复制到空间</Button>}
          {canEdit && <><Button loading={action.isPending} onClick={() => action.mutate(() => api.post(`${base}/documents/${d.id}/reparse`))}>重新解析</Button>
          <Popconfirm title="将本资料正文发送至已配置的Embedding供应商，可能产生费用。确认向量化？" onConfirm={() => action.mutate(async () => {
            await api.post(`${base}/documents/${d.id}/embeddings`, { consent_external_processing: true });
            setEmbeddingDocument({ id: d.id, workspaceId }); setView('jobs');
          })}><Button disabled={d.status !== 'ready'}>向量化</Button></Popconfirm></>}
          <Button onClick={() => { setEmbeddingDocument({ id: d.id, workspaceId }); setView('jobs'); }}>向量状态</Button>
          {canEdit && <Popconfirm title="删除后原文和检索片段将清理，历史引用失效，是否继续？" onConfirm={() => action.mutate(() => api.delete(`${base}/documents/${d.id}`))}><Button danger>删除</Button></Popconfirm>}</>}
      </Space> },
    ]} />
    </Card>
    </section>
    <section className="knowledge-view" hidden={view !== 'jobs'}>
    <Card title="向量作业">
      {embeddingRuns.error && <Alert type="error" message={describeError(embeddingRuns.error)} />}
      <List loading={embeddingRuns.isFetching} dataSource={embeddingDocument?.workspaceId === workspaceId ? embeddingRuns.data : []}
        renderItem={run => <List.Item actions={canEdit && run.can_resume && embeddingDocument?.workspaceId === workspaceId ? [
          <Popconfirm key="resume" title={run.ambiguous_batch
            ? '上一批结果未知，可能已经计费。确认已核对账单，并允许重发这一批？'
            : '继续将未完成的片段发送给模型，可能产生费用。'} onConfirm={() => action.mutate(() =>
              api.post(`${base}/documents/${embeddingDocument.id}/embeddings/${run.id}/resume`, {
                consent_external_processing: true, acknowledge_unknown_batch: !!run.ambiguous_batch,
              }))}>
            <Button loading={action.isPending}>从断点继续</Button>
          </Popconfirm>,
        ] : []}>
          {states[run.status] || run.status} · {run.vector_count}{run.total_chunks != null ? ` / ${run.total_chunks}` : ''} 个片段 · {run.config.model}
          {run.error && <p>{run.error}</p>}
        </List.Item>} />
    </Card>
    <Card title="处理任务"><List dataSource={jobs.data} renderItem={(j: any) => <List.Item>
      <Space direction="vertical"><span>{states[j.status] || j.status} · {j.id}</span>{j.error && <span>{j.error}</span>}</Space>
      {canEdit && j.status === 'failed' && <Button loading={action.isPending} onClick={() => action.mutate(() => api.post(`${base}/jobs/${j.id}/retry`))}>重试</Button>}
    </List.Item>} /></Card>
    </section>
    <section className="knowledge-view" hidden={view !== 'search'}>
    {canEdit && <Card title="自然语言混合检索"><Space direction="vertical" style={{ width: '100%' }}>
      <Space><span>最低向量相似度</span><InputNumber min={-1} max={1} step={0.05} value={threshold} onChange={value => setThreshold(value ?? 0.35)} /></Space>
      {previousAnswerId && <Alert message="有指代的追问会结合上一轮主题重新检索。生成回答时再使用上一轮摘要。" action={<Button onClick={() => setPreviousAnswer(undefined)}>取消追问</Button>} />}
      <Input.TextArea value={question} maxLength={previousAnswerId ? 285 : 500} onChange={(e) => setQuestion(e.target.value)} placeholder="描述你想查找的内容，返回相关原文片段" />
      <Checkbox checked={consent} onChange={(e) => setConsent(e.target.checked)}>同意将查询文字发送至Embedding供应商，可能产生费用</Checkbox>
      <Button type="primary" aria-label="混合检索" disabled={!consent || !question.trim() || ['queued', 'running'].includes(natural.data?.status)} loading={submitSearch.isPending} onClick={() => submitSearch.mutate()}>混合检索</Button>
      {(submitSearch.error || natural.error) && <Alert type="error" message={describeError(submitSearch.error || natural.error)} />}
      {natural.data && <Alert type={natural.data.status === 'ready' ? 'success' : 'info'} message={`${natural.data.status} · ${natural.data.error || '查询作业'}`} description={natural.data.usage ? `用量：${JSON.stringify(natural.data.usage)}` : '用量尚未知；不自动重试模型调用'} />}
      {natural.data?.status === 'ready' && <List dataSource={natural.data.retrieval?.items || []} locale={{ emptyText: '没有可用资料片段' }} renderItem={(r: any) => <List.Item><Space direction="vertical"><strong>{r.title} · v{r.document_version} · 第{r.locator.line_start}–{r.locator.line_end}行</strong><span>关键词排名：{r.ranks.keyword || '未命中'}；向量排名：{r.ranks.vector || '未命中'}</span><pre style={{ whiteSpace: 'pre-wrap' }}>{r.content}</pre><Button onClick={() => action.mutate(() => downloadBlob(api, `${base}/documents/${r.document_id}/download`, 'source.txt'))}>下载核对原文</Button></Space></List.Item>} />}
    </Space></Card>}
    <Card title="问答历史" extra={<Button onClick={() => answerHistory.refetch()}>刷新</Button>}>
      {answerHistory.error && <Alert type="error" message={describeError(answerHistory.error)} />}
      <List dataSource={answerHistory.data?.slice(0, 20)} renderItem={item => <List.Item
        actions={[
          <Button key="open" onClick={() => openAnswer(item)}>查看回答</Button>,
          <Button key="thread" onClick={() => setThread({ id: item.id, workspaceId, offset: 0 })}>查看会话</Button>,
        ]}>{item.previous_answer_id ? '追问 · ' : ''}{item.question}</List.Item>} />
      <Space>
        <Button disabled={!historyOffset} onClick={() => setHistoryOffset(historyOffset - 20)}>上一页</Button>
        <Button disabled={(answerHistory.data?.length ?? 0) < 21} onClick={() => setHistoryOffset(historyOffset + 20)}>下一页</Button>
      </Space>
    </Card>
    {thread?.workspaceId === workspaceId && <Card title="会话轮次"
      extra={<Button onClick={() => setThread(undefined)}>关闭会话</Button>}>
      {threadResult.error && <Alert type="error" message={describeError(threadResult.error)} />}
      <List loading={threadResult.isFetching} dataSource={threadResult.data?.items} renderItem={item => <List.Item
        actions={item.answer.status === 'ready' ? [<Button key="open" onClick={() => openAnswer(item)}>查看引用</Button>] : []}>
        <div><strong>{item.question}</strong>
          {item.answer.claims?.length ? <ul>{item.answer.claims.map((claim, index) =>
            <li key={index}>{claim.text}</li>)}</ul> : <p>{item.answer.message || states[item.answer.status] || '暂无回答'}</p>}
        </div>
      </List.Item>} />
      <Space>
        <Button disabled={thread.offset === 0 || threadResult.isFetching}
          onClick={() => setThread({ ...thread, offset: Math.max(0, thread.offset - 10) })}>较新轮次</Button>
        <Button disabled={threadResult.data?.older_offset == null || threadResult.isFetching}
          onClick={() => {
            const offset = threadResult.data?.older_offset;
            if (offset != null) setThread({ ...thread, offset });
          }}>更早轮次</Button>
      </Space>
    </Card>}
    {canEdit && searchId && natural.data?.status === 'ready' && <>
      <KnowledgeAI key={`ai-${reviewKey}-${openedAnswer?.id ?? ''}`} searchId={searchId} threshold={threshold}
        initialAnswerId={openedAnswer?.workspaceId === workspaceId ? openedAnswer.id : undefined}
        onFollowup={id => { setPreviousAnswer({ id, workspaceId }); setQuestion(''); setConsent(false); }} />
    </>}
    <Card title="检索原文"><Input.Search placeholder="输入关键词" maxLength={100} enterButton="检索" onSearch={(v) => setQuery(v.trim())} loading={results.isFetching} />
      <List dataSource={results.data || []} locale={{ emptyText: query ? '没有匹配原文，不会生成无依据答案' : '请输入关键词' }} renderItem={(r: any) => <List.Item>
        <Space direction="vertical"><strong>{r.title} · v{r.document_version} · 第{r.locator.line_start}–{r.locator.line_end}行</strong><pre style={{ whiteSpace: 'pre-wrap' }}>{r.content}</pre>
          <Button onClick={() => action.mutate(() => downloadBlob(api, `${base}/documents/${r.document_id}/download`, 'source.txt'))}>下载核对原文</Button></Space>
      </List.Item>} />
    </Card>
    </section>
  </main>;
}
