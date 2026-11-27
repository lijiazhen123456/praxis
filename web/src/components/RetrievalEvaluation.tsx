import { useState } from 'react';
import { Alert, Button, Card, Checkbox, InputNumber, List, Select, Space, Table } from 'antd';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useSpace } from '@/services/v0';
import { describeError } from '@/services/workbench';

type DocumentOption = { id: string; title: string; status: string; deleted_at?: string };
type ChunkOption = { id: string; position: number; preview: string };
type Metrics = { recall: number | null; reciprocal_rank: number | null; false_recall: boolean | null; chunk_ids: string[] };

export default function RetrievalEvaluation({ searchId, threshold, documents, review }: {
  searchId: string; threshold: number; documents: DocumentOption[];
  review?: { rerankId?: string; answerId?: string; support?: boolean[] };
}) {
  const { api, base, workspaceId } = useSpace();
  const [documentId, setDocumentId] = useState<string>();
  const [offset, setOffset] = useState(0);
  const [labels, setLabels] = useState<Record<string, string[]>>({});
  const [noAnswer, setNoAnswer] = useState(false);
  const [k, setK] = useState(5);
  const [category, setCategory] = useState<string>();
  const relevant = Object.values(labels).flat();
  // 标注来自资料片段列表，遗漏的相关片段也能纳入召回率分母。
  const chunks = useQuery({
    queryKey: ['evaluation-chunks', workspaceId, documentId, offset],
    enabled: !!documentId,
    queryFn: async () => (await api.get<ChunkOption[]>(`${base}/documents/${documentId}/evaluation-chunks`, { params: { offset } })).data,
  });
  const evaluate = useMutation({
    mutationFn: async () => (await api.post<{ id: string; report: { k: number; metrics: Record<string, Metrics> } }>(
      `${base}/search/runs/${searchId}/evaluation`,
      { relevant_chunk_ids: noAnswer ? [] : relevant, no_answer: noAnswer, k, min_similarity: threshold,
        category, rerank_id: review?.rerankId, answer_id: review?.answerId, citation_support: review?.support },
    )).data,
  });
  const names: Record<string, string> = {
    full_text_simple: 'PostgreSQL 全文检索（simple）',
    keyword: '关键词（分词）', vector: '向量（阈值）', baseline_hybrid: '改进前混合', hybrid: '当前混合',
    hybrid_top10: '混合（重排候选集）', rerank: '模型重排',
  };
  return <Card title="标注与检索评估">
    <Space direction="vertical" style={{ width: '100%' }}>
      <Select allowClear placeholder="选择评估场景" value={category} onChange={setCategory}
        options={['精确术语', '中文改写', '无答案', '冲突', '跨段', '追问'].map(value => ({ value, label: value }))} />
      {review?.rerankId && <span>本次评估包含已完成的模型重排。</span>}
      {review?.answerId && <span>本次评估包含人工引用评分。</span>}
      <Checkbox checked={noAnswer} onChange={e => setNoAnswer(e.target.checked)}>当前资料中没有答案</Checkbox>
      {!noAnswer && <>
        <Select placeholder="选择资料，标注相关片段" value={documentId} onChange={value => { setDocumentId(value); setOffset(0); }} style={{ width: '100%' }}
          options={documents.filter(d => d.status === 'ready' && !d.deleted_at).map(d => ({ value: d.id, label: d.title }))} />
        {documentId && <Checkbox.Group value={labels[documentId] || []} onChange={values => {
          const visible = new Set((chunks.data || []).slice(0, 100).map(item => item.id));
          setLabels(previous => ({
            ...previous,
            [documentId]: [...new Set([...(previous[documentId] || []).filter(id => !visible.has(id)), ...values])],
          }));
        }}>
          <List dataSource={(chunks.data || []).slice(0, 100)} renderItem={item => <List.Item>
            <Checkbox value={item.id}>片段 {item.position + 1} · {item.preview}</Checkbox>
          </List.Item>} />
        </Checkbox.Group>}
        {documentId && <Space>
          <Button disabled={offset === 0} onClick={() => setOffset(offset - 100)}>上一页</Button>
          <Button disabled={(chunks.data?.length ?? 0) <= 100} onClick={() => setOffset(offset + 100)}>下一页</Button>
        </Space>}
        <span>已标注 {relevant.length} 个片段</span>
      </>}
      <Space><span>评估前 K 名</span><InputNumber min={1} max={20} precision={0} value={k} onChange={value => setK(value ?? 5)} />
        <Button loading={evaluate.isPending} disabled={!noAnswer && !relevant.length} onClick={() => evaluate.mutate()}>保存评估</Button>
      </Space>
      {(chunks.error || evaluate.error) && <Alert type="error" message={describeError(chunks.error || evaluate.error)} />}
      {evaluate.data && <Table size="small" pagination={false} rowKey="name"
        dataSource={Object.entries(evaluate.data.report.metrics).map(([name, values]) => ({ name, ...values }))}
        columns={[
          { title: '检索方式', dataIndex: 'name', render: value => names[value] },
          { title: `Recall@${evaluate.data.report.k}`, dataIndex: 'recall', render: value => value?.toFixed(2) ?? '—' },
          { title: '倒数排名', dataIndex: 'reciprocal_rank', render: value => value?.toFixed(2) ?? '—' },
          { title: '无答案误召回', dataIndex: 'false_recall', render: value => value == null ? '—' : value ? '是' : '否' },
        ]} />}
    </Space>
  </Card>;
}
