import { useEffect, useMemo, useState } from 'react';
import {
  Alert, Button, Form, Input, InputNumber, Spin,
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

export default function SetupPage({ embedded = false }: { embedded?: boolean }) {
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

  const title = profile?.initialized ? '个人资料' : '设置学习档案';
  return (
    <div className="mission-stack">
      {!embedded && <header className="loop-header">
        <div className="loop-header-copy"><h1>{title}</h1>
          <p className="loop-subtitle">设置个人信息和每周学习安排。</p>
        </div>
      </header>}
      <section className="praxis-panel profile-settings" aria-busy={loading || saving}>
        {embedded && <h2>{title}</h2>}
        {loading && <Spin aria-label="正在读取个人资料" />}
        {error && (
          <Alert type="error" message={error} action={!profile &&
            <Button onClick={() => setReload(value => value + 1)}>重新加载</Button>} />
        )}
        {success && <Alert type="success" showIcon message="设置已保存" />}
        {profile && (
          <Form form={form} layout="vertical" onFinish={save} disabled={saving || loading}>
            <fieldset className="profile-settings-group">
              <legend>基本信息</legend>
              <div className="profile-settings-fields">
                <Form.Item name="display_name" label="昵称" rules={[{ required: true, whitespace: true }]}>
                  <Input maxLength={30} />
                </Form.Item>
                <Form.Item name="timezone" label="时区" rules={[{ required: true }]}>
                  <Input placeholder="Asia/Shanghai" />
                </Form.Item>
              </div>
            </fieldset>
            <fieldset className="profile-settings-group">
              <legend>学习安排</legend>
              <div className="profile-settings-fields">
                <Form.Item name="direction" label="成长方向" rules={[{ required: true }]}>
                  <Input placeholder="例如：数据分析" maxLength={100} />
                </Form.Item>
                <Form.Item name="weekly_hours" label="每周可用小时" rules={[{ required: true }]}>
                  <InputNumber min={0} max={40} step={0.5} />
                </Form.Item>
                <Form.Item name="background" label="背景" className="profile-settings-wide">
                  <Input.TextArea maxLength={2000} rows={3} />
                </Form.Item>
              </div>
            </fieldset>
            {!profile.initialized && <fieldset className="profile-settings-group">
              <legend>第一个学习目标</legend>
              <div className="profile-settings-fields">
                <Form.Item name="first_goal_title" label="首个目标" rules={[{ required: true, whitespace: true }]}>
                  <Input maxLength={100} />
                </Form.Item>
                <Form.Item name="first_goal_date" label="目标期限（可选）">
                  <Input type="date" />
                </Form.Item>
              </div>
            </fieldset>}
            <div className="profile-settings-actions">
              <Button type="primary" htmlType="submit" loading={saving}>
                {profile.initialized ? '保存设置' : '保存并完成初始化'}
              </Button>
            </div>
          </Form>
        )}
      </section>
    </div>
  );
}
