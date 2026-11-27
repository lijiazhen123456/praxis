import { useState } from "react";
import { history, Link } from "umi";
import { useCurrentLearningPlan, useLearningPlans } from "@/services/learning";
import { Button } from "@/components/ui/button";
import { useMutation } from "@tanstack/react-query";
import { describeError } from "@/services/workbench";

export default function PersonalLearning({ mode }: { mode: "path" | "workshop" }) {
  const plans = useLearningPlans();
  const { plan, remember } = useCurrentLearningPlan(plans.plans);
  const [message, setMessage] = useState("");
  const progress = useMutation({
    mutationFn: async (key: string) => {
      if (!plan) return;
      const done = new Set(plan.progress.done || []);
      if (done.has(key)) done.delete(key); else done.add(key);
      return plans.save("put", `/${plan.id}/progress`, {
        expected_version: plan.version, done: [...done],
        notes: plan.progress.notes || {}, ratings: plan.progress.ratings || {},
      });
    },
    onSuccess: () => setMessage("实践进度已保存"),
    onError: e => { setMessage(describeError(e)); plans.refetch(); },
  });
  const url = plan ? `/${plan.kind === "exam" ? "exam" : "career"}?plan=${plan.id}` : "/missions";
  return <section className="rounded-2xl border border-border bg-card p-6 space-y-5">
    <h2 className="text-lg font-semibold">{mode === "path" ? "我的计划与能力阶段" : "我的计划实践任务"}</h2>
    {message && <p role={progress.isError ? "alert" : "status"}>{message}</p>}
    {plans.isPending && <p role="status">正在读取个人计划……</p>}
    {plans.isError && <p role="alert">计划读取失败。<Button variant="ghost" onClick={() => plans.refetch()}>重试</Button></p>}
    {!plans.isPending && !plans.isError && !plan && <div className="space-y-3">
      <p>还没有个人计划。先明确自己的岗位或考试目标，系统会引导你建立能力阶段与实践任务。</p>
      <Button asChild><Link to="/missions">创建我的成长计划</Link></Button>
    </div>}
    {plan && <>
      <label className="block text-sm">选择个人计划
        <select className="mt-2 w-full" value={plan.id} onChange={e => {
          const id = e.target.value;
          remember(id);
          setMessage("");
          history.replace(`${mode === "path" ? "/growth" : "/workshop"}?plan=${encodeURIComponent(id)}`);
        }}>
          {plans.plans.map(p => <option key={p.id} value={p.id}>{p.title} · {p.kind === "exam" ? "考试" : "岗位"}</option>)}
        </select>
      </label>
      <p className="text-sm text-muted-foreground">每周 {plan.weekly_hours} 小时 · 目标日期 {plan.target_date} · {plan.status === "active" ? "已确认" : "待编辑确认"}</p>
      {plan.curriculum ? <>
        <p>{plan.curriculum.summary}</p>
        {mode === "path" && <ul className="space-y-2">{plan.curriculum.skills.map((skill, i) => <li key={i}><strong>{skill.name}</strong>：{skill.criterion}</li>)}</ul>}
        <ol className="space-y-4 list-none !p-0">{plan.curriculum.stages.map((stage, i) => <li key={i} className="rounded-xl border border-border p-4">
          <h3 className="font-semibold">{i + 1}. {stage.title}</h3><p className="text-sm my-2">{stage.objective}</p>
          {stage.tasks.map((task, j) => <div key={j} className="border-t border-border py-3 text-sm">
            <p>{plan.progress.done?.includes(`${i}-${j}`) ? "已完成" : "待实践"} · {task.title} · {task.minutes} 分钟</p>
            <p className="mt-1 text-muted-foreground">验收：{task.acceptance}</p>
            {mode === "workshop" && <Button variant="outline" className="my-2 mr-3" disabled={progress.isPending || plan.status !== "active"} onClick={() => { setMessage(""); progress.mutate(`${i}-${j}`); }}>
              {plan.progress.done?.includes(`${i}-${j}`) ? "恢复为待实践" : "标记实践完成"}
            </Button>}
            {mode === "workshop" && <Link className="text-primary" to="/evidence" state={{ noteDraft: { kind: "笔记", title: `${plan.title} · ${task.title}`, content: `所属计划：${plan.title}\n阶段：${stage.title}\n实践任务：${task.title}\n验收要求：${task.acceptance}\n\n我的方案与实验：\n\n结果与反思：` } }}>记录本次实践</Link>}
          </div>)}
        </li>)}</ol>
        <p className="text-xs text-muted-foreground">完成标记保存到个人计划，可恢复为待实践。记录笔记不会自动完成任务；草稿计划需先确认。</p>
      </> : <p>该计划尚未确认课程。请先完善目标、生成或手工整理课程，再确认学习阶段。</p>}
      <Button asChild variant="outline"><Link to={url}>打开计划，编辑与保存进度</Link></Button>
    </>}
  </section>;
}
