import { useState } from 'react';
import { Alert, Button, Card, Form, Input, Space, Table, Typography, Upload } from 'antd';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSpace } from '@/services/v0';
import { describeError } from '@/services/workbench';

const sample = [{ case_id: 'V0-01', requirement: 'F02', input: '10小时、20%缓冲', expected: '最多480分钟承诺', actual: '待执行后填写', status: 'na', reason: '尚未执行', critical: false }];
export default function EvaluationsPage() {
  const { api, base, workspaceId } = useSpace();
  const cache = useQueryClient();
  const [file, setFile] = useState<File>();
  const [selected, setSelected] = useState<any>();
  const evaluations = useQuery({ queryKey: ['evaluations', workspaceId], queryFn: async () => (await api.get<any[]>(`${base}/evaluations`)).data });
  const action = useMutation({ mutationFn: async (values: any) => {
    if (file) { const data = new FormData(); data.append('file', file); data.append('title', values.title); data.append('dataset_version', values.dataset_version); return (await api.post(`${base}/evaluations/import`, data)).data; }
    return (await api.post(`${base}/evaluations`, { title: values.title, dataset_version: values.dataset_version, cases: JSON.parse(values.cases) })).data;
  }, onSuccess: async (data) => { setSelected(data); await cache.invalidateQueries(); } });
  return <Space direction="vertical" size="large" style={{ width: '100%' }}>
    <Alert type="info" message="V0手工评估：逐题记录输入、预期、实际与理由。关键用例未通过（包括未执行）阻止放行，不用均分掩盖安全失败。" />
    {(action.error || evaluations.error) && <Alert type="error" message={describeError(action.error || evaluations.error)} />}
    <Card title="保存评估报告"><Form layout="vertical" initialValues={{ dataset_version: 'v0-cases-v1', cases: JSON.stringify(sample, null, 2) }} onFinish={(values) => action.mutate(values)}>
      <Form.Item name="title" label="报告标题" rules={[{ required: true, whitespace: true }]}><Input maxLength={100} /></Form.Item>
      <Form.Item name="dataset_version" label="用例集版本" rules={[{ required: true }]}><Input maxLength={100} /></Form.Item>
      <Upload accept=".json,.csv" maxCount={1} beforeUpload={(f) => { setFile(f); return false; }} onRemove={() => setFile(undefined)}><Button>导入JSON/CSV（可选）</Button></Upload>
      {!file && <Form.Item name="cases" label="逐题结果JSON" rules={[{ required: true }]}><Input.TextArea rows={12} /></Form.Item>}
      <Button htmlType="submit" type="primary" loading={action.isPending}>校验并保存报告</Button>
    </Form></Card>
    <Table<any> rowKey="id" dataSource={evaluations.data} columns={[
      { title: '报告', dataIndex: 'title' }, { title: '用例版本', dataIndex: 'dataset_version' },
      { title: '通过 / 已执行', render: (_, r) => r.report.metrics ? `Recall@${r.report.k} 检索评估` : `${r.report.passed} / ${r.report.evaluated}` },
      { title: '放行', render: (_, r) => r.report.metrics ? '检索对照' : r.report.release_allowed ? '通过当前用例门禁' : '不放行' },
      { title: '操作', render: (_, r) => <Button onClick={() => setSelected(r)}>逐题结果</Button> },
    ]} />
    {selected?.report.metrics && <Card title={selected.title}>
      <p>{selected.cases[0]?.query}</p>
      <Typography.Paragraph copyable={{ text: selected.id }}>评估 ID {selected.id}</Typography.Paragraph>
      {selected.cases[0]?.category && <p>评估场景 {selected.cases[0].category}</p>}
      {selected.report.retrieval_ms != null && <p>当前两路召回耗时 {selected.report.retrieval_ms} ms</p>}
      {selected.report.depth_sweep && <Table<any> size="small" pagination={false} rowKey="setting"
        dataSource={Object.entries(selected.report.depth_sweep).map(([setting, value]) => ({
          setting, ...(value as Record<string, unknown>),
        }))}
        columns={[
          { title: '每路候选深度 / 阈值', dataIndex: 'setting' },
          { title: '向量候选数', dataIndex: 'vector_count' },
          { title: '混合召回率', dataIndex: 'recall', render: value => value?.toFixed(2) ?? '—' },
          { title: '倒数排名', dataIndex: 'reciprocal_rank', render: value => value?.toFixed(2) ?? '—' },
          { title: '无答案误召回', dataIndex: 'false_recall', render: value => value == null ? '—' : value ? '是' : '否' },
        ]} />}
      {selected.report.threshold_sweep && <Table<any> size="small" pagination={false} rowKey="threshold"
        dataSource={Object.entries(selected.report.threshold_sweep).map(([threshold, value]) => ({
          threshold, ...(value as Record<string, unknown>),
        }))}
        columns={[
          { title: '相似度阈值', dataIndex: 'threshold' },
          { title: '向量候选数', dataIndex: 'vector_count' },
          { title: '向量召回率', render: (_, row) => row.vector.recall?.toFixed(2) ?? '—' },
          { title: '混合召回率', render: (_, row) => row.hybrid.recall?.toFixed(2) ?? '—' },
          { title: '无答案误召回', render: (_, row) => row.hybrid.false_recall == null ? '—' : row.hybrid.false_recall ? '是' : '否' },
        ]} />}
      {selected.report.rerank && <p>重排耗时 {selected.report.rerank.elapsed_ms ?? '未知'} ms，Token {selected.report.rerank.usage?.total_tokens ?? '未知'}</p>}
      <Table rowKey="method" pagination={false} dataSource={Object.entries(selected.report.metrics).map(([method, value]) => ({ method, ...(value as Record<string, unknown>) }))} columns={[
        { title: '检索方式', dataIndex: 'method' },
        { title: `Recall@${selected.report.k}`, dataIndex: 'recall', render: value => value?.toFixed(2) ?? '—' },
        { title: '倒数排名', dataIndex: 'reciprocal_rank', render: value => value?.toFixed(2) ?? '—' },
        { title: '无答案误召回', dataIndex: 'false_recall', render: value => value == null ? '—' : value ? '是' : '否' },
      ]} />
      {selected.report.answer_review && <Table<any> size="small" pagination={false}
        rowKey={(_, index) => String(index)} dataSource={selected.report.answer_review.claims}
        columns={[
          { title: '陈述', dataIndex: 'text' },
          { title: '逐字引文', dataIndex: 'quote' },
          { title: '人工评分', dataIndex: 'supported', render: value => value ? '支持' : '不支持' },
        ]} />}
    </Card>}
    {selected && !selected.report.metrics && <Card title={selected.title}><p>未执行/不适用 {selected.report.not_applicable} 项，关键未通过：{selected.report.critical_failed.join('、') || '无'}</p>
      <Table<any> rowKey="case_id" dataSource={selected.cases} columns={['case_id', 'requirement', 'expected', 'actual', 'status', 'reason'].map((key) => ({ title: key, dataIndex: key }))} />
    </Card>}
  </Space>;
}
