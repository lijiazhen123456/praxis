import { useState } from 'react';
import {
  Alert,
  Button,
  Input,
  Layout,
  Menu,
  Space,
  Typography,
} from 'antd';
import { Link, Outlet, useLocation } from 'umi';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

import { getMe, getWorkspaceContext } from '@/services/identity';
import type { MeResponse } from '@/services/identity';
import { SessionContext } from '@/contexts/session';

const { Header, Sider, Content } = Layout;

export default function AppLayout() {
  const location = useLocation();
  const [queryClient] = useState(() => new QueryClient({
    defaultOptions: { queries: { retry: 1, staleTime: 30000 }, mutations: { retry: false } },
  }));

  const [token, setToken] = useState('');
  const [me, setMe] = useState<MeResponse | null>(null);
  const [workspaceName, setWorkspaceName] = useState('');
  const [workspaceId, setWorkspaceId] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function connect() {
    setLoading(true);
    setError(null);

    try {
      const currentUser = await getMe(token.trim());
      const workspace = currentUser.workspaces[0];

      if (!workspace) {
        setError('当前用户没有可访问空间，请先完成 D05 初始化。');
        return;
      }

      const context = await getWorkspaceContext(
        token.trim(),
        workspace.id,
      );

      setMe(currentUser);
      setWorkspaceName(context.name);
      setWorkspaceId(context.id);
    } catch {
      setError('连接失败，请检查访问凭据、后端状态和空间成员关系。');
    } finally {
      setLoading(false);
    }
  }

  function disconnect() {
    queryClient.clear();
    setMe(null);
    setWorkspaceName('');
    setWorkspaceId('');
    setToken('');
    setError(null);
  }

  if (!me) {
    return (
      <main style={{ maxWidth: 480, margin: '100px auto', padding: 24 }}>
        <Space direction="vertical" size="large" style={{ width: '100%' }}>
          <Typography.Title level={2}>进入成长实践台</Typography.Title>

          <Typography.Text type="secondary">
            输入本机访问凭据，连接你的个人空间。
          </Typography.Text>

          <Input.Password
            value={token}
            onChange={(event) => setToken(event.target.value)}
            onPressEnter={() => {
              if (!loading && token.trim()) {
                void connect();
              }
            }}
            placeholder="本机访问凭据"
            autoComplete="off"
            disabled={loading}
          />

          <Button
            type="primary"
            loading={loading}
            disabled={!token.trim()}
            onClick={connect}
          >
            进入
          </Button>

          {error && <Alert type="error" showIcon message={error} />}
        </Space>
      </main>
    );
  }

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Header
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          color: '#fff',
        }}
      >
        <span>成长实践台 · {workspaceName}</span>

        <Space>
          <span>{me.display_name}</span>
          <Button onClick={disconnect}>断开连接</Button>
        </Space>
      </Header>

      <Layout>
        <Sider theme="light">
          <Menu
            selectedKeys={[location.pathname]}
            items={[
              { key: '/plans', label: <Link to="/plans">周计划</Link> },
              { key: '/evidence', label: <Link to="/evidence">证据</Link> },
              { key: '/skills', label: <Link to="/skills">能力</Link> },
              { key: '/knowledge', label: <Link to="/knowledge">资料检索</Link> },
              { key: '/reviews', label: <Link to="/reviews">周复盘</Link> },
              { key: '/evaluations', label: <Link to="/evaluations">手工评估</Link> },
              { key: '/operations', label: <Link to="/operations">导出与运行</Link> },
              { key: '/projects', label: <Link to="/projects">项目</Link> },
              { key: '/goals', label: <Link to="/goals">目标</Link> },
              { key: '/tasks', label: <Link to="/tasks">任务</Link> },
              {
                key: '/ai-breakdown',
                label: <Link to="/ai-breakdown">AI 拆解</Link>,
              },
              {
                key: '/',
                label: <Link to="/">首页</Link>,
              },
              {
                key: '/settings',
                label: <Link to="/settings">设置</Link>,
              },
              {
                key: '/setup',
                label: <Link to="/setup">初始化与资料</Link>,
              },
            ]}
          />
        </Sider>

        <Content style={{ padding: 24 }}>
          <SessionContext.Provider value={{ token: token.trim(), workspaceId,
            refreshIdentity: async () => setMe(await getMe(token.trim())) }}>
            <QueryClientProvider client={queryClient}>
              <Outlet />
            </QueryClientProvider>
          </SessionContext.Provider>
        </Content>
      </Layout>
    </Layout>
  );
}
