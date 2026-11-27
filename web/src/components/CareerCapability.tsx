import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { describeError } from "@/services/workbench";
import { type LearningPlan, type PlanRun, useLearningPlans } from "@/services/learning";

export default function CareerCapability({ plan, stage }: { plan: LearningPlan; stage: number }) {
  const service = useLearningPlans("career");
  const skills = plan.curriculum?.skills ?? [];
  const [name, setName] = useState("");
  const [criterion, setCriterion] = useState("");
  const [chosen, setChosen] = useState("");
  const [consent, setConsent] = useState(false);
  const [runId, setRunId] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const skill = skills.find(item => item.name === chosen) ?? skills[0];
  const path = `/${plan.id}`;
  const runsPath = `${service.base}/learning-plans${path}/runs`;
  const query = useQuery({
    queryKey: ["career-capability-run", plan.id, runId],
    enabled: !!runId,
    queryFn: async () => {
      const { data } = await service.api.get<PlanRun[]>(runsPath, { params: { run_id: runId } });
      return data.find(item => item.id === runId) ?? null;
    },
    refetchInterval: state => state.state.data && !["queued", "running"].includes(state.state.data.status) ? false : 1500,
  });
  const run = query.data;
  const draft = run?.status === "ready" ? run.result?.stages[0] : undefined;
  const running = !!runId && (!run || ["queued", "running"].includes(run.status));
  const cutoff = new Date();
  cutoff.setUTCDate(cutoff.getUTCDate() - 180);
  const topic = skill?.name || plan.title;

  async function perform(operation: () => Promise<void>) {
    setBusy(true);
    setMessage("");
    try { await operation(); }
    catch (error) { setMessage(describeError(error)); }
    finally { setBusy(false); }
  }

  return <details className="mission-details" open>
    <summary>能力培养与项目实践</summary>
    <div className="mission-stack">
      <p>当前阶段：{plan.curriculum?.stages[stage]?.title}</p>
      <form className="mission-form" onSubmit={event => {
        event.preventDefault();
        if (!name.trim() || !criterion.trim()) return;
        void perform(async () => {
          await service.save("post", `${path}/career-skills`, {
            name: name.trim(), criterion: criterion.trim(), expected_version: plan.version,
          });
          setChosen(name.trim());
          setName("");
          setCriterion("");
          setMessage("能力已添加，可为当前阶段生成培养草稿。");
        });
      }}>
        <label>新增能力<input value={name} maxLength={80} required onChange={event => setName(event.target.value)} placeholder="例如：设计并验证检索增强系统" /></label>
        <label>能力验收标准<textarea value={criterion} maxLength={500} required onChange={event => setCriterion(event.target.value)} placeholder="例如：交付可复现的检索评估，说明召回与延迟的取舍" /></label>
        <Button type="submit" disabled={busy || !!runId}>添加能力</Button>
      </form>
      {skill && <>
        <label>培养能力<select value={skill.name} onChange={event => setChosen(event.target.value)}>
          {skills.map(item => <option key={item.name}>{item.name}</option>)}
        </select></label>
        <p>{skill.criterion}</p>
        <div className="flex flex-wrap gap-3">
          <a target="_blank" rel="noreferrer" href={`https://github.com/search?${new URLSearchParams({
            q: `${topic} pushed:>=${cutoff.toISOString().slice(0, 10)} archived:false`, type: "repositories", s: "stars", o: "desc",
          })}`}>查找近期活跃的 GitHub 项目</a>
          <a target="_blank" rel="noreferrer" href={`https://www.bing.com/search?${new URLSearchParams({
            q: `${topic} 官方发布 更新 技术实践 案例`,
          })}`}>查找技术动态与实践案例</a>
        </div>
        <label><input type="checkbox" checked={consent} onChange={event => setConsent(event.target.checked)} /> 同意将计划与资料发给已配置的模型</label>
        <Button type="button" disabled={!consent || busy || !!runId} onClick={() => void perform(async () => {
          const { data } = await service.api.post<PlanRun>(`${service.base}/learning-plans${path}/generate`, {
            request_id: crypto.randomUUID(), expected_version: plan.version, allow_external: true,
            stage_index: stage, career_skill: skill.name, instruction: "为选中的岗位能力补充可独立验收的实践、知识点和记忆卡。",
          });
          setRunId(data.id);
        })}>生成能力培养草稿</Button>
      </>}
      {running && <p role="status">{query.isError ? "当前无法读取生成状态。" : "正在生成培养草稿…"}</p>}
      {run?.status === "failed" && <p role="alert">{run.error_message || "培养草稿生成失败。"}</p>}
      {draft && <div className="mission-stack">
        <h3>审阅新增实践与知识点</h3>
        {draft.tasks.map((task, index) => <article key={index}><strong>{task.title} · {task.minutes} 分钟</strong><p className="whitespace-pre-wrap">{task.acceptance}</p></article>)}
        {draft.questions.map((question, index) => <details key={index}>
          <summary>{question.knowledge_point || question.question}</summary>
          <p className="whitespace-pre-wrap">{question.study_material}</p>
          <p className="whitespace-pre-wrap">{question.reference}</p>
        </details>)}
        <Button disabled={busy} onClick={() => void perform(async () => {
          await service.save("post", `${path}/stages/${stage}/confirm`, { expected_version: plan.version, run_id: run!.id, curriculum: run!.result });
          setRunId("");
          setMessage("已追加到当前阶段，已有计划与进度保留。");
        })}>确认加入当前阶段</Button>
      </div>}
      {runId && <Button type="button" variant="outline" onClick={() => setRunId("")}>收起草稿</Button>}
      {message && <p role="status">{message}</p>}
    </div>
  </details>;
}
