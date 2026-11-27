import Setup from './setup';
import ModelConfiguration from '@/components/ModelConfiguration';
import { useQuery } from '@tanstack/react-query';
import { useSpace } from '@/services/v0';

type ModelUsage = {
  day: string;
  configured: boolean;
  tokens_charged_or_reserved: number;
  calls: number;
  token_limit?: number;
  call_limit?: number;
  cost_limit?: string | null;
  currency?: string;
  estimated_cost_used?: string;
  estimated_cost_remaining?: string | null;
  unpriced_runs?: number;
};
type UsageRow = { day: string; model: string; currency: string | null; calls: number; tokens: number;
  input_tokens: number | null; output_tokens: number | null; estimated_cost: string | null; unpriced_runs: number };

export default function Settings() {
  const { api, base } = useSpace();
  const [tab, setTab] = useState('usage');
  const [days, setDays] = useState(7);
  const [model, setModel] = useState('');
  const history = useQuery({
    queryKey: ['model-usage-history', base, days],
    queryFn: async () => (await api.get<{ start: string; end: string; items: UsageRow[] }>(`${base}/ai/usage/history`, { params: { days } })).data,
    refetchInterval: 30000,
  });
  const usage = useQuery({
    queryKey: ['model-usage', base],
    queryFn: async () => (await api.get<ModelUsage>(`${base}/ai/usage`)).data,
    refetchInterval: 30000,
  });
  const data = usage.data;
  const used = data?.tokens_charged_or_reserved ?? 0;
  const limit = data?.token_limit;
  const remaining = limit === undefined ? null : Math.max(0, limit - used);
  const rows = history.data?.items ?? [];
  const shown = rows.filter(row => !model || row.model === model);
  const costs = new Map<string, number>();
  for (const row of shown) if (row.currency && row.estimated_cost !== null) {
    costs.set(row.currency, (costs.get(row.currency) ?? 0) + Number(row.estimated_cost));
  }
  const sum = (key: 'calls' | 'tokens' | 'unpriced_runs') => shown.reduce((total, row) => total + row[key], 0);
  const byDay = new Map<string, number>();
  for (const row of shown) byDay.set(row.day, (byDay.get(row.day) ?? 0) + row.tokens);
  const peak = Math.max(1, ...byDay.values());
  return <div className="mission-stack">
    <header className="loop-header"><div className="loop-header-copy"><h1>个人设置</h1><p className="loop-subtitle">管理模型连接、空间用量和个人账户。</p></div></header>
    <nav className="mission-segmented" aria-label="个人设置分类">
      {[['usage','用量分析'],['models','模型设置'],['account','账户与凭据']].map(([id,label]) =>
        <button key={id} type="button" aria-pressed={tab === id} onClick={() => setTab(id)}>{label}</button>)}
    </nav>
    <div hidden={tab !== 'usage'}>
    <section className="praxis-panel">
      <h2>模型用量分析</h2>
      <div className="flex flex-wrap items-center gap-3">
        <label>时间 <select aria-label="时间" value={days} onChange={event => { setDays(Number(event.target.value)); setModel(''); }}>
          {[7,30,90].map(value => <option key={value} value={value}>近 {value} 天</option>)}
        </select></label>
        <label>模型 <select aria-label="模型" value={model} onChange={event => setModel(event.target.value)}>
          <option value="">全部模型</option>
          {[...new Set(rows.map(row => row.model))].map(name => <option key={name}>{name}</option>)}
        </select></label>
        <Button variant="outline" onClick={() => { void history.refetch(); void usage.refetch(); }}>刷新用量</Button>
      </div>
      <p className="mission-muted">按北京时间统计当前空间已结束的调用。费用是本应用估算，供应商余额与账单以供应商后台为准。</p>
      {history.isPending && <p>正在读取用量…</p>}
      {history.isError && <p role="alert">暂时无法读取用量趋势。</p>}
      {history.data && <>
        <div className="loop-stats">
          <div className="loop-stat"><strong>{costs.size ? [...costs].map(([code, cost]) => `${cost.toLocaleString('zh-CN', { maximumFractionDigits: 6 })} ${code}`).join(' / ') : '—'}</strong><span>已定价费用估算</span></div>
          <div className="loop-stat"><strong>{sum('calls').toLocaleString()}</strong><span>调用次数</span></div>
          <div className="loop-stat"><strong>{sum('tokens').toLocaleString()}</strong><span>计入 Token</span></div>
        </div>
        {!!sum('unpriced_runs') && <p>另有 {sum('unpriced_runs')} 条运行缺少费用数据。</p>}
        <h3>每日 Token 趋势</h3>
        {!byDay.size && <p>所选范围暂无记录。</p>}
        <ul className="model-usage-trend">
          {[...byDay].map(([day, tokens]) => <li key={day}><time dateTime={day}>{day}</time>
            <span aria-hidden="true" className="model-usage-bar"><i style={{ width: `${tokens / peak * 100}%` }} /></span><span>{tokens.toLocaleString()}</span>
          </li>)}
        </ul>
        <details><summary>查看按日和模型的明细</summary>
          <div className="overflow-x-auto"><table className="w-full text-left"><thead><tr>
            {['日期','模型','调用','输入 Token','输出 Token','计入 Token','估算费用'].map(label => <th key={label} className="p-2">{label}</th>)}
          </tr></thead><tbody>{shown.map(row => <tr key={`${row.day}-${row.model}-${row.currency}`} className="border-t">
            {[row.day,row.model,row.calls,row.input_tokens?.toLocaleString() ?? '—',row.output_tokens?.toLocaleString() ?? '—',row.tokens.toLocaleString(),row.estimated_cost === null ? '—' : `${row.estimated_cost} ${row.currency}`].map((value, index) => <td key={index} className="p-2">{value}</td>)}
          </tr>)}</tbody></table></div>
        </details>
      </>}
    </section>
    <section className="praxis-panel">
      <h2>今日模型用量</h2>
      {usage.isPending && <p>正在读取用量…</p>}
      {usage.isError && <p role="alert">暂时无法读取模型用量。</p>}
      {data && <>
        <p>当前空间 · {data.day} UTC</p>
        <p>已计入及预留 {used.toLocaleString()} Token</p>
        {limit !== undefined && <p>预算 {limit.toLocaleString()} · 剩余 {remaining?.toLocaleString()} Token</p>}
        {limit !== undefined && used > limit && <p role="status">已超出 {(used - limit).toLocaleString()} Token，模型请求仍可提交。</p>}
        {!!limit && used <= limit && used >= limit * 0.8 && <p role="status">Token 用量已达到预算的 80% 或以上。</p>}
        {data.estimated_cost_used != null && <p>已估算及预留费用 {data.estimated_cost_used} {data.currency}</p>}
        {data.estimated_cost_remaining != null && <p>本应用今日费用预算剩余 {data.estimated_cost_remaining} {data.currency}</p>}
        {data.cost_limit == null && <p>可在模型配置中填写每日费用预算。供应商账户余额请在供应商后台查看。</p>}
        {!!data.unpriced_runs && <p role="status">有 {data.unpriced_runs} 笔调用无法按当前币种定价，剩余金额暂不可用。</p>}
        {data.estimated_cost_remaining != null && Number(data.estimated_cost_remaining) <= Number(data.cost_limit) * 0.2 &&
          <p role="status">今日费用预算剩余 20% 或以下。</p>}
        <p>调用 {data.calls}{data.call_limit !== undefined && ` / ${data.call_limit} 次，剩余 ${Math.max(0, data.call_limit - data.calls)} 次`}</p>
      </>}
      <button type="button" onClick={() => usage.refetch()} disabled={usage.isFetching}>刷新用量</button>
    </section>
    </div>
    <div hidden={tab !== 'models'}><ModelConfiguration /></div>
    <div hidden={tab !== 'account'}><Setup embedded /></div>
  </div>;
}
import { useState } from 'react';
import { Button } from '@/components/ui/button';
