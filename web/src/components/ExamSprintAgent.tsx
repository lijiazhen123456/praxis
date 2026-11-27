import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, History, Loader2, ShieldCheck, Sparkles } from "lucide-react";
import { useSpace } from "@/services/v0";
import { describeError } from "@/services/workbench";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";

export type SprintMode = "single" | "dynamic" | "team";

type SprintTask = { title: string; minutes: number; acceptance: string };
type SprintDay = {
  day: number;
  focus: string;
  minutes: number;
  tasks: SprintTask[];
  practice: string;
  evidence: string[];
};
export type SprintResult = {
  summary: string;
  days: SprintDay[];
  risks: string[];
  next_check: string;
};
type SprintRun = {
  id: string;
  created_at?: string;
  mode: SprintMode;
  status: string;
  error_message: string | null;
  result: SprintResult | null;
  trace?: { type: string; name?: string; step?: number; decision?: string; count?: number; refs?: string[] }[];
  loop?: {
    reason: string;
    model_calls: number;
    tool_calls: number;
    budget_model_calls: number;
    budget_tool_steps: number;
    truncated?: boolean;
  } | null;
};

const MODES: { id: SprintMode; label: string; detail: string; calls: string }[] = [
  { id: "single", label: "单步工具", detail: "先读一项证据，再给 7 天计划", calls: "最多 2 次模型调用" },
  { id: "dynamic", label: "动态 Agent", detail: "读完一项后，自己决定是否再查一项", calls: "最多 3 次模型调用" },
  { id: "team", label: "多 Agent", detail: "诊断员取证 → 审校员检查 → 计划师修订", calls: "最多 5 次模型调用" },
];

export default function ExamSprintAgent({
  planId,
  open,
  onOpenChange,
  onSave,
}: {
  planId: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSave: (result: SprintResult) => Promise<void>;
}) {
  const { api, base, userId } = useSpace();
  const cache = useQueryClient();
  const [historyOpen, setHistoryOpen] = useState(false);
  const path = `${base}/learning-plans/${planId}/sprint-agent`;
  const historyKey = ["sprint-agent-history", userId, path];
  const history = useQuery({
    queryKey: historyKey,
    enabled: open && historyOpen,
    queryFn: async () => (await api.get<SprintRun[]>(path)).data,
  });
  const [mode, setMode] = useState<SprintMode>("dynamic");
  const [consent, setConsent] = useState(false);
  const [run, setRun] = useState<SprintRun>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const mounted = useRef(true);
  const timer = useRef<number>();

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      if (timer.current) window.clearTimeout(timer.current);
    };
  }, []);

  async function poll(id: string) {
    for (let attempt = 0; attempt < 100; attempt += 1) {
      await new Promise((resolve) => {
        timer.current = window.setTimeout(resolve, 1200);
      });
      if (!mounted.current) return;
      const current = (await api.get<SprintRun>(`${base}/learning-plans/${planId}/sprint-agent/${id}`)).data;
      if (!mounted.current) return;
      setRun(current);
      if (!["queued", "running"].includes(current.status)) {
        setBusy(false);
        if (current.status !== "ready") {
          setError(current.error_message || "冲刺计划生成失败，请检查模型配置后重试。");
        }
        return;
      }
    }
    setBusy(false);
    setError("等待超时。任务可能仍在后台运行，可重新打开本面板查看。");
  }

  async function start() {
    if (!consent) {
      setError("请先允许发送本次计划、薄弱点和资料片段。");
      return;
    }
    setBusy(true);
    setError("");
    setSaved(false);
    setRun(undefined);
    try {
      const started = (
        await api.post<SprintRun>(`${base}/learning-plans/${planId}/sprint-agent`, {
          mode,
          request_id: crypto.randomUUID(),
          allow_external: true,
        })
      ).data;
      setRun(started);
      void cache.invalidateQueries({ queryKey: historyKey });
      if (["queued", "running"].includes(started.status)) {
        await poll(started.id);
      } else {
        setBusy(false);
        if (started.status !== "ready") setError(started.error_message || "冲刺计划生成失败");
      }
    } catch (failure) {
      setBusy(false);
      setError(describeError(failure));
    }
  }

  async function save() {
    if (!run?.result) return;
    try {
      setBusy(true);
      await onSave(run.result);
      setSaved(true);
    } catch (failure) {
      setError(describeError(failure));
    } finally {
      setBusy(false);
    }
  }

  const result = run?.result;

  return (
    <Sheet open={open} onOpenChange={onOpenChange} title="7 天冲刺 Agent">
      <div className="grid gap-5 overflow-y-auto p-6">
        <section className="mission-note">
          <strong>一个完整任务：从计划、薄弱点和资料，生成 7 天冲刺计划</strong>
          <p>
            工具只读当前考试计划、阶段复测、错题、模考历史和导入资料。输出是草稿，不会自动改计划；
            保存后写入当前阶段的学习记录。七天总分钟数不得超过计划中的每周可投入时间。
          </p>
        </section>

        <div>
          <p className="mission-eyebrow">CHOOSE AGENT SHAPE</p>
          <div className="grid gap-2 sm:grid-cols-3">
            {MODES.map((item) => (
              <button
                key={item.id}
                type="button"
                aria-pressed={mode === item.id}
                onClick={() => setMode(item.id)}
                className={`rounded-xl border p-3 text-left text-sm ${mode === item.id ? "border-primary/30 bg-primary/5" : "border-border bg-card"}`}
              >
                <strong className="block">{item.label}</strong>
                <span className="mt-1 block text-xs text-muted-foreground">{item.detail}</span>
                <small className="mt-2 block text-[10px] text-muted-foreground">{item.calls}</small>
              </button>
            ))}
          </div>
        </div>

        <label className="mission-inline-checkbox">
          <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
          允许将当前计划、薄弱点、模考摘要和资料片段发送给模型，并计入空间用量。
        </label>

        <div className="mission-action-row">
          <Button disabled={busy || !consent} onClick={() => void start()}>
            {busy ? <Loader2 className="animate-spin" /> : <Sparkles />}
            {busy ? "正在处理…" : run?.result ? "重新生成冲刺计划" : "生成 7 天冲刺计划"}
          </Button>
          <Button variant="outline" aria-expanded={historyOpen} onClick={() => setHistoryOpen(!historyOpen)}>
            <History />{historyOpen ? "收起历史" : "查看历史"}
          </Button>
        </div>
        {historyOpen && <div className="mission-action-row" aria-label="冲刺历史">
          {history.isPending && <p role="status">正在读取历史…</p>}
          {history.isError && <p role="alert">{describeError(history.error)}</p>}
          {history.data?.length === 0 && <p>暂无冲刺历史。</p>}
          {history.data?.map(item => <Button key={item.id} variant="outline" disabled={busy}
            aria-pressed={run?.id === item.id} onClick={() => {
              setRun(item);
              setSaved(false);
              setError(item.error_message || "");
              if (["queued", "running"].includes(item.status)) {
                setBusy(true);
                void poll(item.id).catch(failure => { setBusy(false); setError(describeError(failure)); });
              }
            }}>
            {MODES.find(option => option.id === item.mode)?.label} · {item.created_at && new Date(item.created_at).toLocaleString("zh-CN")} · {item.status}
          </Button>)}
        </div>}

        {error && <p role="alert" className="mission-error">{error}</p>}
        {busy && !run?.result && <p role="status" className="mission-muted">已提交到后台队列。单步/动态模式通常几十秒内完成；多 Agent 会多一次复核与计划修订。</p>}

        {run?.loop && (
          <section className="mission-note">
            <strong>执行摘要</strong>
            <p>
              终止：{run.loop.reason} · 模型调用 {run.loop.model_calls}/{run.loop.budget_model_calls}
              · 工具调用 {run.loop.tool_calls}/{run.loop.budget_tool_steps}
              {run.loop.truncated ? " · 输出被供应商截断" : ""}
            </p>
            {!!run.trace?.length && (
              <details className="mission-details">
                <summary>查看执行步骤</summary>
                {run.trace.map((step, index) => (
                  <p key={index}>
                    {step.type === "tool" ? "工具" : "模型"} · {step.name || "assistant"}
                    {step.decision ? ` · ${step.decision === "tool_call" ? "请求工具" : "给出结论"}` : ""}
                    {typeof step.count === "number" ? ` · ${step.count} 条` : ""}
                  </p>
                ))}
              </details>
            )}
          </section>
        )}

        {result && (
          <section className="grid gap-4">
            <div className="rounded-xl border border-primary/15 bg-primary/5 p-4">
              <p className="mission-eyebrow">SPRINT DIAGNOSIS</p>
              <h3 className="text-lg font-semibold">{result.summary}</h3>
              <p className="mission-muted mt-2">
                共 {result.days.length} 天 · {result.days.reduce((sum, day) => sum + day.minutes, 0)} 分钟
                · 下一次检查：{result.next_check}
              </p>
            </div>
            <div className="grid gap-3">
              {result.days.map((day) => (
                <article key={day.day} className="rounded-xl border border-border bg-card p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <strong>Day {day.day} · {day.focus}</strong>
                    <span className="mission-pill">{day.minutes} 分钟</span>
                  </div>
                  <div className="mt-3 grid gap-2">
                    {day.tasks.map((task, index) => (
                      <div key={`${day.day}-${index}`} className="mission-note">
                        <strong>{task.title}</strong>
                        <span className="mission-muted"> · {task.minutes} 分钟</span>
                        <p>验收：{task.acceptance}</p>
                      </div>
                    ))}
                  </div>
                  <p className="mission-muted mt-3">练习：{day.practice}</p>
                  <div className="mt-2 flex flex-wrap gap-1">
                    {day.evidence.map((ref) => <span key={ref} className="mission-pill">{ref}</span>)}
                  </div>
                </article>
              ))}
            </div>
            {!!result.risks.length && (
              <div className="mission-note">
                <strong>风险与待确认</strong>
                <ul className="mission-loop-list mt-2">
                  {result.risks.map((risk, index) => <li key={index}><span>{String(index + 1).padStart(2, "0")}</span>{risk}</li>)}
                </ul>
              </div>
            )}
            <div className="mission-action-row">
              <Button disabled={busy || saved} onClick={() => void save()}>
                {saved ? <Check /> : <ShieldCheck />}
                {saved ? "已保存到学习记录" : "确认并保存到学习记录"}
              </Button>
              <span className="mission-muted">只保存冲刺草稿，不自动改阶段任务；可在学习记录里回看。</span>
            </div>
          </section>
        )}
      </div>
    </Sheet>
  );
}
