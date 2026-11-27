import { Alert, Button, Form, Input, InputNumber, Popconfirm, Select, Space, Switch } from 'antd';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSpace } from '@/services/v0';
import { describeError } from '@/services/workbench';

const presets = {
  deepseek: { label: 'DeepSeek', base_url: 'https://api.deepseek.com', model: 'deepseek-v4-flash' },
  qwen: { label: 'Qwen · 中国大陆', base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1', model: 'qwen-plus' },
  openai: { label: 'OpenAI', base_url: 'https://api.openai.com/v1', model: 'gpt-4o-mini' },
};

export default function ModelConfiguration() {
  const { api, base } = useSpace();
  const cache = useQueryClient();
  const [form] = Form.useForm();
  const current = useQuery({
    queryKey: ['model-config', base],
    queryFn: async () => (await api.get<{ active: string | null; profiles: {
      id: string; model: string; base_url: string; max_output_tokens?: number | null;
    }[] }>(
      `${base}/ai/model-config`,
    )).data, retry: false,
  });
  const test = useMutation({
    mutationFn: async (profile: { id: string; model: string }) => (await api.post<{ status: string; error_message?: string }>(
      `${base}/ai/model-config/test`, {}, { timeout: 45000, params: { profile_id: profile.id } },
    )).data,
  });
  const save = useMutation({
    mutationFn: async (values: object) => api.put(`${base}/ai/model-config`, values),
    onSuccess: () => { form.resetFields(); cache.invalidateQueries({ queryKey: ['model-config', base] }); },
  });
  const manage = useMutation({
    mutationFn: ({ id, remove }: { id: string; remove?: boolean }) => remove
      ? api.delete(`${base}/ai/model-config/${id}`)
      : api.put(`${base}/ai/model-config/${id}/active`),
    onSuccess: () => cache.invalidateQueries({ queryKey: ['model-config', base] }),
  });
  return <section className="praxis-panel">
    <h2>模型连接</h2>
    <p>为每家供应商分别填写 API Key。保存后可在 AI 群聊选用，也可以设为当前空间的默认模型。</p>
    {current.error && <Alert type="error" message={describeError(current.error)} />}
    {current.data && <div className="mission-stack">
      <Button disabled={!current.data.active || manage.isPending} onClick={() => manage.mutate({ id: 'default' })}>
        {current.data.active ? '切换至后端默认配置' : '正在使用后端默认配置'}
      </Button>
      {current.data.profiles.map(profile => <div key={profile.id} className="model-profile-row">
        <div><strong>{profile.model}</strong><p className="mission-muted">{profile.base_url} · 输出上限 {profile.max_output_tokens || '由供应商决定'}</p></div>
        <Space wrap>
        <Button disabled={current.data?.active === profile.id || manage.isPending}
          onClick={() => manage.mutate({ id: profile.id })}>{current.data?.active === profile.id ? '使用中' : '切换'}</Button>
        <Button loading={test.isPending && test.variables?.id === profile.id} disabled={test.isPending}
          onClick={() => test.mutate(profile)}>测试连接</Button>
        <Popconfirm title={`删除 ${profile.model} 的配置？`} onConfirm={() => manage.mutate({ id: profile.id, remove: true })}>
          <Button danger disabled={manage.isPending}>删除</Button>
        </Popconfirm>
        </Space>
      </div>)}
    </div>}
    <h3>添加模型连接</h3>
    <Form form={form} layout="vertical" initialValues={{ activate: false }}
      onFinish={({ preset: _preset, ...values }) => save.mutate(values)}>
      <Form.Item name="preset" label="供应商">
        <Select allowClear placeholder="选择预设，或手动填写接口地址与模型" options={Object.entries(presets).map(([value, item]) => ({ value, label: item.label }))}
          onChange={(value: keyof typeof presets | undefined) => {
            const preset = value ? presets[value] : undefined;
            form.setFieldsValue({ base_url: preset?.base_url, model: preset?.model, api_key: undefined });
          }} />
      </Form.Item>
      <Form.Item name="base_url" label="接口地址" extra="Qwen 请使用与你的 API Key 地区及工作空间匹配的地址。" rules={[{ required: true }]}><Input /></Form.Item>
      <Form.Item name="model" label="模型名称" rules={[{ required: true }]}><Input /></Form.Item>
      <Form.Item name="api_key" label="API Key" rules={[{ required: true }]}><Input.Password autoComplete="off" /></Form.Item>
      <details className="mission-details">
      <summary>输出限制与费用估算</summary>
      <Form.Item name="max_output_tokens" label="输出 Token 上限（留空由供应商决定）"><InputNumber min={1} precision={0} /></Form.Item>
      <Form.Item name="input_price" label="每百万输入 Token 单价"><InputNumber min={0} stringMode /></Form.Item>
      <Form.Item name="output_price" label="每百万输出 Token 单价"><InputNumber min={0} stringMode /></Form.Item>
      <Form.Item name="daily_cost_limit" label="每日费用预算（使用空间默认币种）"><InputNumber min={0} stringMode /></Form.Item>
      </details>
      <Form.Item name="activate" label="同时设为默认模型" valuePropName="checked"><Switch /></Form.Item>
      <Space wrap>
        <Button htmlType="submit" type="primary" loading={save.isPending}>保存模型</Button>
      </Space>
    </Form>
    {save.error && <Alert type="error" message={describeError(save.error)} />}
    {manage.error && <Alert type="error" message={describeError(manage.error)} />}
    {save.isSuccess && <Alert type="success" message="配置已保存" />}
    {test.error && <Alert type="error" message={describeError(test.error)} />}
    {test.data && <Alert type={test.data.status === 'ready' ? 'success' : 'error'}
      message={test.data.status === 'ready' ? `${test.variables?.model} 连接成功` : test.data.error_message || '模型测试未完成'} />}
  </section>;
}
