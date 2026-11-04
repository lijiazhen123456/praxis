import { Alert, Button, Card, List, Space, Statistic, Typography } from 'antd';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'umi';
import { useSpace } from '@/services/v0';
import { describeError } from '@/services/workbench';

export default function Dashboard() {
  const { api, base, workspaceId } = useSpace();
  const home = useQuery({ queryKey: ['home', workspaceId], queryFn: async () => (await api.get(`${base}/home`)).data, refetchInterval: 10000 });
  if (home.error) return <Alert type="error" message={describeError(home.error)} action={<Button onClick={() => home.refetch()}>重试</Button>} />;
  if (!home.data) return <p>加载本周信息……</p>;
  const data = home.data;
  return <Space direction="vertical" size="large" style={{ width: '100%' }}>
    <Typography.Title>成长实践台</Typography.Title>
    <Typography.Paragraph>把目标变成任务，把实践变成证据。V0 完全使用确定性规则和人工复核。</Typography.Paragraph>
    <Card title={`本周 ${data.week_start} · ${data.timezone}`}>
      {data.confirmed ? <Space size="large"><Statistic title="周预算（分钟）" value={data.confirmed.budget_minutes} />
        <Statistic title="已承诺（分钟）" value={data.confirmed.draft.used_minutes} /></Space> : <p>尚未确认本周计划。<Link to="/plans">创建本周计划</Link></p>}
    </Card>
    <Card title="下一步任务">{data.next_task ? <><p>{data.next_task.title}</p><Link to="/tasks">打开任务工作台</Link></> : '当前没有依赖满足的已承诺任务，请检查计划和阻塞。'}</Card>
    {data.open_session && <Alert type="info" message={`存在开放会话，从 ${new Date(data.open_session.started_at).toLocaleString()} 开始。请到任务详情核对并结束。`} />}
    <Card title="阻塞任务"><List dataSource={data.blocked} renderItem={(t: any) => <List.Item>{t.title}</List.Item>} /></Card>
    <Card title="待验收任务"><List dataSource={data.pending} renderItem={(t: any) => <List.Item>{t.title} <Link to={`/evidence?task_id=${t.id}`}>查看证据</Link></List.Item>} /></Card>
    <Space><Link to="/reviews">周复盘</Link><Link to="/knowledge">资料与检索</Link><Link to="/skills">能力证据</Link></Space>
  </Space>;
}
