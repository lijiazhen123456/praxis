import { useState } from 'react';
import { Alert, Button, Card, Checkbox, List, Select, Space } from 'antd';
import { useMutation, useQuery } from '@tanstack/react-query';
import { downloadBlob, useSpace } from '@/services/v0';
import { describeError } from '@/services/workbench';

type Mode = 'rerank' | 'answer';
type Source = { chunk_id: string; document_id: string; title: string; document_version: number; locator: { line_start: number; line_end: number; pdf_page?: number; pdf_location?: { page: number; page_line: number; bbox?: number[]; bbox_unit?: string }; word_location?: { headings: string[]; paragraph: number; table?: number; row?: number; column?: number; table_headers?: string[] } }; content: string };
type Run = {
  id?: string; status: string; mode?: Mode; message?: string;
  items?: Source[]; claims?: { text: string; quote: string; citation: Source; confidence?: number | null; support_status?: string }[];
  conclusion?: string; citation_numbers?: number[]; risk_level?: string; confidence?: number;
  workflow_steps?: Record<string, unknown>[]; resumable?: boolean;
  structured_output?: { attempts: number; successes: number; success_rate: number | null };
};
const active = (run?: Run) => run?.status === 'queued' || run?.status === 'running';

function citationLocation(source: Source) {
  const pdf = source.locator.pdf_location;
  if (pdf) return `PDF 第 ${pdf.page} 页 · 提取文本第 ${pdf.page_line} 行` +
    (pdf.bbox ? ` · 区域 [${pdf.bbox.join(', ')}]（渲染图像像素）` : '');
  if (source.locator.pdf_page) return `PDF 第 ${source.locator.pdf_page} 页`;
  const word = source.locator.word_location;
  if (!word) return `第 ${source.locator.line_start}–${source.locator.line_end} 行`;
  const location = word.table ? `表 ${word.table} · 第 ${word.row} 行第 ${word.column} 列` : `段落 ${word.paragraph}`;
  return [...word.headings, location].join(' › ');
}

export default function KnowledgeAI({ searchId, threshold, onFollowup, onReview, initialAnswerId }: {
  searchId: string; threshold: number; onFollowup?: (id: string) => void;
  initialAnswerId?: string;
  onReview?: (value: { rerankId?: string; answerId?: string; support?: boolean[] }) => void;
}) {
  const { api, base, workspaceId } = useSpace();
  const [consent, setConsent] = useState(false);
  const [workflow, setWorkflow] = useState(false);
  const [rerank, setRerank] = useState<Run>();
  const [answer, setAnswer] = useState<Run | undefined>(() =>
    initialAnswerId ? { id: initialAnswerId, status: 'loading' } : undefined);
  const [support, setSupport] = useState<Record<number, boolean>>({});
  const [pending, setPending] = useState<{ id: string; mode: Mode; rerankId?: string; workflow: boolean }>();
  const poll = (run?: Run) => ({
    queryKey: ['knowledge-ai', workspaceId, run?.id],
    enabled: !!run?.id,
    queryFn: async () => (await api.get<Run>(`${base}/search/ai/${run?.id}`)).data,
    refetchInterval: (query: { state: { data?: Run } }) => active(query.state.data ?? run) ? 1500 : false,
  });
  const ranking = useQuery(poll(rerank));
  const response = useQuery(poll(answer));
  const ranked = ranking.data ?? rerank;
  const answered = response.data ?? answer;
  const submit = useMutation({
    mutationFn: async (mode: Mode) => {
      const useWorkflow = mode === 'answer' && workflow;
      const rerankId = mode === 'answer' && !useWorkflow && ranked?.status === 'ready' ? ranked.id : undefined;
      // 重试相同操作时复用请求 ID。问答可使用已完成的重排顺序。
      const request = pending?.mode === mode && pending.rerankId === rerankId && pending.workflow === useWorkflow
        ? pending : { id: crypto.randomUUID(), mode, rerankId, workflow: useWorkflow };
      setPending(request);
      return (await api.post<Run>(`${base}/search/runs/${searchId}/ai`, {
        request_id: request.id, mode, min_similarity: threshold,
        consent_external_processing: consent, rerank_id: rerankId, workflow: useWorkflow,
      })).data;
    },
    onSuccess: (run, mode) => {
      setPending(undefined);
      onReview?.(mode === 'answer' && !run.workflow_steps && ranked?.status === 'ready' ? { rerankId: ranked.id } : {});
      if (mode === 'rerank') setRerank(run);
      else { setAnswer(run); setSupport({}); }
    },
  });
  const resume = useMutation({
    mutationFn: async (id: string) => (await api.post<Run>(`${base}/search/ai/${id}/resume`, {
      consent_external_processing: consent,
    })).data,
    onSuccess: (run) => {
      setAnswer(run);
      void response.refetch();
    },
  });
  const download = useMutation({ mutationFn: (id: string) => downloadBlob(api, `${base}/documents/${id}/download`, 'source.txt') });
  const disabled = !consent || submit.isPending || resume.isPending || active(ranked) || active(answered);
  const error = submit.error || resume.error || ranking.error || response.error || download.error;
  const status = (run: Run) => run.message || ({ queued: '排队中', running: '处理中', ready: '已完成' }[run.status] ?? run.status);
  return <Card title="模型重排与带引用问答">
    <Space direction="vertical" style={{ width: '100%' }}>
      <Checkbox checked={consent} onChange={e => setConsent(e.target.checked)}>同意将查询与候选原文发送给聊天模型，可能产生费用</Checkbox>
      <Checkbox checked={workflow} onChange={e => setWorkflow(e.target.checked)}>使用工具调用与自检工作流</Checkbox>
      <Space>
        <Button disabled={disabled} onClick={() => submit.mutate('rerank')}>模型重排</Button>
        <Button type="primary" disabled={disabled} onClick={() => submit.mutate('answer')}>生成带引用回答</Button>
      </Space>
      {error && <Alert type="error" message={describeError(error)} />}
      {ranked && <Alert type="info" message={`重排 · ${status(ranked)}`} />}
      {ranked?.items && <List dataSource={ranked.items} renderItem={(item, index) =>
        <List.Item>{index + 1}. {item.title} · 第 {item.locator.line_start}–{item.locator.line_end} 行</List.Item>} />}
      {onReview && ranked?.status === 'ready' && <Button onClick={() => onReview?.({ rerankId: ranked.id })}>将重排加入评估</Button>}
      {answered && <Alert type="info" message={`问答 · ${status(answered)}`} />}
      {answered?.resumable && answered.id && <Button disabled={disabled} onClick={() => resume.mutate(answered.id!)}>
        从断点恢复（可能再次产生模型费用）
      </Button>}
      {answered?.conclusion && <p>{answered.conclusion}</p>}
      {answered?.risk_level && <span>风险 {answered.risk_level} · 模型置信度 {answered.confidence}</span>}
      {answered?.structured_output && <span>
        结构解析成功 {answered.structured_output.successes}/{answered.structured_output.attempts}
      </span>}
      {answered?.workflow_steps && <details>
        <summary>工具调用与状态流转</summary>
        <pre style={{ whiteSpace: 'pre-wrap' }}>{JSON.stringify(answered.workflow_steps, null, 2)}</pre>
      </details>}
      {answered?.status === 'ready' && answered.id && onFollowup &&
        <Button onClick={() => onFollowup(answered.id!)}>基于此回答继续追问</Button>}
      {answered?.claims && <List dataSource={answered.claims} renderItem={(claim, index) => <List.Item>
        <Space direction="vertical">
          <span>{claim.text}</span>
          {claim.support_status === 'low_confidence' && <Alert type="warning" message="模型自评置信度较低，请核对原文" />}
          {claim.support_status === 'needs_review' && <Alert type="info" message="引文已定位，陈述的支持程度待人工核对" />}
          <blockquote>{claim.quote}</blockquote>
          {claim.citation.locator.word_location?.table_headers?.map((header, row) =>
            <span key={row}>表头 {header}</span>)}
          <Button type="link" onClick={() => download.mutate(claim.citation.document_id)}>
            {claim.citation.title} · v{claim.citation.document_version} · {citationLocation(claim.citation)}
          </Button>
          {onReview && <Select aria-label={`陈述 ${index + 1} 的引用支持评分`} placeholder="原文是否支持陈述"
            value={support[index]} onChange={value => {
              setSupport(previous => ({ ...previous, [index]: value }));
              onReview?.({ rerankId: !answered.workflow_steps && ranked?.status === 'ready' ? ranked.id : undefined });
            }}
            options={[{ value: true, label: '支持' }, { value: false, label: '不支持' }]} />}
        </Space>
      </List.Item>} />}
      {onReview && !!answered?.claims?.length && <Button disabled={Object.keys(support).length !== answered.claims.length}
        onClick={() => onReview?.({
          rerankId: !answered.workflow_steps && ranked?.status === 'ready' ? ranked.id : undefined,
          answerId: answered.id, support: answered.claims?.map((_, index) => support[index]),
        })}>将引用评分加入评估</Button>}
    </Space>
  </Card>;
}
