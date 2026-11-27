import { useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "umi";
import {
  ArrowRight,
  Clock3,
  NotebookPen,
  Sparkles,
  Waypoints,
} from "lucide-react";
import { useSpace } from "@/services/v0";
import { describeError } from "@/services/workbench";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";
import { MissionCards } from "@/components/MissionKit";
import DailySummary from "@/components/DailySummary";
import RecentNews from "@/components/RecentNews";
import GitHubHot from "@/components/GitHubHot";
import WorkspaceChat from "@/components/WorkspaceChat";
import type { ChatSnapshot } from "@/components/WorkspaceChat";
import { useCurrentLearningPlan, useLearningPlans } from "@/services/learning";

type Task = { id: string; title: string };
type Home = {
  week_start: string;
  timezone: string;
  confirmed: { budget_minutes: number; draft: { used_minutes: number } } | null;
  next_task: Task | null;
  blocked: Task[];
  pending: Task[];
  open_session: { task_id?: string; started_at: string } | null;
};
const taskLink = (id: string) => `/evidence?task_id=${encodeURIComponent(id)}`;

export default function Today() {
  const analysisLookup = useRef(0);
  const [analysisError, setAnalysisError] = useState("");
  const [coachKey, setCoachKey] = useState(0);
  const [coachOpen, setCoachOpen] = useState(false);
  const [chatSuggestion, setChatSuggestion] = useState<{ prompt: string; key: string }>();
  const [chatSnapshot, setChatSnapshot] = useState<ChatSnapshot>();
  const { api, base, workspaceId } = useSpace();
  const learning = useLearningPlans();
  const { plan } = useCurrentLearningPlan(learning.plans);
  const review = useQuery({
    queryKey: ["learning-review-queue", workspaceId],
    queryFn: async () => (await api.get<unknown[]>(`${base}/learning-plans/review-queue`)).data,
  });
  const nextByModule = (["career", "exam"] as const).flatMap(kind => {
    const plans = learning.plans.filter(item => item.kind === kind && item.status === "active");
    const preferred = plans.find(item => item.id === plan?.id);
    return (preferred ? [preferred, ...plans.filter(item => item !== preferred)] : plans)
      .flatMap(item => {
        const completed = new Set(item.progress.done ?? []);
        const next = item.curriculum?.stages.flatMap((stage, i) =>
          stage.tasks.filter((_, j) => !completed.has(`${i}-${j}`)),
        )[0];
        return next ? [{ plan: item, next }] : [];
      }).slice(0, 1);
  });
  const home = useQuery({
    queryKey: ["home", workspaceId],
    queryFn: async () => (await api.get<Home>(`${base}/home`)).data,
    refetchInterval: 10000,
  });
  async function analyze(prompt: string, key: string) {
    const ticket = ++analysisLookup.current;
    setAnalysisError("");
    try {
      const { data: saved } = await api.post<{
        run: NonNullable<ChatSnapshot["current"]>["run"];
        conversation_id: string;
      } | null>(`${base}/ai/discovery-history`, { content: prompt, key });
      if (ticket !== analysisLookup.current) return;
      setChatSnapshot(saved?.run ? {
        draft: "", history: [], allow: false,
        config: { base_url: "", model: "", api_key: "" },
        conversationId: saved.conversation_id,
        current: { run: saved.run, question: prompt, test: false },
      } : undefined);
      setChatSuggestion(saved?.run ? undefined : { prompt, key });
      setCoachKey(ticket);
      setCoachOpen(true);
    } catch (error) {
      if (ticket === analysisLookup.current) setAnalysisError(describeError(error));
    }
  }
  const data = home.data;
  const budget = data?.confirmed?.budget_minutes ?? 0;
  const committed = data?.confirmed?.draft.used_minutes ?? 0;
  const remaining = budget - committed;
  const needs = [
    ...(data?.pending ?? []).map((task) => ({ ...task, pending: true })),
    ...(data?.blocked ?? []).map((task) => ({ ...task, pending: false })),
  ];

  return (
    <div className="today-workbench">
      <header className="loop-header">
        <div className="loop-header-copy">
          {data && <p className="loop-eyebrow">本周自 {data.week_start} 起</p>}
          <h1>成长实践台</h1>
          <p className="loop-subtitle">安排今日待办，继续各模块的学习计划。</p>
        </div>
        <div className="loop-header-actions">
          <Button asChild variant="outline"><Link to="/evidence"><NotebookPen />记一笔</Link></Button>
          <Button onClick={() => setCoachOpen(true)}><Sparkles />AI 教练</Button>
        </div>
      </header>
      <div className="today-priority-grid">
        <section className="praxis-panel today-tasks" aria-labelledby="today-actions">
          <h2 id="today-actions">今日待办</h2>
          <div className="today-task-list">
            {nextByModule.map(({ plan: item, next }) => (
              <Link key={item.id} className="mission-entry-link" to={`/${item.kind}?plan=${encodeURIComponent(item.id)}`}>
                <span><strong>{next.title}</strong><small>{item.kind === "exam" ? "考试备战" : "岗位成长"} · {item.title} · {next.minutes} 分钟</small></span>
                <ArrowRight size={16} />
              </Link>
            ))}
            <Link className="mission-entry-link" to="/practice">
              <span><strong>{review.isError ? "复习暂不可用" : review.isPending ? "正在读取复习" : `${review.data.length} 项待复习`}</strong>
                <small>打开今日复习队列</small></span><ArrowRight size={16} />
            </Link>
            {!nextByModule.length && !learning.isPending && !learning.isError &&
              <a className="mission-entry-link" href="#module-progress"><span><strong>选择学习计划</strong>
                <small>从模块进度里继续已有计划或创建目标</small></span><ArrowRight size={16} /></a>}
            {data?.next_task && <Link className="mission-entry-link" to={taskLink(data.next_task.id)}>
              <span><strong>{data.next_task.title}</strong><small>查看项目任务记录</small></span><ArrowRight size={16} />
            </Link>}
          </div>
          {learning.isError && <p className="mission-error" role="alert">计划读取失败。<Button variant="ghost" onClick={() => learning.refetch()}>重试</Button></p>}
          {!!needs.length && <details className="today-needs">
            <summary>需要处理 · {needs.length} 项</summary>
            <ul>{needs.map(task => <li key={task.id}>
              <span>{task.title} <small>{task.pending ? "待验收" : "已阻塞"}</small></span>
              <Link to={taskLink(task.id)}>{task.pending ? "查看记录" : "查看阻塞任务记录"}</Link>
            </li>)}</ul>
          </details>}
        </section>
        <div className="today-side">
          <DailySummary key={workspaceId} timezone={data?.timezone || "Asia/Shanghai"} />
          <section className="praxis-panel today-budget" aria-labelledby="today-budget">
            <h2 id="today-budget"><Clock3 size={18} />本周安排</h2>
            {data?.confirmed && <>
              <p>已承诺 {committed} 分钟 · {remaining >= 0 ? "剩余" : "超出"} {Math.abs(remaining)} 分钟</p>
              {budget > 0 && <progress aria-label="本周已承诺时间" max={budget} value={Math.min(budget, committed)} />}
            </>}
            {home.isPending && <p role="status">正在读取本周安排…</p>}
            {home.isError && <p role="alert">{describeError(home.error)} <Button size="sm" variant="ghost" onClick={() => home.refetch()}>重试</Button></p>}
            {data && !data.confirmed && <p>本周暂无已确认安排</p>}
            {data?.open_session && <p className="today-session">
              存在开放会话 · {new Date(data.open_session.started_at).toLocaleString("zh-CN")}
              {data.open_session.task_id && <Link to={taskLink(data.open_session.task_id)}>查看计时记录</Link>}
            </p>}
          </section>
        </div>
      </div>
      <section id="module-progress" aria-labelledby="module-progress-title">
        <h2 className="today-section-heading" id="module-progress-title">模块进度</h2>
        <MissionCards plans={learning.plans} loading={learning.isPending} failed={learning.isError} />
      </section>
      <section aria-labelledby="today-discovery">
        <h2 className="today-section-heading" id="today-discovery"><Waypoints size={20} />发现与学习</h2>
        {analysisError && <p role="alert" className="mission-error">{analysisError}</p>}
        <div className="today-discovery-grid">
          <RecentNews onAnalyze={analyze} />
          <GitHubHot onAnalyze={analyze} />
        </div>
      </section>
      <Sheet
        open={coachOpen}
        onOpenChange={(open) => {
          setCoachOpen(open);
          if (!open) setChatSuggestion(undefined);
        }}
        title="AI 成长教练"
      >
        <WorkspaceChat key={coachKey} category="discovery"
          suggestion={chatSuggestion}
          discoveryKey={chatSuggestion?.key}
          snapshot={chatSnapshot}
          onSnapshot={setChatSnapshot}
        />
      </Sheet>
    </div>
  );
}
