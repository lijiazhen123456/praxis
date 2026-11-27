import { useRef, useState, type FormEvent } from "react";
import { Link } from "umi";
import { generatedModuleKey, generatedModulePath, useGeneratedModules, type GeneratedSpec as Spec, type GeneratedModule as Module, type GeneratedEvent as Event } from "@/services/generatedModules";
import { Modal } from "antd";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { useSpace } from "@/services/v0";
import { describeError } from "@/services/workbench";

const components = { records: "日期记录", checklist: "可勾选清单", resources: "链接收藏" };
type Build = { id: string; status: string; model: string; created_at: string; module_id: string | null;
  criteria: string[]; error: string | null; trace: Event[];
  result?: { spec: Spec; checks: { criterion: number; section_id: string; note: string }[] } };
type Entry = { id: string; body: string; date: string | null; minutes: number | null; url: string | null; checked: boolean };
type Action = "publish" | "rollback" | "enable" | "disable" | "delete";

const running = (status?: string) => status === "queued" || status === "running";
const labels: Record<string, string> = { queued: "等待执行", running: "构建中", ready: "验收通过", failed: "未通过",
  active: "已启用", disabled: "已停用", deleted: "已删除", unknown: "执行中断", cancelled: "已取消",
  publish: "发布", rollback: "回滚", enable: "启用", disable: "停用", delete: "删除",
  tool_call: "选择工具", answer: "提交结果", accepted: "通过", observed: "已返回", rejected: "拒绝" };
const displayTime = (value: string) => new Date(value).toLocaleString("zh-CN");
const healthExample = "健康助手，管理个人运动记录、检查前准备清单和收藏瑜伽视频链接。";
const healthCriteria = [
  "可以按日期记录运动和分钟数",
  "可以勾选检查前准备事项",
  "可以保存和打开瑜伽视频链接",
].join("\n");

export default function ModuleBuilder() {
  const { workspaceId, userId } = useSpace();
  return <Builder key={JSON.stringify([workspaceId, userId])} />;
}

function Builder() {
  const { api, base, workspaceId, userId } = useSpace();
  const root = base + "/generated-modules";
  const cache = useQueryClient();
  const queryKey = generatedModuleKey(workspaceId, userId);
  const [need, setNeed] = useState("");
  const [criteria, setCriteria] = useState("");
  const [consent, setConsent] = useState(false);
  const [target, setTarget] = useState("");
  const [runId, setRunId] = useState("");
  const [page, setPage] = useState(0);
  const [showDeleted, setShowDeleted] = useState(false);
  const [confirm, setConfirm] = useState<Module>();
  const request = useRef<{ fingerprint: string; id: string }>();
  const catalog = useGeneratedModules(showDeleted);
  const history = useQuery({
    queryKey: [...queryKey, "builds", page],
    queryFn: async () => (await api.get<Build[]>(root + "/builds", { params: { offset: page * 20 } })).data,
    refetchInterval: query => query.state.data?.some(item => running(item.status)) ? 3500 : false,
  });
  const selected = useQuery({
    queryKey: [...queryKey, "build", runId], enabled: !!runId,
    queryFn: async () => (await api.get<Build>(root + "/builds/" + runId)).data,
    refetchInterval: query => running(query.state.data?.status) ? 1600 : false,
  });
  const run = selected.data;
  const activeBuild = history.data?.some(item => running(item.status)) || running(run?.status);
  const modules = catalog.data ?? [];
  const module = modules.find(item => item.id === target);
  const publishTarget = run && modules.find(item => item.id === (run.module_id ?? run.id));
  const draftChecks = criteria.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
  const validBrief = need.trim().length >= 5 && draftChecks.length > 0 && draftChecks.length <= 6 &&
    draftChecks.every(line => line.length <= 140) && (!target || module?.status === "active" || module?.status === "disabled");

  const start = useMutation({
    mutationFn: async () => {
      const body = { need: need.trim(), criteria: draftChecks, module_id: target || null, allow_external: consent };
      const fingerprint = JSON.stringify(body);
      if (request.current?.fingerprint !== fingerprint) request.current = { fingerprint, id: crypto.randomUUID() };
      return (await api.post<Build>(root + "/builds", { ...body, request_id: request.current.id })).data;
    },
    onSuccess: async data => {
      request.current = undefined;
      cache.setQueryData([...queryKey, "build", data.id], data);
      setRunId(data.id); setPage(0);
      await cache.invalidateQueries({ queryKey: [...queryKey, "builds"] });
    },
  });
  const lifecycle = useMutation({
    mutationFn: async ({ id, version, action, release }: { id: string; version: number; action: Action; release?: string }) =>
      (await api.post<Module>(root + "/release/" + id, { action, expected_version: version, run_id: release })).data,
    onSuccess: async (data, variables) => {
      setConfirm(undefined);
      if (variables.action === "delete" && target === data.id) setTarget("");
      if (variables.action === "publish") setTarget(data.id);
      cache.setQueryData<Module[]>([...queryKey, false], previous =>
        [data, ...(previous ?? []).filter(item => item.id !== data.id)].filter(item => item.status !== "deleted"),
      );
      await cache.invalidateQueries({ queryKey });
    },
    onError: () => { void cache.invalidateQueries({ queryKey }); },
  });
  function change(item: Module, action: Action, release?: string) {
    lifecycle.mutate({ id: item.id, version: item.version, action, release });
  }
  const error = start.error || selected.error || lifecycle.error || catalog.error || history.error;
  const canPublish = run?.status === "ready" && run.result && (
    run.module_id ? publishTarget && publishTarget.status !== "deleted" && !publishTarget.releases[run.id]
      : !publishTarget
  );
  const releasedSpec = module?.releases[module.release]?.spec;
  const releasedSections = publishTarget?.releases[publishTarget.release]?.spec.sections ?? [];
  const removedSections = releasedSections.filter(old => !run?.result?.spec.sections.some(next => old.id === next.id));

  return <div className="mission-stack">
    <header className="loop-header"><div className="loop-header-copy"><h1>构建知识模块</h1>
      <p className="loop-subtitle">提交产品需求，查看执行与验收，再发布可运行的模块。</p></div></header>
    {error && <p role="alert" className="mission-error">{describeError(error)}</p>}
    <section className="praxis-panel mission-stack">
      <h2>模块目录</h2>
      <div className="mission-action-row">
        <Button variant="outline" aria-pressed={!target} onClick={() => setTarget("")}>新建模块</Button>
        {modules.map(item => <Button key={item.id} variant="outline" aria-pressed={target === item.id} onClick={() => setTarget(item.id)}>
          {item.releases[item.release].spec.title} · {labels[item.status]}
        </Button>)}
      </div>
      <label className="mission-inline-checkbox"><input type="checkbox" checked={showDeleted}
        onChange={event => { if (!event.target.checked && module?.status === "deleted") setTarget(""); setShowDeleted(event.target.checked); }} />
        查看已删除模块的版本和操作记录</label>
      {module && <div className="mission-stack">
        <div className="mission-action-row">
          {module.status === "active" && <Button asChild variant="outline"><Link to={generatedModulePath(module.id)}>打开模块</Link></Button>}
          {module.status !== "deleted" && <>
            <Button variant="outline" disabled={lifecycle.isPending} onClick={() => change(module, module.status === "active" ? "disable" : "enable")}>
              {module.status === "active" ? "停用模块" : "重新启用"}
            </Button>
            <Button variant="outline" disabled={lifecycle.isPending} onClick={() => setConfirm(module)}>删除模块</Button>
          </>}
        </div>
        <details><summary>版本和操作记录</summary>
          <ul>{Object.entries(module.releases).sort(([, a], [, b]) => b.published_at.localeCompare(a.published_at)).map(([id, release]) =>
            <li key={id}>{release.spec.title} · {displayTime(release.published_at)} · {id.slice(0, 8)}
              <Button variant="ghost" size="sm" onClick={() => setRunId(id)}>查看构建轨迹</Button>
              {id === module.release ? " · 当前版本" : module.status !== "deleted" && <Button variant="ghost" size="sm"
                disabled={lifecycle.isPending} onClick={() => change(module, "rollback", id)}>回滚到此版本</Button>}
            </li>)}</ul>
          <ol>{[...module.events].reverse().map((event, index) =>
            <li key={index}>{displayTime(event.at)} · {labels[event.action ?? ""]} · {event.release?.slice(0, 8)}</li>)}</ol>
        </details>
      </div>}
    </section>
    {module?.status === "active" && releasedSpec && <Runtime key={module.id + module.release} module={module} spec={releasedSpec} />}
    {module?.status !== "deleted" && <section className="praxis-panel">
      <h2>{module ? "构建升级版本" : "构建新模块"}</h2>
      <form className="module-builder-form" onSubmit={event => {
        event.preventDefault();
        if (validBrief && consent && !activeBuild && !start.isPending) start.mutate();
      }}>
        <label>产品需求<textarea required rows={4} maxLength={2000} value={need} onChange={event => setNeed(event.target.value)}
          placeholder={module ? "描述要新增、改进或保留的功能" : "描述用户要完成的操作"} /></label>
        <label>验收条件（每行一条，最多六条）<textarea required rows={4} maxLength={850} value={criteria}
          onChange={event => setCriteria(event.target.value)} placeholder="例如：能为每条运动记录填写日期及分钟数" /></label>
        <div className="mission-action-row">
          {!module && <Button type="button" variant="outline" onClick={() => { setNeed(healthExample); setCriteria(healthCriteria); }}>填入健康助手示例</Button>}
          <label className="mission-inline-checkbox"><input type="checkbox" checked={consent}
            onChange={event => setConsent(event.target.checked)} />同意将需求、验收条件与原模块结构发送给模型</label>
          <Button type="submit" disabled={!validBrief || !consent || !!activeBuild || start.isPending}>{activeBuild ? "已有构建正在执行" : "发送需求并构建"}</Button>
        </div>
      </form>
    </section>}
    <section className="praxis-panel mission-stack">
      <h2>构建历史与执行轨迹</h2>
      <label>查看构建<select value={runId} onChange={event => setRunId(event.target.value)}>
        <option value="">选择一次构建</option>
        {runId && !(history.data ?? []).slice(0, 20).some(item => item.id === runId) &&
          <option value={runId}>已选构建 · {runId.slice(0, 8)}</option>}
        {(history.data ?? []).slice(0, 20).map(item => <option key={item.id} value={item.id}>
          {displayTime(item.created_at)} · {labels[item.status] ?? item.status} · {item.result?.spec.title ?? item.id.slice(0, 8)}
        </option>)}
      </select></label>
      <div className="mission-action-row">
        <Button variant="outline" disabled={!page} onClick={() => setPage(page - 1)}>上一页构建</Button>
        <Button variant="outline" disabled={(history.data?.length ?? 0) <= 20} onClick={() => setPage(page + 1)}>下一页构建</Button>
      </div>
      {run && <>
        <p role="status">{labels[run.status] ?? run.status} · {run.model} · {run.id}</p>
        {run.error && <p role="alert">{run.error}</p>}
        <ol aria-label="构建轨迹">{run.trace.map((event, index) => <li key={index}>
          {displayTime(event.at)} · {event.name} · {labels[event.decision ?? event.status ?? ""]}
          {event.elapsed_ms != null && ` · ${event.elapsed_ms} ms`}{event.tokens != null && ` · ${event.tokens} Token`}
          {(event.error || event.error_code) && ` · ${event.error ?? event.error_code}`}
          {event.errors?.map((issue, issueIndex) => <div key={issueIndex}>{issue.path.join(".") || "模块结构"} · {issue.type}</div>)}
          {event.review?.map((issue, issueIndex) => <div key={issueIndex}>{issue}</div>)}
          {!!event.failed_criteria?.length && ` · 未通过条件 ${event.failed_criteria.join("、")}`}
        </li>)}</ol>
        {run.result && <div className="mission-stack" aria-label="构建预览">
          <SpecPreview spec={run.result.spec} />
          {!!removedSections.length && <p>此版本将隐藏以下功能及其记录，回滚可恢复显示。{removedSections.map(item => item.title).join("、")}</p>}
          <ul>{run.result.checks.map(check => <li key={check.criterion}>
            {run.criteria[check.criterion - 1]} · {run.result!.spec.sections.find(section => section.id === check.section_id)?.title} · {check.note}
          </li>)}</ul>
          {canPublish && <div><Button disabled={lifecycle.isPending} onClick={() => lifecycle.mutate({
            id: run.module_id ?? run.id, version: publishTarget?.version ?? 0, action: "publish", release: run.id,
          })}>{run.module_id ? "确认发布升级" : "确认启用此模块"}</Button></div>}
        </div>}
      </>}
    </section>
    {confirm && <Modal open title="删除模块" footer={null} onCancel={() => { if (!lifecycle.isPending) setConfirm(undefined); }}
      closable={!lifecycle.isPending}>
      <p>删除会移除模块及其使用记录。已发布的版本和构建轨迹会保留供核对。</p>
      {lifecycle.error && <p role="alert">{describeError(lifecycle.error)}</p>}
      <div className="mission-action-row">
        <Button variant="outline" disabled={lifecycle.isPending} onClick={() => setConfirm(undefined)}>取消</Button>
        <Button variant="outline" className="text-red-700" disabled={lifecycle.isPending} onClick={() => change(confirm, "delete")}>确认删除</Button>
      </div>
    </Modal>}
  </div>;
}

function SpecPreview({ spec }: { spec: Spec }) {
  return <div>
    <h3>{spec.title}</h3><p>{spec.summary}</p>
    <ul>{spec.sections.map(section => <li key={section.id}><strong>{section.title}</strong> · {components[section.tool]} · {section.description}</li>)}</ul>
  </div>;
}

export function Runtime({ module, spec }: { module: Module; spec: Spec }) {
  const { api, base, workspaceId, userId } = useSpace();
  const cache = useQueryClient();
  const key = ["generated-entry", workspaceId, userId, module.id, module.release];
  const path = base + "/generated-modules/" + module.id + "/entries";
  const entryRequest = useRef(crypto.randomUUID());
  const [sectionId, setSectionId] = useState(spec.sections[0].id);
  const section = spec.sections.find(item => item.id === sectionId)!;
  const data = useQuery({ queryKey: key, queryFn: async () => (await api.get<Record<string, Entry[]>>(path)).data });
  const save = useMutation({
    mutationFn: async (entry: { entry?: Entry; form?: HTMLFormElement }) => {
      if (entry.entry) return api.patch(path + "/" + section.id + "/" + entry.entry.id, {
        expected_release: module.release, checked: !entry.entry.checked,
      });
      const form = new FormData(entry.form);
      const minutes = form.get("minutes");
      await api.post(path, { expected_release: module.release, request_id: entryRequest.current,
        section_id: section.id, body: form.get("body"), date: form.get("date") || null,
        minutes: minutes ? Number(minutes) : null, url: form.get("url") || null });
    },
    onSuccess: async (_, entry) => {
      entry.form?.reset();
      if (entry.form) entryRequest.current = crypto.randomUUID();
      await cache.invalidateQueries({ queryKey: key });
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!save.isPending) save.mutate({ form: event.currentTarget });
  }

  return <section className="praxis-panel mission-stack" aria-label="运行中的模块">
    <h2>{spec.title}</h2><p className="mission-muted">{spec.summary}</p>
    <nav className="mission-segmented" aria-label="模块功能">{spec.sections.map(item =>
      <Button key={item.id} variant="outline" disabled={save.isPending} aria-pressed={section.id === item.id}
        onClick={() => { save.reset(); entryRequest.current = crypto.randomUUID(); setSectionId(item.id); }}>{item.title}</Button>)}</nav>
    <p>{section.description}</p>
    <form key={section.id} className="module-builder-form" onSubmit={submit}>
      {section.tool === "records" && <>
        <label>记录日期<input name="date" required type="date" defaultValue={new Intl.DateTimeFormat("sv-SE").format()} /></label>
        <label>分钟数（可选）<input name="minutes" type="number" min={0} max={1440} /></label>
      </>}
      {section.tool === "resources" && <label>资源链接<input name="url" type="url" required maxLength={2000} /></label>}
      <label>{section.tool === "checklist" ? "事项" : section.tool === "resources" ? "说明" : "记录内容"}
        <textarea required name="body" maxLength={2000} rows={2} /></label>
      <div><Button type="submit" disabled={save.isPending}>保存记录</Button></div>
    </form>
    {(save.error || data.error) && <p role="alert">{describeError(save.error || data.error)}</p>}
    <ul>{(data.data?.[section.id] ?? []).map(entry => <li key={entry.id}>
      {section.tool === "checklist" ? <label><input type="checkbox" checked={entry.checked} disabled={save.isPending}
        onChange={() => save.mutate({ entry })} />{entry.body}</label> : section.tool === "resources" && entry.url ?
        <a href={entry.url} target="_blank" rel="noreferrer noopener">{entry.body}</a> :
        <span>{entry.date} · {entry.body}{entry.minutes != null && ` · ${entry.minutes} 分钟`}</span>}
    </li>)}</ul>
  </section>;
}
