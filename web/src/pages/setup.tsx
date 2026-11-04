import { useEffect, useMemo, useState } from 'react';
import {
  Alert, Button, Card, Form, Input, InputNumber, Space,
} from 'antd';

import { useSession } from '@/contexts/session';
import { createApi } from '@/services/http';
import { describeError } from '@/services/workbench';

interface Profile {
  display_name: string;
  timezone: string;
  background: string;
  direction: string;
  weekly_minutes: number;
  initialized: boolean;
}

interface Values {
  display_name: string;
  timezone: string;
  background: string;
  direction: string;
  weekly_hours: number;
  first_goal_title?: string;
  first_goal_date?: string;
}

export default function SetupPage() {
  const session = useSession();
  const api = useMemo(
    () => createApi(session),
    [session.token, session.workspaceId],
  );

  const [form] = Form.useForm<Values>();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    setLoading(true);
    setError(null);

    api.get<Profile>('/profile', { signal: controller.signal })
      .then(({ data }) => {
        if (controller.signal.aborted) return;
        setProfile(data);
        form.setFieldsValue({
          display_name: data.display_name,
          timezone: data.timezone,
          background: data.background,
          direction: data.direction,
          weekly_hours: data.weekly_minutes / 60,
        });
      })
      .catch((err) => {
        if (!controller.signal.aborted) setError(describeError(err));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [api, form, reload]);

  async function save(values: Values) {
    if (!profile) return;

    setSaving(true);
    setError(null);
    setSuccess(false);

    try {
      const common = {
        display_name: values.display_name,
        timezone: values.timezone,
        background: values.background || '',
        direction: values.direction,
        weekly_hours: values.weekly_hours,
      };

      const response = profile.initialized
        ? await api.put<Profile>('/profile', common)
        : await api.post<Profile>(
            `/workspaces/${session.workspaceId}/setup`,
            {
              ...common,
              first_goal_title: values.first_goal_title,
              first_goal_date: values.first_goal_date || null,
            },
          );

      setProfile(response.data);
      setSuccess(true);
      await session.refreshIdentity?.();
    } catch (err) {
      setError(describeError(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card title={profile?.initialized ? '个人设置' : '初始化向导'} loading={loading}>
      <Space direction="vertical" style={{ width: '100%', maxWidth: 640 }}>
        {error && (
          <Alert
            type="error"
            message={error}
            action={
              <Button onClick={() => setReload((value) => value + 1)}>
                重新加载
              </Button>
            }
          />
        )}

        {success && (
          <Alert
            type="success"
            showIcon
            message="保存成功"
            description="资料已经保存，可以前往目标和任务页面。"
          />
        )}

        {profile && (
          <Form form={form} layout="vertical" onFinish={save} disabled={saving}>
            <Form.Item
              name="display_name"
              label="昵称"
              rules={[{ required: true, whitespace: true }]}
            >
              <Input maxLength={30} />
            </Form.Item>

            <Form.Item name="timezone" label="时区" rules={[{ required: true }]}>
              <Input placeholder="Asia/Shanghai" />
            </Form.Item>

            <Form.Item name="background" label="背景">
              <Input.TextArea maxLength={2000} rows={3} />
            </Form.Item>

            <Form.Item name="direction" label="成长方向" rules={[{ required: true }]}>
              <Input placeholder="例如：金融 AI FDE" maxLength={100} />
            </Form.Item>

            <Form.Item
              name="weekly_hours"
              label="每周可用小时"
              rules={[{ required: true }]}
            >
              <InputNumber min={0} max={40} step={0.5} />
            </Form.Item>

            {!profile.initialized && (
              <>
                <Form.Item
                  name="first_goal_title"
                  label="首个目标"
                  rules={[{ required: true, whitespace: true }]}
                >
                  <Input maxLength={100} />
                </Form.Item>
                <Form.Item name="first_goal_date" label="目标期限（可选）">
                  <Input type="date" />
                </Form.Item>
              </>
            )}

            <Alert type="info" message="V0使用规则计划与人工复核，不需要外部模型或网络调用。" />

            <Button type="primary" htmlType="submit" loading={saving}>
              {profile.initialized ? '保存设置' : '保存并完成初始化'}
            </Button>
          </Form>
        )}
      </Space>
    </Card>
  );
}
