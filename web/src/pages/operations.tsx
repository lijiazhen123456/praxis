import { Alert, Button, Card, List, Space } from 'antd';
import { useMutation } from '@tanstack/react-query';
import { downloadBlob, useSpace } from '@/services/v0';
import { describeError } from '@/services/workbench';

export default function OperationsPage() {
  const { api, base } = useSpace();
  const action = useMutation({ mutationFn: () => downloadBlob(api, `${base}/export`, 'praxis-export.json') });
  return <Space direction="vertical" size="large" style={{ width: '100%' }}>
    <Alert type="info" message="业务记录保存在 PostgreSQL，附件保存在本地对象目录或 MinIO。空间导出仅包含业务记录与版本引用。" />
    {action.error && <Alert type="error" message={describeError(action.error)} />}
    <Card title="个人空间导出"><Button type="primary" loading={action.isPending} onClick={() => action.mutate()}>下载空间JSON</Button><p>JSON用于查看业务记录与版本引用；完整附件和数据库恢复请使用备份命令。</p></Card>
    <Card title="备份与恢复"><List dataSource={[
      '先停止API和worker写入，再运行 backend/scripts/backup.py 创建数据库快照、附件清单和SHA-256校验。',
      '恢复到全新、独立的数据库和附件目录，校验后再配置服务切换。脚本拒绝覆盖现有数据库和目录。',
      '删除名单独立保留；恢复旧备份后必须重放，避免已删资料重新出现。',
      '首次启动见 README，备份与恢复演练见 docs/learning-guide.md。',
    ]} renderItem={(item) => <List.Item>{item}</List.Item>} /></Card>
  </Space>;
}
