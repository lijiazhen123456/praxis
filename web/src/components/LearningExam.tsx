import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { describeError } from "@/services/workbench";
import { useLearningPlans } from "@/services/learning";

type Question = { module: string; question: string; options: string[] };
type Result = Question & { passed: boolean; correct: number; selected: number | null };
type Attempt = {
  id: string; mode: string; deadline: string;
  items: Question[]; answers: Record<string, number>; result?: Result[];
};
type ExamState = {
  attempt: Attempt | null; server_now: string;
  history: {
    id: string; correct: number; total: number; weak: string[];
    by_topic?: Record<string, { correct: number; total: number }>;
    items?: Result[];
  }[];
};
type Wrong = Question & { key: string; correct: number; reason: string; due: string };
type Point = {
  id: string; title: string; module: string;
  versions: { plan: string; version: number; content: string; sources: { filename: string; quote: string }[] }[];
};

export default function LearningExam({ planId, draftRunId }: { planId: string; draftRunId?: string }) {
  const { api, base } = useLearningPlans("exam");
  const path = `${base}/learning-plans/${planId}`;
  const [state, setState] = useState<ExamState>();
  const [wrong, setWrong] = useState<Wrong[]>();
  const [revealed, setRevealed] = useState<Record<string, boolean>>({});
  const [minutes, setMinutes] = useState(15);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [seconds, setSeconds] = useState(0);
  const attempt = state?.attempt;

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (failure) {
      const response = (failure as { response?: { data?: { message?: string } } }).response;
      setError(response?.data?.message || "操作失败，请重试。组卷需要至少两道参考答案不同的练习题。");
    } finally {
      setBusy(false);
    }
  }
  async function load() {
    setState((await api.get<ExamState>(`${path}/exam`)).data);
  }
  useEffect(() => {
    if (!attempt || attempt.result || !state) return;
    const offset = Date.parse(state.server_now) - Date.now();
    const update = () => {
      const left = Math.max(0, Math.ceil((Date.parse(attempt.deadline) - Date.now() - offset) / 1000));
      setSeconds(left);
      if (!left) {
        window.clearInterval(timer);
        void run(load);
      }
    };
    const timer = window.setInterval(update, 500);
    update();
    return () => window.clearInterval(timer);
  }, [state]);

  return <section className="mission-stack mission-exam-training">
    {error && <p role="alert">{error}</p>}
    <details id="exam-mock" className="mission-details" onToggle={event => {
      if (event.currentTarget.open) void run(load);
    }}>
      <summary>跨阶段诊断与模拟考试</summary>
      <p>从各阶段抽题，选项即时保存。重新打开本区即可恢复。交卷后自动判分。</p>
      {state && (!attempt || attempt.result) && <div className="mission-action-row">
        <label>考试时长 <select value={minutes} onChange={event => setMinutes(Number(event.target.value))}>
          {[5, 10, 15, 30].map(value => <option key={value} value={value}>{value} 分钟</option>)}
        </select></label>
        {(["diagnostic", "mock"] as const).filter(mode => !draftRunId || mode === "diagnostic").map(mode => <Button key={mode} disabled={busy}
          onClick={() => run(async () => {
            setState((await api.post<ExamState>(`${path}/exam`, { mode, minutes, draft_run_id: draftRunId })).data);
          })}>{mode === "diagnostic" ? "开始诊断" : "开始模拟考试"}</Button>)}
      </div>}
      {attempt && !attempt.result && <>
        <p>剩余 {Math.floor(seconds / 60)} 分 {seconds % 60} 秒</p>
        {attempt.items.map((item, index) => <fieldset className="mission-note" key={index}>
          <legend>{index + 1}. {item.question}</legend>
          {item.options.map((option, value) => <label key={value}>
            <input type="radio" name={`${attempt.id}-${index}`} disabled={busy || !seconds}
              checked={attempt.answers[index] === value} onChange={() => run(async () => {
                setState((await api.put<ExamState>(`${path}/exam/${attempt.id}`, { item: index, option: value })).data);
              })} /> {option}
          </label>)}
        </fieldset>)}
        <Button disabled={busy} onClick={() => run(async () => {
          setState((await api.post<ExamState>(`${path}/exam/${attempt.id}/submit`)).data);
        })}>提交试卷</Button>
      </>}
      {attempt?.result?.map((item, index) => <div className="mission-note" key={index}>
        <strong>{item.question}</strong>
        <p>{item.module} · {item.passed ? "正确" : item.selected == null ? "未作答" : "选择错误"}</p>
        <p>参考答案：{item.options[item.correct]}</p>
      </div>)}
      {state?.history.map(item => <details className="mission-details" key={item.id}>
        <summary>成绩 {item.correct}/{item.total} {item.weak.length ? `· 待补强 ${item.weak.join("、")}` : ""}</summary>
        {Object.entries(item.by_topic || {}).map(([topic, score]) => <p key={topic}>{topic} · {score.correct}/{score.total}</p>)}
        {item.items?.filter(question => !question.passed).map((question, index) =>
          <p key={index}>{question.question} · {question.selected == null ? "未作答" : "选择错误"}</p>)}
      </details>)}
    </details>
    <details className="mission-details" onToggle={event => {
      if (event.currentTarget.open) void run(async () => setWrong((await api.get<Wrong[]>(`${path}/exam-review`)).data));
    }}>
      <summary>到期错题复习</summary>
      {wrong?.length === 0 && <p>没有到期错题。</p>}
      {wrong?.map(item => <div className="mission-note" key={item.key}>
        <strong>{item.question}</strong><p>{item.module} · {item.reason} · 到期 {item.due}</p>
        <Button variant="outline" onClick={() => setRevealed({ ...revealed, [item.key]: true })}>核对答案</Button>
        {revealed[item.key] && <><p>{item.options[item.correct]}</p>
          {[false, true].map(remembered => <Button key={String(remembered)} variant="outline" disabled={busy}
            onClick={() => run(async () => {
              setWrong((await api.post<Wrong[]>(`${path}/exam-review/${item.key}`, { remembered })).data);
              setRevealed({ ...revealed, [item.key]: false });
            })}>{remembered ? "已掌握，延后复习" : "仍不熟，明天再练"}</Button>)}
        </>}
      </div>)}
    </details>
  </section>;
}

export function ExamKnowledgeSections({ api, base }: Pick<ReturnType<typeof useLearningPlans>, "api" | "base">) {
  const [points, setPoints] = useState<Point[]>();
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const modules = new Map<string, Point[]>();
  for (const point of points || []) {
    const group = modules.get(point.module) || [];
    group.push(point);
    modules.set(point.module, group);
  }

  async function search() {
    setBusy(true);
    setError("");
    try {
      setPoints((await api.get<Point[]>(`${base}/learning-plans/study-library`, { params: { q: query } })).data);
    } catch (failure) {
      setError(describeError(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="mission-details" onToggle={event => {
      if (event.currentTarget.open) void search();
    }}>
      <summary>跨计划查知识点</summary>
      <form className="mission-action-row" onSubmit={event => { event.preventDefault(); void search(); }}>
        <input aria-label="查找个人知识点" value={query} maxLength={120} onChange={event => setQuery(event.target.value)} />
        <Button type="submit" disabled={busy}>搜索知识点</Button>
      </form>
      {error && <p role="alert">{error}</p>}
      {points?.length === 0 && <p>没有匹配的知识点。</p>}
      {[...modules].map(([module, group]) => <section key={module} className="mission-stack">
        <h3>{module} · {group.length} 个知识点</h3>
        {group.map(point => <details className="mission-details" key={point.id}>
          <summary>{point.title} · {point.versions.length} 份讲解</summary>
          {point.versions.map((version, index) => <article className="mission-note" key={index}>
            <strong>{version.plan} · 版本 {version.version}</strong><p>{version.content}</p>
            {version.sources.length ? version.sources.map(source => <blockquote key={source.filename + source.quote}>{source.filename}：{source.quote}</blockquote>) : <small>计划讲解，待核实</small>}
          </article>)}
        </details>)}
      </section>)}
    </details>
  );
}
