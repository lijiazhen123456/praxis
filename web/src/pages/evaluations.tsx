import { useState } from 'react';
import { Alert, Button, Card, Form, Input, Space, Table, Upload } from 'antd';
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
      { title: '通过 / 已执行', render: (_, r) => `${r.report.passed} / ${r.report.evaluated}` },
      { title: '放行', render: (_, r) => r.report.release_allowed ? '通过当前用例门禁' : '不放行' },
      { title: '操作', render: (_, r) => <Button onClick={() => setSelected(r)}>逐题结果</Button> },
    ]} />
    {selected && <Card title={selected.title}><p>未执行/不适用 {selected.report.not_applicable} 项，关键未通过：{selected.report.critical_failed.join('、') || '无'}</p>
      <Table<any> rowKey="case_id" dataSource={selected.cases} columns={['case_id', 'requirement', 'expected', 'actual', 'status', 'reason'].map((key) => ({ title: key, dataIndex: key }))} />
    </Card>}
  </Space>;
}
