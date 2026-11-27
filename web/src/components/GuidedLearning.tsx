import { useEffect, useRef, useState, type ReactNode } from "react";
import CareerCapability from "@/components/CareerCapability";
import { Link, useLocation } from "umi";
import { useQuery } from "@tanstack/react-query";
import { Popconfirm } from "antd";
import {
  ArrowRight,
  BookOpen,
  Check,
  ChevronRight,
  Loader2,
  Plus,
  RefreshCw,
  Sparkles,
  Upload,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Panel } from "@/components/MissionKit";
import {
  LoopHeader,
  LoopNav,
  LoopOverview,
  LoopSection,
  type LoopStep,
} from "@/components/LearningLoop";
import QuickAsk from "@/components/QuickAsk";
import ExamSprintAgent from "@/components/ExamSprintAgent";
import LearningPdfReader from "@/components/LearningPdfReader";
import ReadingNote from "@/components/ReadingNote";
import { dueLabel, isDue, loadSchedule, scheduleCard, type ReviewGrade } from "@/lib/srs";
import LearningExam, { ExamKnowledgeSections } from "@/components/LearningExam";
import ExamResources from "@/components/ExamResources";
import {
  useLearningPlans,
  type LearningKind,
  type LearningPlan,
  type Curriculum,
  type PlanRun,
} from "@/services/learning";
import { describeError } from "@/services/workbench";
import { downloadBlob } from "@/services/v0";
import { useSystemChat } from "@/components/SystemChat";
import MarkdownReader, { isMarkdownFile, readMarkdown } from "@/components/MarkdownReader";

const labels = {
  career: {
    title: "岗位成长",
    target: "目标岗位 / 培养方向",
    hint: "例如：Java 后端工程师、产品经理、数据分析师……",
    detail: "从你想胜任的岗位出发，逐步明确能力与实践。",
  },
  exam: {
    title: "考试备战",
    target: "考试名称 / 学习目标",
    hint: "例如：日语 N2、注册会计师、系统架构设计师……",
    detail: "按你的考试与基础，建立可调整的备考计划。",
  },
};
const steps = ["明确目标", "了解起点", "补充资料", "生成与确认"];
function initialDate() {
  const d = new Date();
  d.setDate(d.getDate() + 90);
  return d.toISOString().slice(0, 10);
}
export default function GuidedLearning({ kind }: { kind: LearningKind }) {
  const service = useLearningPlans(kind);
  const location = useLocation();
  const [selected, setSelected] = useState(
    new URLSearchParams(location.search).get("plan") || "",
  );
  const [creating, setCreating] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<LearningPlan | null>(null);
  const plan = service.plans.find((p) => p.id === selected) || service.plans[0];
  const [title, setTitle] = useState("");
  const [goal, setGoal] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function deletePlan() {
    if (!deleteTarget) return;
    setBusy(true);
    setError("");
    try {
      await service.api.delete(`${service.base}/learning-plans/${deleteTarget.id}`, {
        params: { expected_version: deleteTarget.version },
      });
      service.cache.setQueriesData<LearningPlan[]>({ queryKey: ["learning-plans", service.workspaceId] },
        previous => previous?.filter(item => item.id !== deleteTarget.id));
      if (selected === deleteTarget.id) setSelected("");
      setDeleteTarget(null);
      await service.refetch();
    } catch (e) {
      setError(describeError(e));
    } finally {
      setBusy(false);
    }
  }
  async function create() {
    setBusy(true);
    setError("");
    try {
      const p = await service.save("post", "", {
        kind,
        title: title.trim(),
        target_date: initialDate(),
        weekly_hours: 5,
        profile: { goal, wizard_step: 1 },
      });
      setSelected(p.id);
      setCreating(false);
      setTitle("");
      setGoal("");
    } catch (e) {
      setError(describeError(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="mission-workspace">
      <LoopHeader
        eyebrow={kind === "exam" ? "EXAM STUDIO · 学习闭环" : "CAREER LAB · 学习闭环"}
        title={labels[kind].title}
        subtitle={`${labels[kind].detail}从目标、资料到知识点、练习、模拟和复盘，每一步都有记录，也能随时回到下一步。`}
        meta={
          <>
            <span>{plan ? `当前：${plan.title}` : "还没有计划"}</span>
            <span>{plan ? `目标 ${plan.target_date}` : "目标日期创建后设置"}</span>
            <span>{plan ? `每周 ${plan.weekly_hours} 小时` : "每周时间可调整"}</span>
            <span>知识点 · 练习 · 模拟 · 记忆卡 · 复盘</span>
          </>
        }
        actions={
          <>
            {plan && (
              <Button variant="outline" asChild>
                <Link to={`/practice?plan=${plan.id}`}>今日复习</Link>
              </Button>
            )}
            <Button
              onClick={() => {
                setCreating(true);
                setError("");
              }}
            >
              <Plus />
              创建新计划
            </Button>
          </>
        }
      />
      {kind === "career" && (
        <Link
          className="mission-entry-link"
          to={`/recruitment${plan ? `?plan=${plan.id}` : ""}`}
        >
          <span>
            <strong>从真实岗位，反推下一段成长路线</strong>
            <small>导入招聘网站岗位职责与应聘要求 · 深入学习 · 模拟面试</small>
          </span>
          <ArrowRight size={18} />
        </Link>
      )}
      <div className="mission-notice">
        <span className="mission-dot" />
        计划、资料和训练记录已接入后端 · 按当前用户与空间隔离 · 学习闭环可逐段回到任意一步
      </div>
      {service.isError && (
        <div role="alert" className="mission-error">
          {describeError(service.error)}{" "}
          <Button variant="outline" onClick={() => service.refetch()}>
            重新加载
          </Button>
        </div>
      )}
      {service.isPending && (
        <Panel>
          <p role="status">正在读取成长计划……</p>
        </Panel>
      )}
      {service.plans.length > 0 && (
        <Panel title="我的学习计划" eyebrow="PLAN LIBRARY">
          <ul className="mission-list">
            {service.plans.map(item => (
              <li key={item.id} className="mission-action-row">
                <Button variant={plan?.id === item.id && !creating ? "default" : "outline"}
                  onClick={() => { setSelected(item.id); setCreating(false); }}>
                  {item.title}
                </Button>
                <span>目标日期 {item.target_date} · {item.status === "active" ? "学习中" : "待确认"}</span>
                <Button variant="ghost" disabled={busy} aria-label={`删除计划 ${item.title}`}
                  onClick={() => { setDeleteTarget(item); setError(""); }}>删除</Button>
              </li>
            ))}
          </ul>
          {deleteTarget && <div className="mission-note" role="group" aria-label="确认删除考试计划">
            <p>删除《{deleteTarget.title}》后，该计划将从列表移除。</p>
            <Button variant="outline" disabled={busy} onClick={() => setDeleteTarget(null)}>取消</Button>
            <Button disabled={busy} onClick={deletePlan}>确认删除</Button>
            {error && <p role="alert">{error}</p>}
          </div>}
        </Panel>
      )}
      {(creating || (!service.isPending && !service.isError && !plan)) && (
        <Panel
          eyebrow="STEP 01 · START WITH YOUR GOAL"
          title="先说说，你想做到什么？"
        >
          <form
            className="mission-form"
            onSubmit={(e) => {
              e.preventDefault();
              create();
            }}
          >
            <label>
              {labels[kind].target}
              <input
                required
                maxLength={100}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder={labels[kind].hint}
              />
            </label>
            <label>
              你希望最终能做到什么？
              <textarea
                rows={4}
                maxLength={4000}
                value={goal}
                onChange={(e) => setGoal(e.target.value)}
                placeholder={
                  kind === "career"
                    ? "例如：能独立完成后端模块设计，在面试中解释性能与可靠性取舍。"
                    : "例如：能按时完成各科练习，在目标日期前完成一轮模拟与复盘。"
                }
              />
            </label>
            <p className="mission-note">
              不需要一开始就有完整计划。先确定方向，下一步一起梳理基础、时间和资料。
            </p>
            {error && (
              <p role="alert" className="mission-error">
                {error}
              </p>
            )}
            <div className="mission-action-row">
              <Button disabled={busy || !title.trim()} type="submit">
                {busy ? <Loader2 className="animate-spin" /> : <ArrowRight />}
                下一步：了解起点
              </Button>
              {creating && plan && (
                <Button variant="ghost" onClick={() => setCreating(false)}>
                  返回已有计划
                </Button>
              )}
            </div>
          </form>
        </Panel>
      )}
      {plan && !creating && (
        <>
          <PlanWorkbench key={plan.id} plan={plan} service={service} />
        </>
      )}
    </div>
  );
}
function PlanWorkbench({
  plan,
  service,
}: {
  plan: LearningPlan;
  service: ReturnType<typeof useLearningPlans>;
}) {
  const [sourceSearch, setSourceSearch] = useState("");
  const openChat = useSystemChat();
  const [guiding, setGuiding] = useState(plan.status !== "active");
  const [step, setStep] = useState(plan.profile.wizard_step || 0);
  const [form, setForm] = useState({
    title: plan.title,
    target_date: plan.target_date,
    weekly_hours: plan.weekly_hours,
    profile: { ...plan.profile },
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [consent, setConsent] = useState(false);
  const [draft, setDraft] = useState<Curriculum | null>(null);
  const [draftRun, setDraftRun] = useState<PlanRun | null>(null);
  const seenRun = useRef("");
  const [quick, setQuick] = useState(true);
  const resourcesModeKey = `praxis.exam.resources-only:${plan.id}`;
  const [resourcesOnly, setResourcesOnly] = useState(() => {
    try { return plan.kind === "exam" && localStorage.getItem(resourcesModeKey) === "1"; }
    catch { return false; }
  });
  function selectResourcesMode(value: boolean) {
    setResourcesOnly(value);
    try { localStorage.setItem(resourcesModeKey, value ? "1" : "0"); } catch { /* Storage is optional. */ }
  }
  const [contentMode, setContentMode] = useState("both");
  const pendingRequest = useRef<{ id: string; version: number; quick: boolean; mode: string } | null>(null);
  const runs = useQuery({
    queryKey: ["learning-plan-runs", plan.id],
    queryFn: async () =>
      (
        await service.api.get<PlanRun[]>(
          `${service.base}/learning-plans/${plan.id}/runs`,
        )
      ).data.filter(run => run.stage_index == null),
    refetchInterval: (query) =>
      ["queued", "running"].includes(query.state.data?.[0]?.status || "")
        ? 1200
        : false,
  });
  const run = runs.data?.[0];
  const running = ["queued", "running"].includes(run?.status || "");
  useEffect(() => {
    if (run?.status === "ready" && run.result && seenRun.current !== run.id) {
      seenRun.current = run.id;
      setDraft(run.result);
      setDraftRun(run);
    }
  }, [run]);
  async function operation(fn: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(describeError(e));
    } finally {
      setBusy(false);
    }
  }
  async function reloadPlan() {
    const result = await service.refetch();
    const fresh = result.data?.find((item) => item.id === plan.id);
    if (fresh) {
      setForm({
        title: fresh.title,
        target_date: fresh.target_date,
        weekly_hours: fresh.weekly_hours,
        profile: { ...fresh.profile },
      });
      setStep(fresh.profile.wizard_step || 0);
      setDraft(null);
      setDraftRun(null);
      seenRun.current = "";
      setError("");
    }
  }
  function setProfile(key: keyof LearningPlan["profile"], value: string) {
    setForm({ ...form, profile: { ...form.profile, [key]: value } });
  }
  function saveStep(next: number) {
    return operation(async () => {
      await service.save("put", `/${plan.id}`, {
        kind: plan.kind,
        ...form,
        expected_version: plan.version,
        profile: { ...form.profile, wizard_step: next },
      });
      setStep(next);
    });
  }
  function generate() {
    return operation(async () => {
      if (
        !pendingRequest.current ||
        pendingRequest.current.version !== plan.version ||
        pendingRequest.current.quick !== quick ||
        pendingRequest.current.mode !== contentMode
      )
        pendingRequest.current = {
          id: crypto.randomUUID(),
          version: plan.version,
          quick,
          mode: contentMode,
        };
      const response = await service.api.post(
        `${service.base}/learning-plans/${plan.id}/generate`,
        {
          request_id: pendingRequest.current.id,
          expected_version: plan.version,
          allow_external: consent,
          quick,
          content_mode: plan.kind === "exam" ? contentMode : "both",
        },
      );
      service.cache.setQueryData<PlanRun[]>(
        ["learning-plan-runs", plan.id],
        (previous) => [
          response.data,
          ...(previous || []).filter((r) => r.id !== response.data.id),
        ],
      );
      pendingRequest.current = null;
      await runs.refetch();
    });
  }
  function manual() {
    setDraftRun(null);
    setDraft(
      plan.curriculum || {
        summary: form.profile.goal || `围绕${plan.title}组织学习与实践`,
        assumptions: [],
        skills: [{ name: "", criterion: "" }],
        stages: [
          {
            title: "",
            objective: "",
            tasks: [{ title: "", minutes: 30, acceptance: "" }],
            questions: [],
          },
        ],
      },
    );
  }
  async function upload(file?: File) {
    if (!file) return;
    await operation(async () => {
      if (file.size > (plan.kind === "exam" ? 1024 ** 3 : 10 * 1024 ** 2)) {
        throw new Error(plan.kind === "exam" ? "文件不能超过 1 GB" : "文件不能超过 10 MB");
      }
      const data = new FormData();
      data.append("file", file);
      data.append("expected_version", String(plan.version));
      await service.save("post", `/${plan.id}/sources`, data);
    });
  }
  const stale = draftRun && draftRun.plan_version !== plan.version;
  const confirmableDraft = draft && {
    ...draft,
    stages: draft.stages.map(stage => ({
      ...stage,
      questions: stage.questions.filter(question =>
        question.question.trim() || question.reference.trim() || question.study_material?.trim()
        || question.module?.trim() || question.question_type?.trim() || question.source_quotes?.length
      ),
    })),
  };
  const incompleteQuestions = confirmableDraft?.stages.flatMap((stage, index) =>
    stage.questions.some(question => !question.question.trim() || !question.reference.trim())
      ? [index + 1] : []
  ) ?? [];
  const showTraining = !resourcesOnly && !guiding;
  const visibleSources = plan.sources.filter(source =>
    `${source.filename} ${source.text}`.toLowerCase().includes(sourceSearch.trim().toLowerCase()));
  function replaceSource(sourceId: string, file: File) {
    const form = new FormData();
    form.set("file", file);
    form.set("expected_version", String(plan.version));
    return service.save("put", `/${plan.id}/sources/${sourceId}`, form);
  }
  const library = (
    <details id="exam-learning-library" className="mission-details mt-5" open={!showTraining || plan.kind !== "exam"}>
          <summary>{plan.kind === "exam" ? "备考资料库" : "学习资料 · 任何阶段均可导入"}</summary>
          {plan.kind === "exam" && <div className="exam-library-tools">
            <ExamResources key={plan.id} plan={plan} service={service}
              onImport={() => { selectResourcesMode(false); setGuiding(true); setStep(3); }} />
            <ExamKnowledgeSections key={service.workspaceId} api={service.api} base={service.base} />
            <details className="mission-details">
              <summary>索引与同步</summary>
              <p>上传资料和确认后的备考知识会自动归入当前空间的知识库。</p>
              <div className="flex flex-wrap items-center gap-3">
              <Link to="/knowledge">索引状态与解析重试</Link>
              <Button variant="outline" disabled={busy || (!plan.sources.length && !plan.curriculum)}
                onClick={() => operation(() => service.save("post", `/${plan.id}/sync-library`))}>
                同步已有资料与知识点
              </Button>
              </div>
            </details>
          </div>}
          <input type="search" aria-label="搜索资料" className="chapter-result-search" placeholder="按文件名或预览正文搜索资料"
            value={sourceSearch} onChange={event => setSourceSearch(event.target.value)} />
                <div className="mission-list">
                  {!visibleSources.length && <p className="mission-muted">{sourceSearch.trim() ? "没有匹配的资料。" : "还没有资料。"}</p>}
                  {visibleSources.map((source) => (
                    <details
                      key={source.id}
                      className="mission-material-detail"
                    >
                      <summary>
                        {source.filename}
                        <span>{source.status === "failed" ? "解析失败 · 到知识库查看原因或重试"
                          : source.status === "unavailable" ? "索引不可用 · 可补同步"
                          : ["queued", "processing"].includes(source.status || "") ? "已上传 · 正在后台解析"
                          : `已解析 · ${source.has_more ? "首页" : ""}预览 ${source.text.length} 字`}</span>
                      </summary>
                      {isMarkdownFile(source.filename) ? <MarkdownReader filename={source.filename} planId={plan.id}
                        load={async () => readMarkdown((await service.api.get<Blob>(
                          `${service.base}/learning-plans/${plan.id}/sources/${source.id}/download`,
                          { responseType: "blob" },
                        )).data)}
                        saveOriginal={plan.status !== "archived" ? file => replaceSource(source.id, file) : undefined}
                        saveCopy={plan.status !== "archived" ? async (file) => {
                          const form = new FormData();
                          form.set("file", file);
                          form.set("expected_version", String(plan.version));
                          await service.save("post", `/${plan.id}/sources`, form);
                        } : undefined} /> : /\.pdf$/i.test(source.filename) ? (
                          <LearningPdfReader api={service.api} filename={source.filename}
                            url={`${service.base}/learning-plans/${plan.id}/sources/${source.id}/download`}>
                            <details className="mission-details">
                              <summary>查看提取文字</summary>
                              <SourceReader source={source} planId={plan.id} service={service} adjustable />
                            </details>
                          </LearningPdfReader>
                        ) : <>
                          <SourceReader source={source} planId={plan.id} service={service} />
                          <ReadingNote filename={source.filename} />
                        </>}
                      {!!source.text && !isMarkdownFile(source.filename) && <Button variant="outline" onClick={() => openChat(
                        "", JSON.stringify({ filename: source.filename, text: source.text.slice(0, 9000) }), plan.id,
                      )}>就此资料提问</Button>}
                      <div className="mission-action-row mt-3">
                        <Button
                          variant="outline"
                          size="sm"
                          disabled={busy}
                          onClick={() =>
                            operation(() =>
                              downloadBlob(
                                service.api,
                                `${service.base}/learning-plans/${plan.id}/sources/${source.id}/download`,
                                source.filename,
                              ),
                            )
                          }
                        >
                          下载原件
                        </Button>
                        <label className="chapter-source-replace">
                          替换原件
                          <input type="file" aria-label={`替换 ${source.filename}`} disabled={busy || plan.status === "archived"}
                            accept=".txt,.md,.pdf,.docx,.doc" onChange={event => {
                              const file = event.target.files?.[0];
                              event.target.value = "";
                              if (!file) return;
                              void operation(() => replaceSource(source.id, file));
                            }} />
                        </label>
                        <Popconfirm title="从本计划移除这份资料？" onConfirm={() =>
                            operation(() => service.save("delete", `/${plan.id}/sources/${source.id}?expected_version=${plan.version}`))}>
                        <Button
                          variant="ghost"
                          size="sm"
                          disabled={busy}
                        >
                          移除资料
                        </Button>
                        </Popconfirm>
                      </div>
                    </details>
                  ))}
                </div>
                <details className="mission-details">
                  <summary>上传资料与更新计划</summary>
                  <div className="library-update-grid">
                  <div><strong>上传文件</strong>
                  <p className="mission-muted">TXT、MD、PDF、DOCX、DOC · 每份最多 {plan.kind === "exam" ? "1 GB" : "10 MB"}</p>
                    <input aria-label="上传计划资料" type="file" accept=".txt,.md,.pdf,.docx,.doc" disabled={busy}
                      onChange={event => { void upload(event.target.files?.[0]); event.target.value = ""; }} />
                  </div>
                  <div><strong>更新计划</strong>
                  <p className="mission-muted">根据已上传的资料生成计划草稿</p>
                  <Button variant="outline" disabled={busy || running} onClick={() => {
                    setGuiding(true); setStep(3);
                  }}>根据最新资料重新生成计划与题目</Button>
                  </div>
                  </div>
                </details>
        </details>
  );
  return (
    <div className="mission-stack">
      <Panel
        title={plan.title}
        eyebrow={
          guiding
            ? `STEP ${String(step + 1).padStart(2, "0")} · 逐步构建你的计划`
            : "YOUR PERSONAL LEARNING PLAN"
        }
        action={
          <div className="mission-action-row">
            <span className="mission-pill">
              {plan.status === "active" ? "已确认 · 学习中" : "草稿 · 待确认"}
            </span>
            {!guiding && (
              <Button
                variant="outline"
                onClick={() => {
                  setGuiding(true);
                  setStep(0);
                }}
              >
                调整目标与计划
              </Button>
            )}
          </div>
        }
      >
        {plan.kind === "exam" && <>
          <label><input type="checkbox" checked={resourcesOnly} onChange={event => selectResourcesMode(event.target.checked)} /> 仅用资料学习，隐藏计划与 AI 练习</label>
        </>}
        {resourcesOnly && plan.kind === "exam" ? null : guiding ? (
          <>
            <div className="mission-guide-steps">
              {steps.map((label, i) => (
                <div
                  key={label}
                  className={
                    i === step ? "current" : i < step ? "complete" : ""
                  }
                >
                  <span>{i < step ? <Check size={12} /> : i + 1}</span>
                  {label}
                </div>
              ))}
            </div>
            {step === 0 && (
              <div className="mission-form">
                <label>
                  {labels[plan.kind].target}
                  <input
                    required
                    maxLength={100}
                    value={form.title}
                    onChange={(e) =>
                      setForm({ ...form, title: e.target.value })
                    }
                  />
                </label>
                <label>
                  最终希望做到什么？
                  <textarea
                    rows={4}
                    value={form.profile.goal}
                    maxLength={4000}
                    onChange={(e) => setProfile("goal", e.target.value)}
                  />
                </label>
              </div>
            )}
            {step === 1 && (
              <div className="mission-form">
                <div className="mission-two-col">
                  <label>
                    目前的知识与经验
                    <textarea
                      rows={5}
                      value={form.profile.baseline}
                      maxLength={4000}
                      onChange={(e) => setProfile("baseline", e.target.value)}
                      placeholder="学过什么？做过什么？哪些还不熟悉？"
                    />
                  </label>
                  <label>
                    偏好的学习方式与限制
                    <textarea
                      rows={5}
                      value={form.profile.preferences}
                      maxLength={2000}
                      onChange={(e) =>
                        setProfile("preferences", e.target.value)
                      }
                      placeholder="例如：工作日晚间学习，希望多实践、少看长视频。"
                    />
                  </label>
                </div>
                <div className="mission-form-grid">
                  <label>
                    目标完成日期
                    <input
                      type="date"
                      required
                      value={form.target_date}
                      onChange={(e) =>
                        setForm({ ...form, target_date: e.target.value })
                      }
                    />
                  </label>
                  <label>
                    每周可投入小时
                    <input
                      type="number"
                      required
                      min={1}
                      max={40}
                      value={form.weekly_hours}
                      onChange={(e) =>
                        setForm({
                          ...form,
                          weekly_hours: Number(e.target.value),
                        })
                      }
                    />
                  </label>
                </div>
                {plan.kind === "exam" && (
                  <p className="mission-note">
                    请自己确认报考规则和正式考期。目标完成日期可以是备考里程碑，不会被视作已验证的考试日期。
                  </p>
                )}
              </div>
            )}
            {step === 2 && (
              <div className="mission-form">
                <p className="mission-muted">
                  可以完全由系统协助规划，也可以导入岗位要求、培训培养计划、考试大纲或教材章节。上传不是必填项。
                </p>
                <label>
                  补充要求 / 粘贴已有计划
                  <textarea
                    rows={6}
                    value={form.profile.requirements}
                    maxLength={10000}
                    onChange={(e) => setProfile("requirements", e.target.value)}
                    placeholder="希望掌握哪些技能？已有怎样的课程或训练安排？"
                  />
                </label>
              </div>
            )}
            {step < 3 && (
              <div className="mission-action-row mt-6">
                {step > 0 ? (
                  <Button
                    variant="outline"
                    disabled={busy}
                    onClick={() => setStep(step - 1)}
                  >
                    上一步
                  </Button>
                ) : (
                  <span />
                )}
                <Button
                  disabled={
                    busy ||
                    !form.title.trim() ||
                    !form.target_date ||
                    form.weekly_hours < 1 ||
                    form.weekly_hours > 40
                  }
                  onClick={() => saveStep(step + 1)}
                >
                  {busy ? <Loader2 className="animate-spin" /> : <ArrowRight />}
                  保存并继续
                </Button>
              </div>
            )}
            {step === 3 && (
              <div className="mission-stack">
                <div className="mission-two-col">
                  <div>
                    <h3 className="text-lg font-semibold">
                      系统帮你整理，决定权仍在你。
                    </h3>
                    <p className="mission-muted mt-3">
                      根据目标、起点、时间和资料，生成能力项、阶段任务、验收标准与练习问题。每阶段默认6道题，覆盖概念、辨析和案例。生成后先编辑确认。
                    </p>
                    <div className="mission-note mt-4">
                      将发送：{plan.title}、目标描述、基础、学习偏好、补充要求及{" "}
                      {plan.sources.length}{" "}
                      份资料正文。使用空间页面模型配置，未配置时使用后端默认配置；计入
                      AI 预算。
                    </div>
                    <label className="mission-inline-checkbox mt-4">
                      <input
                        type="checkbox"
                        checked={consent}
                        onChange={(e) => setConsent(e.target.checked)}
                      />
                      同意将上述内容发送给模型服务
                    </label>
                    {plan.kind === "exam" && <label>AI 生成内容<select value={contentMode} disabled={busy || running}
                      onChange={event => setContentMode(event.target.value)}>
                      <option value="both">知识点与题目</option>
                      <option value="knowledge">仅知识点</option>
                      <option value="questions">仅题目</option>
                      <option value="outline">只生成计划，不生成知识点和题目</option>
                    </select></label>}
                    <label className="mission-inline-checkbox mt-4">
                      <input type="checkbox" checked={quick} disabled={running || busy}
                        onChange={e => setQuick(e.target.checked)} />
                      快速生成（具体阶段、章节考点、背题和应用练习，确认后可逐阶段扩展）
                    </label>
                    <div className="mission-action-row mt-4">
                      <Button
                        disabled={!consent || busy || running}
                        onClick={generate}
                      >
                        {running ? (
                          <Loader2 className="animate-spin" />
                        ) : (
                          <Sparkles />
                        )}
                        {running ? "生成中，可稍后回来" : "生成个性化学习计划"}
                      </Button>
                      <Button
                        variant="outline"
                        disabled={busy || running}
                        onClick={manual}
                      >
                        手工整理计划
                      </Button>
                    </div>
                    <Button
                      variant="ghost"
                      className="mt-3"
                      disabled={busy || running}
                      onClick={() => setStep(2)}
                    >
                      返回补充资料
                    </Button>
                  </div>
                  <div className="mission-note">
                    系统不会承诺录用或考试合格。资料不足和未验证的规则会列为待确认事项；未知结果不自动重试，避免重复付费。
                  </div>
                </div>
                {runs.isError && (
                  <p role="alert" className="mission-error">
                    生成状态读取失败，请刷新后查看已有运行。
                    <Button variant="ghost" onClick={() => runs.refetch()}>
                      重查状态
                    </Button>
                  </p>
                )}
                {run && (
                  <div role="status" className="mission-note">
                    最近生成：{run.status} · {run.model}
                    {run.token_budget_warning && <p>{run.token_budget_warning}</p>}
                    {run.error_message && ` · ${run.error_message}`}
                  </div>
                )}
                {draft && (
                  <>
                    <CurriculumEditor value={draft} onChange={setDraft} />
                    {incompleteQuestions.length > 0 && (
                      <p role="alert" className="mission-error">
                        阶段 {incompleteQuestions.join("、")} 有练习未填完整。请补齐题目和参考答案，或移除此题。
                      </p>
                    )}
                    {stale && (
                      <p role="alert" className="mission-error">
                        目标或资料已更新，此草稿已过期。请重新生成，或选择手工整理并核对内容。
                      </p>
                    )}
                    <Button
                      disabled={busy || running || !!stale || incompleteQuestions.length > 0}
                      onClick={() =>
                        operation(async () => {
                          await service.save("post", `/${plan.id}/confirm`, {
                            expected_version: plan.version,
                            run_id: draftRun?.id || null,
                            curriculum: confirmableDraft,
                          });
                          setGuiding(false);
                        })
                      }
                    >
                      <Check />
                      确认并开始学习
                    </Button>
                    <p className="mission-muted">
                      全空练习会自动跳过。重新确认会建立新版本，并清空上一版的勾选进度。
                    </p>
                  </>
                )}
              </div>
            )}
          </>
        ) : (
          <Training plan={plan} save={service.save} library={library} />
        )}
        {plan.kind === "exam" && !resourcesOnly && guiding && draftRun?.status === "ready" && !plan.curriculum &&
          <LearningExam key={plan.id} planId={plan.id} draftRunId={draftRun.id} />}
        {!showTraining && library}
        {error && (
          <div role="alert" className="mission-error mt-5">
            {error}
            <Button variant="ghost" onClick={reloadPlan}>
              <RefreshCw />
              重新加载计划
            </Button>
          </div>
        )}
      </Panel>
    </div>
  );
}
function CurriculumEditor({
  value,
  onChange,
}: {
  value: Curriculum;
  onChange: (value: Curriculum) => void;
}) {
  function editStage(
    index: number,
    patch: Partial<Curriculum["stages"][number]>,
  ) {
    onChange({
      ...value,
      stages: value.stages.map((s, i) =>
        i === index ? { ...s, ...patch } : s,
      ),
    });
  }
  return (
    <div className="mission-stack">
      <label className="mission-draft">
        路径说明
        <textarea
          rows={3}
          value={value.summary}
          onChange={(e) => onChange({ ...value, summary: e.target.value })}
        />
      </label>
      {value.assumptions.length > 0 && (
        <div className="mission-note">
          待确认：{value.assumptions.join("；")}
        </div>
      )}
      <h3 className="font-semibold">能力与达标标准</h3>
      {value.skills.map((skill, index) => (
        <div key={index} className="mission-form-grid">
          <label className="mission-draft">
            能力名称 {index + 1}
            <input
              maxLength={80}
              value={skill.name}
              onChange={(e) =>
                onChange({
                  ...value,
                  skills: value.skills.map((s, i) =>
                    i === index ? { ...s, name: e.target.value } : s,
                  ),
                })
              }
            />
          </label>
          <label className="mission-draft">
            能力标准 {index + 1}
            <input
              maxLength={500}
              value={skill.criterion}
              onChange={(e) =>
                onChange({
                  ...value,
                  skills: value.skills.map((s, i) =>
                    i === index ? { ...s, criterion: e.target.value } : s,
                  ),
                })
              }
            />
          </label>
        </div>
      ))}
      <Button
        variant="outline"
        disabled={value.skills.length >= 10}
        onClick={() =>
          onChange({
            ...value,
            skills: [...value.skills, { name: "", criterion: "" }],
          })
        }
      >
        <Plus />
        增加能力项
      </Button>
      {value.stages.map((stage, index) => (
        <Panel
          key={index}
          title={`阶段 ${index + 1}`}
          action={
            <Button
              variant="ghost"
              disabled={value.stages.length === 1}
              onClick={() =>
                onChange({
                  ...value,
                  stages: value.stages.filter((_, i) => i !== index),
                })
              }
            >
              移除阶段
            </Button>
          }
        >
          <div className="mission-form">
            <label>
              阶段名称 {index + 1}
              <input
                value={stage.title}
                maxLength={100}
                onChange={(e) => editStage(index, { title: e.target.value })}
              />
            </label>
            <label>
              阶段目标 {index + 1}
              <textarea
                rows={2}
                value={stage.objective}
                maxLength={600}
                onChange={(e) =>
                  editStage(index, { objective: e.target.value })
                }
              />
            </label>
            {stage.tasks.map((task, j) => (
              <div key={j} className="mission-task-editor">
                <label>
                  任务 {index + 1}-{j + 1}
                  <input
                    value={task.title}
                    maxLength={150}
                    onChange={(e) =>
                      editStage(index, {
                        tasks: stage.tasks.map((t, k) =>
                          k === j ? { ...t, title: e.target.value } : t,
                        ),
                      })
                    }
                  />
                </label>
                <label>
                  预计分钟
                  <input
                    type="number"
                    min={5}
                    max={2400}
                    value={task.minutes}
                    onChange={(e) =>
                      editStage(index, {
                        tasks: stage.tasks.map((t, k) =>
                          k === j
                            ? { ...t, minutes: Number(e.target.value) }
                            : t,
                        ),
                      })
                    }
                  />
                </label>
                <label>
                  验收标准
                  <input
                    value={task.acceptance}
                    maxLength={600}
                    onChange={(e) =>
                      editStage(index, {
                        tasks: stage.tasks.map((t, k) =>
                          k === j ? { ...t, acceptance: e.target.value } : t,
                        ),
                      })
                    }
                  />
                </label>
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={stage.tasks.length === 1}
                  onClick={() =>
                    editStage(index, {
                      tasks: stage.tasks.filter((_, k) => k !== j),
                    })
                  }
                >
                  移除任务
                </Button>
              </div>
            ))}
            <Button
              variant="outline"
              disabled={stage.tasks.length >= 6}
              onClick={() =>
                editStage(index, {
                  tasks: [
                    ...stage.tasks,
                    { title: "", minutes: 30, acceptance: "" },
                  ],
                })
              }
            >
              <Plus />
              增加阶段任务
            </Button>
            {stage.questions.map((q, i) => (
              <details className="mission-details" key={i}>
                <summary>第 {i + 1} 题 · {q.question.trim() || "未填写题目"}</summary>
                <p>{q.reference}</p>
                <label>题目<textarea value={q.question} maxLength={1000}
                  onChange={event => editStage(index, { questions: stage.questions.map((item, n) => n === i ? { ...item, question: event.target.value } : item) })} /></label>
                <label>学习讲解<textarea value={q.study_material || ""} maxLength={4000}
                  onChange={event => editStage(index, { questions: stage.questions.map((item, n) => n === i ? { ...item, study_material: event.target.value } : item) })} /></label>
                <label>参考答案<textarea value={q.reference} maxLength={2000}
                  onChange={event => editStage(index, { questions: stage.questions.map((item, n) => n === i ? { ...item, reference: event.target.value } : item) })} /></label>
                <Button variant="ghost" onClick={() => editStage(index, { questions: stage.questions.filter((_, n) => n !== i) })}>移除此题</Button>
              </details>
            ))}
            <Button variant="outline" disabled={stage.questions.length >= 48}
              onClick={() => editStage(index, { questions: [...stage.questions, { question: "", reference: "", study_material: "" }] })}>
              <Plus />增加练习题（{stage.questions.length}/48）
            </Button>
          </div>
        </Panel>
      ))}
      <Button
        variant="outline"
        disabled={value.stages.length >= 6}
        onClick={() =>
          onChange({
            ...value,
            stages: [
              ...value.stages,
              {
                title: "",
                objective: "",
                tasks: [{ title: "", minutes: 30, acceptance: "" }],
                questions: [],
              },
            ],
          })
        }
      >
        <Plus />
        增加学习阶段
      </Button>
    </div>
  );
}
function SourceReader({ source, planId, service, adjustable = false }: {
  source: LearningPlan["sources"][number];
  planId: string;
  service: Pick<ReturnType<typeof useLearningPlans>, "api" | "base" | "workspaceId">;
  adjustable?: boolean;
}) {
  const [page, setPage] = useState(1);
  const [expanded, setExpanded] = useState(false);
  const [fontSize, setFontSize] = useState(16);
  const next = useQuery({
    queryKey: ["learning-source-preview", service.workspaceId, planId, source.id, page],
    enabled: page > 1,
    queryFn: async () => (await service.api.get<typeof source>(
      `${service.base}/learning-plans/${planId}/sources/${source.id}/preview`, { params: { page } },
    )).data,
  });
  const current = page === 1 ? source : next.data;
  return <div className="mission-stack">
    {adjustable && current?.text && <label className="learning-pdf-actions">文字字号
      <select value={fontSize} onChange={event => setFontSize(Number(event.target.value))}>
        {[14, 16, 18, 20, 24].map(size => <option key={size} value={size}>{size} px</option>)}
      </select>
    </label>}
    {current?.text ? <p className={`mission-source-text${expanded ? " mission-source-expanded" : ""}`}
      style={adjustable ? { fontSize } : undefined}>{current.text}</p>
      : next.isFetching ? <p role="status">正在读取第 {page} 页…</p>
      : next.isError ? <p role="alert">{describeError(next.error)}</p>
      : <p>当前没有可预览的解析文字。</p>}
    <div className="mission-action-row" aria-label="资料预览翻页">
      {current?.text && <Button variant="outline" size="sm" onClick={() => setExpanded(!expanded)}>{expanded ? "收起本页" : "展开本页全部文字"}</Button>}
      {(source.has_more || page > 1) && <>
        <Button variant="outline" size="sm" disabled={page === 1} onClick={() => setPage(page - 1)}>上一页资料</Button>
        <span aria-live="polite">第 {page} 页{current && !current.has_more ? " · 最后一页" : ""}</span>
        <Button variant="outline" size="sm" disabled={!current?.has_more || next.isFetching} onClick={() => setPage(page + 1)}>下一页资料</Button>
      </>}
      {next.isError && <Button variant="outline" size="sm" onClick={() => next.refetch()}>重试</Button>}
    </div>
  </div>;
}

function revealStageSection(id: string) {
  const target = document.getElementById(id);
  for (let node = target; node; node = node.parentElement) {
    if (node instanceof HTMLDetailsElement) node.open = true;
  }
  target?.scrollIntoView({ block: "start" });
}

function Training({
  plan,
  save,
  library,
}: {
  plan: LearningPlan;
  save: ReturnType<typeof useLearningPlans>["save"];
  library?: ReactNode;
}) {
  const [stage, setStage] = useState(0);
  const [chapterSelection, setChapterSelection] = useState("");
  const [sectionSelection, setSectionSelection] = useState("");
  const [manualChapter, setManualChapter] = useState("");
  // 生成面板与同意项由父层持有；小节改为多选，runToken 递增即触发一次生成。
  const [inlineMemory, setInlineMemory] = useState<string>();
  const [inlineAnswer, setInlineAnswer] = useState(false);
  const [sectionPicks, setSectionPicks] = useState<string[]>([]);
  const [sectionMenuOpen, setSectionMenuOpen] = useState(false);
  const [runToken, setRunToken] = useState(0);
  const [lookupToken, setLookupToken] = useState(0);
  const [mapMode, setMapMode] = useState<"chapters" | "exam">("chapters");
  const { api, base, workspaceId } = useLearningPlans("exam");
  const outline = useQuery({
    queryKey: ["exam-chapter-outline", plan.id, plan.version],
    enabled: plan.kind === "exam" && stage === 0 && plan.sources.length > 0,
    queryFn: async () => (await api.get<{ name: string; source: string; topics?: string[] }[]>(
      `${base}/learning-plans/${plan.id}/chapter-outline`,
    )).data,
  });
  const [selectedPracticeMode, setPracticeMode] = useState<"study" | "answer" | "cards">("study");
  const practiceMode = plan.kind === "exam" ? "answer" : selectedPracticeMode;
  const [memoryIndex, setMemoryIndex] = useState<number>();
  const [revealed, setRevealed] = useState<Record<string, boolean>>({});
  const [reviewOnly, setReviewOnly] = useState(false);
  const [questionType, setQuestionType] = useState("");
  const [module, setModule] = useState("");
  const [questionCount, setQuestionCount] = useState(6);
  const [done, setDone] = useState(plan.progress.done || []);
  const [ratings, setRatings] = useState(plan.progress.ratings || {});
  const [notes, setNotes] = useState(plan.progress.notes || {});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [loopStep, setLoopStep] = useState("overview");
  const [careerCardDeck, setCareerCardDeck] = useState(false);
  const [recordFilter, setRecordFilter] = useState<"all" | "due" | "weak">("all");
  const [sprintOpen, setSprintOpen] = useState(false);
  useEffect(() => {
    setDone(plan.progress.done || []);
    setRatings(plan.progress.ratings || {});
    setNotes(plan.progress.notes || {});
  }, [plan.version]);
  const curriculum = plan.curriculum!;
  const current = curriculum.stages[stage] || curriculum.stages[0] || { title: "待生成学习阶段", objective: "请调整目标并重新生成学习计划", tasks: [], questions: [] };
  const chapterPoints = new Map<string, { question: typeof current.questions[number]; index: number }[]>();
  const detectedChapters = outline.data || [];
  const normalizeHeading = (name: string) => name.trim().replace(/[\s…·.]+\d+$/, "").replace(/[\s:：·,，、。\-—()（）【】[\]]+/g, "").toLowerCase();
  const chapterTitleKey = (name: string) => normalizeHeading(name.replace(
    /^\s*(?:第\s*[\d一二三四五六七八九十百零〇]+\s*[章节篇]|chapter\s+\d+)\s*/i, "",
  ));
  // 目录行常带「………… 3」这类页码引导符，显示前清掉，避免下拉框被撑乱。
  const shortChapter = (name: string) => {
    const cleaned = name
      .replace(/[….·]{2,}\s*\d{0,4}\s*$/g, "")
      .replace(/[….·]{3,}/g, " ")
      .replace(/\s+\d{1,4}$/g, "")
      .replace(/\s+/g, " ")
      .trim();
    return cleaned.length > 42 ? `${cleaned.slice(0, 42)}…` : cleaned || name;
  };
  const resolveChapter = (name: string) => {
    const exact = detectedChapters.find(item => normalizeHeading(item.name) === normalizeHeading(name));
    const titleMatches = detectedChapters.filter(item => chapterTitleKey(item.name) === chapterTitleKey(name));
    return exact?.name || (titleMatches.length === 1 ? titleMatches[0].name : name);
  };
  current.questions.forEach((question, index) => {
    const chapter = resolveChapter(question.module || current.title);
    const points = chapterPoints.get(chapter) || [];
    points.push({ question, index });
    chapterPoints.set(chapter, points);
  });
  const exam = plan.kind === "exam";
  const allQuestions = curriculum.stages.flatMap((item, stageIndex) =>
    item.questions.map((question, questionIndex) => ({ question, stageIndex, questionIndex })),
  ).filter(item => !item.question.study_only);
  const answeredCount = allQuestions.filter(({ stageIndex, questionIndex }) =>
    notes[`question-${stageIndex}-${questionIndex}`]?.trim(),
  ).length;
  const knowledgeCount = allQuestions.filter(({ question }) =>
    !!question.study_material || !!question.exam_notes,
  ).length;
  const rememberedCount = allQuestions.filter(({ stageIndex, questionIndex }) =>
    notes[`memory-${stageIndex}-${questionIndex}`] === "remembered",
  ).length;
  const srsSchedule = loadSchedule(notes["srs"]);
  const learnedCards = allQuestions.filter(({ stageIndex, questionIndex }) =>
    srsSchedule[`${stageIndex}-${questionIndex}`],
  ).length;
  const dueCards = allQuestions.filter(({ stageIndex, questionIndex }) => {
    const state = srsSchedule[`${stageIndex}-${questionIndex}`];
    return !!state && isDue(state);
  }).length;
  const taskTotal = curriculum.stages.reduce((sum, item) => sum + item.tasks.length, 0);
  const taskDone = done.filter(id => {
    const [stageIndex, taskIndex] = id.split("-").map(Number);
    return !!curriculum.stages[stageIndex]?.tasks[taskIndex];
  }).length;
  const latestAssessment = notes[`assessment-latest-${stage}`];
  const weakLines = (latestAssessment || "").split("\n").filter(line => line.startsWith("待补强："));
  const examOverview = useQuery({
    queryKey: ["exam-overview", plan.id, plan.version],
    enabled: exam,
    queryFn: async () => (await api.get<{
      history: { id: string; correct: number; total: number; weak: string[] }[];
    }>(`${base}/learning-plans/${plan.id}/exam`)).data,
  });
  const mockHistory = examOverview.data?.history || [];
  const bestMock = mockHistory.reduce(
    (best, item) => (item.total ? Math.max(best, item.correct / item.total) : best),
    0,
  );
  const practiceValue = allQuestions.length ? answeredCount / allQuestions.length : 0;
  const cardValue = allQuestions.length ? rememberedCount / allQuestions.length : 0;
  const taskValue = taskTotal ? taskDone / taskTotal : 0;
  const mockValue = exam ? Math.min(1, mockHistory.length) : (latestAssessment ? 1 : 0);
  const reviewValue = latestAssessment ? 1 : 0;
  const progressValue = exam
    ? taskValue * 0.25 + practiceValue * 0.25 + cardValue * 0.2 + mockValue * 0.15 + reviewValue * 0.15
    : taskValue * 0.3 + practiceValue * 0.3 + cardValue * 0.25 + reviewValue * 0.15;
  const loopSteps: LoopStep[] = [
    { id: "overview", label: "总览", hint: exam ? "计划进度与当前阶段" : "今天先做什么" },
    { id: "knowledge", label: "知识点", hint: "讲义、脑图与记忆卡" },
    { id: "library", label: "资料库", hint: exam ? "已上传资料与网页" : "已上传的岗位资料" },
    { id: "tasks", label: exam ? "任务" : "项目实践", hint: "实践与能力自评" },
    { id: "practice", label: exam ? "练习" : "实践演练", hint: exam ? "先学后练，独立作答" : "实现、验证与复盘" },
    { id: "mock", label: exam ? "模拟" : "岗位面试", hint: exam ? "限时抽题与错题" : "用项目证据回答岗位追问" },
    ...(!exam ? [{ id: "cards", label: "记忆卡", hint: "主动回忆与间隔复习" }] : []),
    { id: "review", label: "复盘", hint: "薄弱点与下一步" },
  ].map(step => ({
    ...step,
    done:
      step.id === "overview"
        ? allQuestions.length > 0
        : step.id === "library" ? plan.sources.length > 0
        : step.id === "knowledge"
          ? knowledgeCount > 0
          : step.id === "tasks"
            ? taskTotal > 0 && taskDone === taskTotal
            : step.id === "practice"
              ? answeredCount > 0
              : step.id === "mock"
                ? (exam ? mockHistory.length > 0 : !!latestAssessment)
                : step.id === "cards"
                  ? rememberedCount > 0
                  : !!latestAssessment,
    detail:
      step.id === "knowledge"
        ? `${knowledgeCount}/${allQuestions.length} 个考点有讲义`
        : step.id === "tasks"
          ? `${taskDone}/${taskTotal} 项任务完成`
          : step.id === "practice"
            ? `${answeredCount}/${allQuestions.length} 题已作答`
            : step.id === "mock"
              ? exam
                ? mockHistory.length
                  ? `${mockHistory.length} 次 · 最佳 ${Math.round(bestMock * 100)}%`
                  : "还没有模拟记录"
                : latestAssessment
                  ? "已有阶段复测"
                  : "还没有复测"
              : step.id === "cards"
                ? `${rememberedCount} 张已记 · ${dueCards} 张到期`
                : step.id === "review"
                  ? weakLines.length
                    ? `${weakLines.length} 个待补强点`
                    : "记录薄弱点与下一步"
                  : "",
  }));
  const firstUnanswered = allQuestions.find(({ stageIndex, questionIndex }) =>
    !notes[`question-${stageIndex}-${questionIndex}`]?.trim(),
  );
  const firstDueCard = allQuestions.find(({ stageIndex, questionIndex }) => {
    const state = srsSchedule[`${stageIndex}-${questionIndex}`];
    return !!state && isDue(state);
  });
  const nextAction = !allQuestions.length
    ? {
        title: "先补齐知识点与练习",
        detail: "当前计划还没有可训练的考点。可以导入教材或真题，再让 AI 整理本章考点。",
        label: "生成知识点",
        action: () => openLoop("knowledge"),
      }
    : firstUnanswered
      ? {
          title: "做一道还没答过的题",
          detail: `第 ${firstUnanswered.stageIndex + 1} 阶段还有 ${allQuestions.length - answeredCount} 道题没作答。先独立写，再对照参考。`,
          label: "开始练习",
          action: () => openQuestion(firstUnanswered.stageIndex, firstUnanswered.questionIndex),
        }
      : dueCards
        ? {
            title: "复习到期的记忆卡",
            detail: `${dueCards} 张卡片今天到期。先尝试回忆，再翻面核对，按真实情况选择复习间隔。`,
            label: "打开记忆卡",
            action: () => openCards(firstDueCard?.stageIndex || stage, firstDueCard?.questionIndex),
          }
        : !exam || mockHistory.length
          ? {
              title: "复盘这一轮，决定下一步",
              detail: weakLines.length
                ? `上次复测留下 ${weakLines.length} 个待补强点。把它们变成下一轮练习。`
                : "记录本轮的理解、卡点和下一步，再开始下一阶段。",
              label: "打开复盘",
              action: () => openLoop("review"),
            }
          : {
              title: "用一次模拟检验真实水平",
              detail: "从各阶段抽题限时作答，交卷后自动判分并生成待补强清单。",
              label: "开始模拟",
              action: () => openLoop("mock"),
            };
  function openDetails(id: string) {
    const target = document.getElementById(id);
    if (target instanceof HTMLDetailsElement) target.open = true;
    revealStageSection(id);
  }
  function openLoop(id: string) {
    setLoopStep(id);
    setCareerCardDeck(false);
    if (id === "practice") setPracticeMode("answer");
    requestAnimationFrame(() => {
      const ids: Record<string, string> = {
        overview: "loop-overview-section", knowledge: "exam-knowledge", library: "exam-learning-library",
        tasks: "loop-tasks", practice: "exam-practice-section",
        mock: exam ? "exam-mock-section" : "career-mock-section", cards: "loop-cards", review: "loop-review",
      };
      const panel = document.getElementById(ids[id]);
      if (panel instanceof HTMLDetailsElement) panel.open = true;
    });
  }
  function openQuestion(stageIndex: number, questionIndex: number) {
    setStage(stageIndex);
    setPracticeMode("answer");
    setMemoryIndex(undefined);
    setLoopStep("practice");
    requestAnimationFrame(() => {
      openDetails("exam-practice-section");
      requestAnimationFrame(() =>
        document.getElementById(`stage-question-${questionIndex}`)?.scrollIntoView({ block: "start" }),
      );
    });
  }
  function openCards(stageIndex = stage, questionIndex?: number) {
    if (exam) {
      const target = curriculum.stages[stageIndex];
      const index = questionIndex ?? 0;
      const point = target?.questions[index];
      setStage(stageIndex);
      setChapterSelection(point ? resolveChapter(point.module || target.title) : "");
      setSectionSelection("");
      setSectionPicks([]);
      setInlineMemory(point ? `${stageIndex}-${index}` : undefined);
      setInlineAnswer(false);
      openLoop("knowledge");
      if (point) requestAnimationFrame(() => document.getElementById(`chapter-point-${stageIndex}-${index}`)?.scrollIntoView({ block: "nearest" }));
      return;
    }
    setStage(stageIndex);
    setPracticeMode("cards");
    setReviewOnly(false);
    setMemoryIndex(questionIndex);
    setCareerCardDeck(true);
    setLoopStep("cards");
    requestAnimationFrame(() => openDetails("exam-practice-section"));
  }
  function gradeCard(stageIndex: number, questionIndex: number, grade: ReviewGrade) {
    const key = `${stageIndex}-${questionIndex}`;
    const next = {
      ...srsSchedule,
      [key]: scheduleCard(srsSchedule[key], grade),
    };
    const status = grade === "again" || grade === "hard" ? "review" : "remembered";
    setNotes(previous => ({ ...previous, srs: JSON.stringify(next), [`memory-${key}`]: status }));
    void progress({ notes: { ...notes, srs: JSON.stringify(next), [`memory-${key}`]: status } });
  }

  const chapterMode = exam && stage === 0;
  const canonicalSelection = resolveChapter(chapterSelection);
  const chapterNames = [...new Set([...(chapterMode ? (outline.data || []).map(item => item.name) : []), ...chapterPoints.keys(), ...(chapterMode && canonicalSelection ? [canonicalSelection] : [])])];
  const chapter = chapterNames.includes(canonicalSelection) ? canonicalSelection : chapterNames[0] || "";
  const chapterIndex = chapterNames.indexOf(chapter);
  const chapterTopics = chapterPoints.get(chapter) || [];
  const sections = [...new Set([...(detectedChapters.find(item => item.name === chapter)?.topics || []),
    ...chapterTopics.flatMap(point => point.question.section ? [point.question.section] : [])])];
  const section = chapterMode && sections.includes(sectionSelection) ? sectionSelection : "";
  const selectedPoints = chapterTopics.filter(point => !section || point.question.section === section);
  const chapterHasMaterial = chapterTopics.some(point => point.question.study_material);
  const coveredSections = new Set(chapterTopics.filter(point => point.question.study_material || point.question.exam_notes)
    .map(point => normalizeHeading(point.question.section || "")));
  const missingSections = sections.filter(name => !coveredSections.has(normalizeHeading(name)));
  const generationSections = (sectionPicks.length ? sectionPicks : chapterHasMaterial ? missingSections : [])
    .filter(name => !coveredSections.has(normalizeHeading(name)));
  const canGenerate = sectionPicks.length ? generationSections.length > 0 : !chapterHasMaterial || generationSections.length > 0;
  const sectionHasMaterial = selectedPoints.some(point => point.question.study_material);
  const showChapterAction = chapterMode && !!chapter && !sectionHasMaterial;
  function selectChapter(name: string, returnToReading = false) {
    setChapterSelection(name);
    setSectionSelection("");
    setSectionPicks([]);
    setMemoryIndex(undefined);
    setModule("");
    if (returnToReading) {
      setPracticeMode("study");
      if (exam) openLoop("knowledge");
      else requestAnimationFrame(() => revealStageSection("exam-chapter-reading"));
    }
  }
  const chaptersToShow = chapterMode ? (selectedPoints.length ? [[section || chapter, selectedPoints] as const] : []) : [...chapterPoints];
  const mapBranches = new Map<string, { question: typeof current.questions[number]; index: number }[]>();
  for (const [chapterName, points] of chaptersToShow) {
    for (const point of points) {
      const branch = mapMode === "exam" ? point.question.question_type || "综合考点" : point.question.section || chapterName;
      mapBranches.set(branch, [...(mapBranches.get(branch) || []), point]);
    }
  }
  function jumpToPoint(index: number) {
    if (chapterMode) {
      setChapterSelection(resolveChapter(current.questions[index].module || current.title));
      setSectionSelection(current.questions[index].section || "");
      setSectionPicks([]);
    }
    requestAnimationFrame(() => document.getElementById(`chapter-point-${stage}-${index}`)?.scrollIntoView({ block: "start" }));
  }
  const latestRound = notes[`assessment-latest-${stage}`];
  const questionTypes = [...new Set(current.questions.map(q => q.question_type).filter(Boolean))];
  const modules = [...new Set(current.questions.map(q => q.module).filter(Boolean))];
  const visibleQuestions = current.questions.map((q, i) => ({
    q, i,
    original: !!q.source_quotes?.some(source =>
      /真题/.test(source.filename) && source.quote.includes(q.question)),
  })).filter(({ q, i }) =>
    !q.study_only &&
    (!chapterMode || !chapter || resolveChapter(q.module || current.title) === chapter)
    && (!section || q.section === section)
    &&
    (!exam || ((!questionTypes.includes(questionType) || q.question_type === questionType)
      && (!modules.includes(module) || q.module === module)))
    && (practiceMode !== "cards" || !reviewOnly || notes[`memory-${stage}-${i}`] !== "remembered")
  ).sort((a, b) => exam ? Number(b.original) - Number(a.original) : 0);
  const singleCard = exam && practiceMode === "cards";
  const memoryPosition = Math.max(0, visibleQuestions.findIndex(item => item.i === memoryIndex));
  const readingQuestions = singleCard ? visibleQuestions.slice(memoryPosition, memoryPosition + 1) : visibleQuestions;
  function moveMemory(position: number) {
    const nextCard = visibleQuestions[position];
    if (!nextCard) return;
    setMemoryIndex(nextCard.i);
    setRevealed(previous => ({ ...previous, [`${stage}-${nextCard.i}`]: false }));
  }
  async function progress(patch: Partial<LearningPlan["progress"]>) {
    setBusy(true);
    setError("");
    try {
      await save("put", `/${plan.id}/progress`, {
        expected_version: plan.version,
        done,
        ratings,
        notes,
        ...patch,
      });
      return true;
    } catch (e) {
      setError(describeError(e));
      setDone(plan.progress.done || []);
      setRatings(plan.progress.ratings || {});
      return false;
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="mission-stack exam-loop-view">
      <LoopNav steps={loopSteps} active={loopStep} onSelect={openLoop}
        note={`${curriculum.stages.length} 个阶段 · ${allQuestions.length} 个考点 · 每一步都会留下记录`} />
      {exam && loopStep === "overview" && (
        <div className="mission-action-row">
          <div>
            <strong className="text-sm">7 天冲刺 Agent</strong>
            <p className="mission-muted">从计划、薄弱点、模考和资料生成可验收的 7 天计划；支持单步工具、动态 Agent、多 Agent 三种形态。</p>
          </div>
          <Button variant="outline" onClick={() => setSprintOpen(true)}>
            <Sparkles /> 打开冲刺 Agent
          </Button>
        </div>
      )}
      <ExamSprintAgent
        planId={plan.id}
        open={sprintOpen}
        onOpenChange={setSprintOpen}
        onSave={async result => {
          const ok = await progress({
            notes: { ...notes, "sprint-agent-latest": JSON.stringify(result) },
          });
          if (!ok) throw new Error("保存失败，请重试");
        }}
      />
      <LoopSection hidden={loopStep !== "overview"} id="loop-overview-section" index={1} title={exam ? "备考进度总览" : "学习总览"} hint={exam ? "目标日期、当前阶段与完成情况" : "今天先做什么，闭环走到哪一步"} open done>
        <LoopOverview progress={progressValue} next={exam ? undefined : nextAction} steps={[]} onStep={openLoop}
          stats={[
            { label: "阶段任务", value: `${taskDone}/${taskTotal}`, note: "完成即记录" },
            { label: "练习作答", value: `${answeredCount}/${allQuestions.length}`, note: "独立作答并保存" },
            { label: "记忆卡", value: `${rememberedCount}`, note: dueCards ? `${dueCards} 张到期` : "按间隔复习" },
            { label: exam ? "模拟最佳" : "阶段复测", value: exam ? (mockHistory.length ? `${Math.round(bestMock * 100)}%` : "未开始") : latestAssessment ? "已复测" : "未开始", note: exam ? `${mockHistory.length} 次记录` : "自判与补强" },
          ]}>
          <div className="mission-context-strip">
            {exam && <span>当前阶段 {stage + 1}/{curriculum.stages.length} · {current.title}</span>}
            <span>目标 {plan.target_date}</span>
            <span>每周 {plan.weekly_hours} 小时</span>
            <span>已完成 {taskDone} / {taskTotal} 项</span>
            <span>{knowledgeCount}/{allQuestions.length} 个考点已有讲解</span>
          </div>
          {curriculum.assumptions.length > 0 && (
            <div className="mission-note">待核实：{curriculum.assumptions.join("；")}</div>
          )}
          {!exam && <QuickAsk planId={plan.id}
            title="问 AI 教练"
            context={[
              `计划：《${plan.title}》（${exam ? "考试备战" : "岗位成长"}）`,
              `目标：${plan.profile.goal || plan.title}`,
              `当前阶段：${current.title} · ${current.objective}`,
              `薄弱点：${weakLines.length ? weakLines.join("；") : "尚未记录"}`,
            ].join("\n")}
            prompts={[
              { label: "解释当前考点", text: "用初学者能懂的方式解释当前阶段最重要的一个考点，给出一个具体例子和一个易错点，最后问我一个问题检查理解。" },
              { label: "由浅入深出题", text: "围绕当前阶段出 3 道由浅入深的题：1 道概念、1 道辨析、1 道应用。先只出题，等我回答后再逐题反馈。" },
              { label: "批改我的回答", text: "请等我粘贴回答后，按「正确、缺漏、表述、下一步」四栏批改，不要直接重写我的答案。" },
              { label: "安排今天 20 分钟", text: "根据当前进度和薄弱点，安排今天 20 分钟的学习：先学什么、练哪几题、如何检查，控制在 4 步以内。" },
            ]}
          />}
        </LoopOverview>
      </LoopSection>
      <div hidden={!["knowledge", "tasks", "practice", "cards"].includes(loopStep)} className="mission-segmented">
        {curriculum.stages.map((s, i) => (
          <button
            key={i}
            aria-pressed={stage === i}
            onClick={() => { setStage(i); setChapterSelection(""); }}
          >
            {i + 1}. {s.title}
          </button>
        ))}
      </div>
      {!exam && <div hidden={loopStep !== "tasks"}><CareerCapability key={`${plan.id}-${stage}`} plan={plan} stage={stage} /></div>}
      <LoopSection hidden={loopStep !== "knowledge"} id="exam-knowledge" index={2} title={exam ? "章节讲义与脑图" : "岗位知识与技术脉络"} hint="先读懂概念、原理与例子，再用脑图建立联系" open done={knowledgeCount > 0}>
      <Panel title="先学知识点">
        <p className="mission-muted">{current.objective}</p>
        {chapterMode && <div id="exam-chapter-reading" className="mission-chapter-bar" role="group" aria-label="备考章节目录">
          <label className="mission-chapter-pick">
            <span>章节</span>
            <select value={chapter} onChange={event => { selectChapter(event.target.value); setSectionPicks([]); }}>
              {!chapterNames.length && <option value="">暂无章节</option>}
              {chapterNames.map(name => <option key={name} value={name}>{shortChapter(name)} · {chapterPoints.get(name)?.length || 0} 知识点</option>)}
            </select>
          </label>
          <div className="mission-chapter-bar-buttons">
            <Button variant="outline" disabled={chapterIndex <= 0} onClick={() => selectChapter(chapterNames[chapterIndex - 1])}>上一章</Button>
            <Button variant="outline" disabled={chapterIndex < 0 || chapterIndex >= chapterNames.length - 1} onClick={() => selectChapter(chapterNames[chapterIndex + 1])}>下一章</Button>
            <Button variant="outline" disabled={!chapter} onClick={() => setLookupToken(token => token + 1)}>查询已有结果</Button>
            <Button
              disabled={!chapter}
              onClick={() => {
                if (canGenerate) setRunToken(token => token + 1);
                else if (chapterTopics.length) jumpToPoint(chapterTopics[0].index);
              }}>{!canGenerate ? "查看已有知识点" : chapterHasMaterial ? "AI 补齐知识点" : "AI 生成知识点"}</Button>
          </div>
        {!!sections.length && <details className="mission-section-select" open={sectionMenuOpen} onToggle={event => setSectionMenuOpen(event.currentTarget.open)}>
          <summary>
            小节：{sectionPicks.length ? `已选 ${sectionPicks.length} 个` : "整章（点开可多选）"}
          </summary>
          <div className="mission-section-menu">
            {sections.map(name => <label key={name}>
              <input type="checkbox" checked={sectionPicks.includes(name)}
                onChange={event => {
                  setSectionPicks(previous => event.target.checked ? [...previous, name] : previous.filter(item => item !== name));
                  setSectionSelection("");
                  setMemoryIndex(undefined);
                }} />
              <span>{shortChapter(name)}{coveredSections.has(normalizeHeading(name)) ? " · 已有讲解" : " · 待补充"}</span>
            </label>)}
            <div className="mission-section-menu-footer">
              <span>已选 {sectionPicks.length} 个</span>
              <Button variant="outline" size="sm" onClick={() => setSectionMenuOpen(false)}>收起</Button>
            </div>
          </div>
        </details>}
        </div>}
        {chapterMode && <p className="mission-chapter-hintline">
          共 {chapterNames.length} 章 · 本章 {chapterTopics.length} 个知识点 ·
          已背 {(chapterPoints.get(chapter) || []).filter(point => notes[`memory-${stage}-${point.index}`] === "remembered").length} ·
          已作答 {(chapterPoints.get(chapter) || []).filter(point => notes[`question-${stage}-${point.index}`]?.trim()).length}
          {chapterHasMaterial ? "" : " · 还没有讲义"}
        </p>}
        {chapterMode && <details className="mission-chapter-manual-toggle">
          <summary>目录识别不到？手填章节</summary>
          <form onSubmit={event => {
            event.preventDefault();
            if (manualChapter.trim()) selectChapter(manualChapter.trim());
            setManualChapter("");
          }}>
            <input aria-label="补充章节名称" placeholder="输入教材章节名称" value={manualChapter} maxLength={100} onChange={event => setManualChapter(event.target.value)} />
            <Button type="submit" variant="outline" disabled={!manualChapter.trim()}>定位该章节</Button>
          </form>
        </details>}
        <StageTune key={`${plan.id}-${stage}`} plan={plan} stage={stage} save={save}
          chapter={chapterMode ? chapter : undefined}
          picks={generationSections}
          runToken={runToken}
          lookupToken={lookupToken}
          covered={!canGenerate}
          points={chapterTopics.map(({ question, index }) => ({
            title: question.knowledge_point || question.question, section: question.section || "", index,
          }))}
          onOpenPoint={jumpToPoint} />
        {!!chaptersToShow.length && <>
          <nav className="mission-knowledge-map" aria-label="本阶段知识脑图">
            <h3>{chapterMode ? "本章知识脑图" : "本阶段知识脑图"}</h3>
            <div className="mission-action-row" role="group" aria-label="脑图视角">
              <Button variant={mapMode === "chapters" ? "default" : "outline"} aria-pressed={mapMode === "chapters"} onClick={() => setMapMode("chapters")}>按章节看</Button>
              <Button variant={mapMode === "exam" ? "default" : "outline"} aria-pressed={mapMode === "exam"} onClick={() => setMapMode("exam")}>按题型看</Button>
            </div>
            <strong className="mission-map-root">{chapterMode ? chapter : current.title}</strong>
            <div className="mission-map-branches">
              {[...mapBranches].map(([chapter, points]) => (
                <section className="mission-map-branch" key={chapter}>
                  <h4>{chapter}</h4>
                  <ul>{points.map(({ question, index }) => (
                    <li key={index}>
                      <a href={`#chapter-point-${stage}-${index}`}>{question.knowledge_point || question.question}</a>
                      {question.question_type && <small> · {question.question_type}</small>}
                      {exam && <div className="flex flex-wrap gap-2">
                        <Button size="sm" variant="ghost" onClick={() => openCards(stage, index)}>记忆卡</Button>
                      </div>}
                      {question.exam_notes && <p>考题线索：{question.exam_notes.focus}</p>}
                      {question.exam_notes?.related_points?.map(name => {
                        const target = current.questions.findIndex(item => item.knowledge_point === name);
                        return target >= 0 && target !== index
                          ? <button type="button" className="mission-map-relation" key={name} onClick={() => jumpToPoint(target)}>关联 · {name}</button>
                          : null;
                      })}
                    </li>
                  ))}</ul>
                </section>
              ))}
            </div>
          </nav>
          <div className={exam ? "contents" : "career-knowledge-grid"}>
          {chaptersToShow.map(([chapter, points]) => <section className="mission-chapter mission-knowledge-cards" key={chapter}>
            <h3>{shortChapter(chapter)}</h3>
            {points.map(({ question, index }) => <article className="mission-chapter-point" id={`chapter-point-${stage}-${index}`} key={index}>
              <div className="mission-point-tags">
                <span className="mission-point-tag">{question.exam_name && question.exam_notes && question.source_quotes?.length ? `${question.exam_name} · 考点` : "知识点"}</span>
              </div>
              <h4>{question.knowledge_point || question.question}</h4>
              {exam && inlineMemory === `${stage}-${index}` ? <section className="mission-memory-card" aria-label="知识点记忆卡">
                {inlineAnswer && <div className="mission-memory-answer" role="region" aria-label="记忆卡答案">
                  <div><h4>回忆要点</h4><p>{question.exam_notes?.principle || question.study_material || question.reference}</p></div>
                </div>}
                <div className="mission-memory-toolbar">
                  <Button variant="outline" aria-expanded={inlineAnswer} onClick={() => setInlineAnswer(!inlineAnswer)}>{inlineAnswer ? "翻回正面" : "翻卡查看答案"}</Button>
                  <Button variant="ghost" onClick={() => setInlineMemory(undefined)}>返回讲解</Button>
                  {inlineAnswer && <>
                    <Button variant="outline" onClick={() => { gradeCard(stage, index, "again"); setInlineAnswer(false); }}>还需复习</Button>
                    <Button variant="outline" onClick={() => { gradeCard(stage, index, "hard"); setInlineAnswer(false); }}>模糊</Button>
                    <Button onClick={() => { gradeCard(stage, index, "good"); setInlineAnswer(false); }}>已记住</Button>
                    <Button variant="secondary" onClick={() => { gradeCard(stage, index, "easy"); setInlineAnswer(false); }}>熟练</Button>
                  </>}
                </div>
              </section> : <>
              {question.exam_notes ? <dl className="mission-exam-lecture">
                {([
                  [question.exam_name ? "考试关联" : "理解重点", question.exam_notes.focus],
                  ["定义与原理", question.exam_notes.principle],
                  ...(!exam ? [["例题推演", question.exam_notes.example]] : []),
                  ["易错辨析", question.exam_notes.trap],
                  ["联系与迁移", question.exam_notes.connection],
                ]).map(([label, text]) => <div key={label}><dt>{label}</dt><dd>{text}</dd></div>)}
              </dl> : <p>{question.study_material || "这个考点还没有讲解，可用上方 AI 扩展知识点补充。"}</p>}
              {!!question.source_quotes?.length && <details className="mission-details">
                <summary>查看资料依据</summary>
                {question.source_quotes.map((source, i) => <blockquote key={i}><cite>{source.filename}</cite><p>{source.quote}</p></blockquote>)}
              </details>}
              <div className="mission-action-row">
                {exam ? <Button variant="outline" onClick={() => { setInlineMemory(`${stage}-${index}`); setInlineAnswer(false); }}>翻看记忆卡</Button> :
                (["cards", "answer"] as const).map(mode => <Button variant="outline" key={mode} onClick={() => {
                  setPracticeMode(mode); setModule(""); setQuestionType(""); setReviewOnly(false);
                  if (mode === "cards") openCards(stage, index);
                  else openQuestion(stage, index);
                }}>{mode === "cards" ? "翻考点记忆卡" : "做配套练习"}</Button>)}
                {exam && <a target="_blank" rel="noreferrer" href={`https://image.baidu.com/search/index?${new URLSearchParams({ tn: "baiduimage", word: `${question.knowledge_point || question.question} 原理示意图` })}`}>找原理图</a>}
                {exam && <a target="_blank" rel="noreferrer" href={`https://www.baidu.com/s?${new URLSearchParams({ wd: `${question.knowledge_point || question.question} site:xiaohongshu.com` })}`}>找小红书笔记</a>}
              </div>
              </>}
            </article>)}
          </section>)}
          </div>
        </>}
        {!chaptersToShow.length && <div className="mission-chapter-empty">
          <p>{chapter ? `${section || chapter} 尚未收录知识点。` : "当前还没有章节知识点。"}</p>
        </div>}
        {!chaptersToShow.length && chapterPoints.size > 0 && <details className="mission-chapter-fallback">
          <summary>查看其他章节考点</summary>
          {[...chapterPoints].map(([name, points]) => <section className="mission-chapter-fallback-group" key={name}>
            <h4>{name}</h4>
            <ul>{points.map(({ question, index }) => <li key={index}>
              <button type="button" className="mission-map-relation" onClick={() => jumpToPoint(index)}>
                {question.knowledge_point || question.question}
              </button>
            </li>)}</ul>
          </section>)}
        </details>}
      </Panel>
      </LoopSection>
      {library && <div hidden={loopStep !== "library"}>{library}</div>}
      <LoopSection open hidden={loopStep !== "tasks"} id="loop-tasks" index={exam ? 4 : 3} title="阶段任务与能力自评" hint="把理解变成可验收的实践，再判断自己在哪一层" done={taskDone === taskTotal && taskTotal > 0}>
        <Panel title={current.title}>
          <p className="mission-muted mb-4">{current.objective}</p>
          <div className="mission-task-list">
            {current.tasks.map((task, j) => {
              const id = `${stage}-${j}`;
              return (
                <div key={j} className="mission-learning-task">
                  <label>
                    <input
                      type="checkbox"
                      disabled={busy}
                      checked={done.includes(id)}
                      onChange={() => {
                        const next = done.includes(id)
                          ? done.filter((x) => x !== id)
                          : [...done, id];
                        setDone(next);
                        progress({ done: next });
                      }}
                    />
                    <strong>{task.title}</strong>
                    <span>{task.minutes} 分钟</span>
                  </label>
                  <p>验收：{task.acceptance}</p>
                </div>
              );
            })}
          </div>
          <h3 className="font-semibold mt-5">能力自评</h3>
          {curriculum.skills.map((skill) => (
            <label className="mission-rating" key={skill.name}>
              <span>
                {skill.name}
                <small className="block mission-muted">{skill.criterion}</small>
              </span>
              <select
                aria-label={`自评 ${skill.name}`}
                disabled={busy}
                value={ratings[skill.name] || 0}
                onChange={(e) => {
                  const next = {
                    ...ratings,
                    [skill.name]: Number(e.target.value),
                  };
                  setRatings(next);
                  progress({ ratings: next });
                }}
              >
                {[
                  "未评估",
                  "需要学习",
                  "能够解释",
                  "能够实践",
                  "能够独立完成",
                ].map((label, i) => (
                  <option key={i} value={i}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          ))}
        </Panel>
      </LoopSection>
      <LoopSection open hidden={loopStep !== "practice" && !(loopStep === "cards" && careerCardDeck)} id="exam-practice-section" index={exam ? 5 : 4} title={exam ? "练习与复测" : "练习、记忆卡与复测"} hint="独立作答，再用复测检查" done={answeredCount > 0}>
      {exam && firstUnanswered && <Button variant="outline" onClick={() => openQuestion(firstUnanswered.stageIndex, firstUnanswered.questionIndex)}>练习下一道题</Button>}
        <Panel eyebrow="PRACTICE → REFLECT → IMPROVE" title="练习与复盘">
          <StageAssessment key={`${plan.id}-${stage}-${plan.version}`}
            questions={current.questions.filter(question => !question.study_only).slice(0, 6)} timed={exam} busy={busy} latest={latestRound}
            history={notes[`assessment-history-${stage}`]}
            onSave={async result => {
              const historyKey = `assessment-history-${stage}`;
              return progress({ notes: {
                ...notes,
                [`assessment-latest-${stage}`]: result,
                [historyKey]: [result.split("\n")[0], ...(notes[historyKey] || "").split("\n").filter(Boolean)].slice(0, 10).join("\n"),
              } });
            }} />
          {exam && <div className="mission-form">
            <a target="_blank" rel="noopener noreferrer"
              href={`https://www.baidu.com/s?${new URLSearchParams({ wd: `${plan.title} ${module} ${questionType} 历年真题 解析 考点分布` })}`}>
              联网查找真题与考点分布
            </a>
            <label>题型<select value={questionTypes.includes(questionType) ? questionType : ""} onChange={e => setQuestionType(e.target.value)}>
              <option value="">全部题型</option>
              {questionTypes.map(type => <option key={type}>{type}</option>)}
            </select></label>
            <label>知识模块<select value={modules.includes(module) ? module : ""} onChange={e => setModule(e.target.value)}>
              <option value="">全部模块</option>
              {modules.map(name => <option key={name}>{name}</option>)}
            </select></label>
            <label>微调目标题数<input type="number" min={1} max={12} value={questionCount}
              onChange={e => setQuestionCount(Math.min(12, Math.max(1, Number(e.target.value))))} /></label>
            <p>符合条件 {visibleQuestions.length} 题。可导入查到的真题，或在下方与 AI 微调时注明题型、模块及需要补充的模拟题数。</p>
          </div>}
          <div id={exam ? "exam-practice" : undefined} role="group" aria-label={exam ? "练习" : "练习模式"} className="mission-action-row mb-4">
            {!exam && <>
            <Button variant={practiceMode === "study" ? "default" : "outline"}
              aria-pressed={practiceMode === "study"} onClick={() => setPracticeMode("study")}>背题 · 先学资料</Button>
            <Button variant={practiceMode === "answer" ? "default" : "outline"}
              aria-pressed={practiceMode === "answer"} onClick={() => setPracticeMode("answer")}>答题 · 独立练习</Button>
            <Button variant={practiceMode === "cards" ? "default" : "outline"}
              aria-pressed={practiceMode === "cards"} onClick={() => { setMemoryIndex(undefined); setPracticeMode("cards"); }}>记忆卡 · 主动回忆</Button>
            </>}
          </div>
          {practiceMode === "cards" && <div className="mission-note">
            <p>先尝试回忆，再翻卡核对。标记还需复习的卡片，稍后再次回忆。复习标记随学习记录保存。</p>
            <label><input type="checkbox" checked={reviewOnly} onChange={event => setReviewOnly(event.target.checked)} />只看尚未掌握的卡片</label>
            {reviewOnly && current.questions.length > 0 && current.questions.every((_, i) => notes[`memory-${stage}-${i}`] === "remembered") && <p>本阶段卡片均已标记记住。可取消筛选再次检查。</p>}
          </div>}
          {practiceMode === "study" && <div className="mission-note mb-4">
            <p>先阅读知识讲解和参考思路，用自己的话复述，再切换到答题模式练习。</p>
            <p>本阶段学习目标：{current.objective}</p>
            {exam && plan.sources.length > 0 && <a href="#exam-learning-library" onClick={event => {
              event.preventDefault();
              openLoop("library");
              const library = document.getElementById("exam-learning-library");
              if (library instanceof HTMLDetailsElement) library.open = true;
            }}>阅读备考资料</a>}
            {!exam && plan.sources.map(source => <details key={source.id} className="mission-details">
              <summary>学习资料 · {source.filename}</summary>
              <SourceReader source={source} planId={plan.id} service={{ api, base, workspaceId }} />
            </details>)}
          </div>}
          {current.questions.length ? (
            <div role="region" aria-label="本阶段知识点和练习">
            {visibleQuestions.length === 0 && <p>没有符合筛选条件的题目。</p>}
            {readingQuestions.map(({ q, i, original }) => (
              <div key={i} id={`stage-question-${i}`} className="mission-practice-question">
                <h3>{q.question}</h3>
                {exam && stage === 1 && <p className="mission-muted">{original ? "导入真题原文（来源由资料提供）" : "练习题 · 未核实为真题"}</p>}
                {exam && q.module && <p className="mission-muted">{q.module}{q.question_type && ` · ${q.question_type}`}</p>}
                {practiceMode === "cards" && <div className="mission-note mission-memory-card">
                  <div className="mission-memory-toolbar">
                    <span>{notes[`memory-${stage}-${i}`] === "remembered" ? "已记住" : "待复习"} · {dueLabel(srsSchedule[`${stage}-${i}`])}</span>
                    <Button variant="outline" aria-expanded={!!revealed[`${stage}-${i}`]}
                      onClick={() => setRevealed({ ...revealed, [`${stage}-${i}`]: !revealed[`${stage}-${i}`] })}>
                      {revealed[`${stage}-${i}`] ? "收起答案" : "翻卡查看答案"}
                    </Button>
                  </div>
                  {revealed[`${stage}-${i}`] && <>
                    <div className="mission-memory-answer" role="region" aria-label="记忆卡答案">
                      {q.study_material && <div><h4>知识讲解</h4><p>{q.study_material}</p></div>}
                      <div><h4>参考答案</h4><p>{q.reference}</p></div>
                      {!!q.source_quotes?.length && <div><h4>资料引文</h4>
                        {q.source_quotes.map((source, n) => <blockquote key={n}>
                          <cite>{source.filename}</cite><p>{source.quote}</p>
                        </blockquote>)}
                      </div>}
                    </div>
                    <div className="mission-memory-toolbar">
                      <Button variant="outline" onClick={() => { gradeCard(stage, i, "again"); setRevealed({ ...revealed, [`${stage}-${i}`]: false }); }}>还需复习</Button>
                      <Button variant="outline" onClick={() => { gradeCard(stage, i, "hard"); setRevealed({ ...revealed, [`${stage}-${i}`]: false }); }}>模糊</Button>
                      <Button onClick={() => { gradeCard(stage, i, "good"); setRevealed({ ...revealed, [`${stage}-${i}`]: false }); }}>已记住</Button>
                      <Button variant="secondary" onClick={() => { gradeCard(stage, i, "easy"); setRevealed({ ...revealed, [`${stage}-${i}`]: false }); }}>熟练</Button>
                    </div>
                  </>}
                </div>}
                {practiceMode === "study" && <div className="mission-note">
                  <h4>{q.study_material ? "知识讲解" : "入门参考"}</h4>
                  <p className="mission-source-text">{q.study_material || q.reference}</p>
                  {q.source_quotes?.map((source, index) => <details key={index} className="mission-details">
                    <summary>教材 / 题目依据 · {source.filename}</summary>
                    <blockquote>{source.quote}</blockquote>
                  </details>)}
                  {!q.source_quotes?.length && <p className="mission-muted">此题尚未关联教材或真题依据。可在计划中导入资料后重新整理并确认。</p>}
                  {q.study_material && <><h4>参考回答与记忆要点</h4><p>{q.reference}</p></>}
                  <Button variant="outline" onClick={() => setPracticeMode("answer")}>学完了，开始答题</Button>
                  {!exam && <Link className="mission-entry-link" to="/assistant" state={{ category: "career", planId: plan.id, questionDraft: `我不熟悉知识点：${q.knowledge_point || q.question}。目标岗位：${plan.title}。岗位要求：${plan.profile.requirements || plan.profile.goal}。已有讲解：${q.study_material || q.reference}。请从前置知识、概念体系、底层原理、技术取舍、常见误区、相关知识的联系逐步重新教学；给出一个可执行的项目实践，包含步骤、示例、测试和验收标准。每次先教一个部分，检查理解后继续，最后结合岗位逐题模拟面试，等我回答后反馈和追问。` }}>不了解这个知识点 · 展开整体脉络重新学习</Link>}
                  {exam && <label>了解程度<select value={notes[`knowledge-${stage}-${i}`] || ""}
                    onChange={e => setNotes({ ...notes, [`knowledge-${stage}-${i}`]: e.target.value })}>
                    <option value="">未评估</option><option>不了解</option><option>不熟</option><option>能解释</option><option>能应用</option>
                  </select></label>}
                </div>}
                {practiceMode === "answer" && <>
                <textarea
                  aria-label={`练习回答 ${i + 1}`}
                  rows={4}
                  maxLength={10000}
                  value={notes[`question-${stage}-${i}`] || ""}
                  onChange={(e) =>
                    setNotes({
                      ...notes,
                      [`question-${stage}-${i}`]: e.target.value,
                    })
                  }
                />
                <details key={`reference-${stage}-${i}-${practiceMode}`} className="mission-details">
                  <summary>回答后对照参考思路</summary>
                  <p>{q.reference}</p>
                  {exam && q.exam_notes?.example && <p>{q.exam_notes.example}</p>}
                </details>
                </>}
              </div>
            ))}
            {singleCard && <nav className="flex flex-wrap items-center gap-3 mt-3" aria-label="记忆卡翻页">
              <Button variant="outline" disabled={memoryPosition === 0} onClick={() => moveMemory(memoryPosition - 1)}>上一张记忆卡</Button>
              {visibleQuestions.length > 0 && <span aria-live="polite">第 {memoryPosition + 1} / {visibleQuestions.length} 张</span>}
              <Button variant="outline" disabled={memoryPosition >= visibleQuestions.length - 1} onClick={() => moveMemory(memoryPosition + 1)}>下一张记忆卡</Button>
              {chapterMode && <Button variant="ghost" onClick={() => selectChapter(chapter, true)}>回到本章讲义</Button>}
              {chapterMode && chapterIndex >= 0 && chapterIndex < chapterNames.length - 1 &&
                <Button variant="outline" onClick={() => selectChapter(chapterNames[chapterIndex + 1], true)}>学习下一章</Button>}
            </nav>}
            </div>
          ) : (
            <p className="mission-muted">
              本阶段没有预设问题，可以记录理解、实践结果和下一步。
            </p>
          )}
          <label className="mission-draft mt-5">
            阶段学习记录
            <textarea
              rows={5}
              maxLength={10000}
              value={notes[`stage-${stage}`] || ""}
              onChange={(e) =>
                setNotes({ ...notes, [`stage-${stage}`]: e.target.value })
              }
            />
          </label>
          <Button
            className="mt-4"
            disabled={busy}
            onClick={() => progress({ notes })}
          >
            <Check />
            保存练习与学习记录
          </Button>
          <div className="mission-action-row mt-4" aria-label="练习阶段翻页">
            <Button variant="outline" disabled={busy || stage === 0}
              onClick={() => { setStage(stage - 1); setPracticeMode("study"); }}>上一阶段</Button>
            <span>第 {stage + 1} / {curriculum.stages.length} 阶段 · 本阶段 {current.questions.length} 道题</span>
            <Button variant="outline" disabled={busy || stage === curriculum.stages.length - 1}
              onClick={() => { setStage(stage + 1); setPracticeMode("study"); }}>下一阶段</Button>
          </div>
        </Panel>
      </LoopSection>
      <LoopSection open hidden={loopStep !== "mock"} id={exam ? "exam-mock-section" : "career-mock-section"} index={exam ? 6 : 5}
        title={exam ? "模拟考试与错题" : "模拟追问与压力练习"}
        hint={exam ? "限时抽题、自动判分，错题按间隔到期复习" : "把知识放进真实追问，练习解释与取舍"}
        done={exam ? mockHistory.length > 0 : !!latestAssessment}>
        {exam ? (
          <LearningExam key={plan.id} planId={plan.id} />
        ) : (
          <Panel title="先独立回答，再接受追问">
            <p className="mission-muted">
              模拟不是背答案。用 3 分钟说清背景、约束、选择和代价，再让 AI 面试官追问“为什么不是另一个方案”。
            </p>
            <div className="mission-action-row">
              <Button asChild variant="outline">
                <Link to={`/recruitment${plan ? `?plan=${plan.id}` : ""}`}>
                  打开招聘岗位与模拟面试
                  <ArrowRight />
                </Link>
              </Button>
            </div>
            <QuickAsk planId={plan.id}
              title="模拟面试官"
              context={`岗位计划：《${plan.title}》。目标：${plan.profile.goal || plan.title}。当前阶段：${current.title}。已学考点：${allQuestions.slice(0, 8).map(item => item.question.knowledge_point || item.question.question).join("；")}`}
              prompts={[
                { label: "行为面试追问", text: "你是面试官。围绕我的目标岗位，先问一个行为面试问题，等我回答后只追问一层，再给出具体反馈。" },
                { label: "技术方案追问", text: "请针对我当前阶段的一个技术选择连续追问三次：依据、替代方案、失败边界。每次只问一个问题。" },
                { label: "英文自我介绍", text: "用英文模拟面试开场，让我用 60 秒介绍与目标岗位最相关的项目，然后指出表达和结构问题。" },
              ]}
            />
          </Panel>
        )}
      </LoopSection>
      <LoopSection open hidden={exam || loopStep !== "cards" || careerCardDeck} id="loop-cards" index={6} title="记忆卡与间隔复习" hint="主动回忆优先，按真实掌握程度安排下次复习" done={rememberedCount > 0}>
        <div className="mission-action-row">
          <div>
            <strong>已记 {rememberedCount} 张 · 已排期 {learnedCards} 张 · 今日到期 {dueCards} 张</strong>
            <p className="mission-muted">卡片按“忘记 / 模糊 / 记得 / 熟练”调整间隔；新卡不强制一次背完。</p>
          </div>
          <Button onClick={() => openCards()}>打开记忆卡</Button>
        </div>
        <div className="mission-action-row" role="group" aria-label="记忆卡筛选">
          {([["all", "全部卡片"], ["due", "今日到期"], ["weak", "尚未记住"]] as const).map(([id, label]) => (
            <Button key={id} variant={recordFilter === id ? "default" : "outline"} aria-pressed={recordFilter === id}
              onClick={() => setRecordFilter(id)}>{label}</Button>
          ))}
        </div>
        <div className="mission-list">
          {allQuestions.filter(({ stageIndex, questionIndex }) => {
            const state = srsSchedule[`${stageIndex}-${questionIndex}`];
            if (recordFilter === "due") return !!state && isDue(state);
            if (recordFilter === "weak") return notes[`memory-${stageIndex}-${questionIndex}`] !== "remembered";
            return true;
          }).slice(0, 8).map(({ question, stageIndex, questionIndex }) => {
            const state = srsSchedule[`${stageIndex}-${questionIndex}`];
            return (
              <div key={`${stageIndex}-${questionIndex}`} className="mission-learning-task">
                <div>
                  <strong>{question.knowledge_point || question.question}</strong>
                  <span>阶段 {stageIndex + 1} · {dueLabel(state)}</span>
                </div>
                <Button variant="outline" size="sm" onClick={() => openCards(stageIndex, questionIndex)}>翻卡</Button>
              </div>
            );
          })}
          {!allQuestions.length && <p className="mission-muted">当前还没有卡片，先补充知识点。</p>}
        </div>
      </LoopSection>
      <LoopSection open hidden={loopStep !== "review"} id="loop-review" index={exam ? 8 : 7} title="学习复盘与下一步" hint="用数据决定下一轮，而不是凭感觉" done={!!latestAssessment}>
        <div className="loop-stats">
          <div className="loop-stat"><strong>{answeredCount}</strong><span>已作答</span><small>共 {allQuestions.length} 题</small></div>
          <div className="loop-stat"><strong>{rememberedCount}</strong><span>已记卡片</span><small>{dueCards} 张到期</small></div>
          <div className="loop-stat"><strong>{taskDone}</strong><span>完成任务</span><small>共 {taskTotal} 项</small></div>
          <div className="loop-stat"><strong>{exam ? (mockHistory.length ? `${Math.round(bestMock * 100)}%` : "—") : latestAssessment ? "已复测" : "—"}</strong><span>{exam ? "模拟最佳" : "阶段复测"}</span><small>{exam ? `${mockHistory.length} 次` : weakLines.length ? `${weakLines.length} 个待补强` : "尚未开始"}</small></div>
        </div>
        <div className="mission-two-col">
          <Panel title="本轮待补强">
            {weakLines.length ? (
              <ul className="mission-loop-list">
                {weakLines.map((line, index) => <li key={index}><span>{String(index + 1).padStart(2, "0")}</span>{line.replace(/^待补强：/, "")}</li>)}
              </ul>
            ) : (
              <p className="mission-muted">还没有复测记录。完成一次练习或模拟后，这里会列出需要回炉的题目。</p>
            )}
            <Button variant="outline" className="mt-4" onClick={() => openLoop("practice")}>回到练习补强</Button>
          </Panel>
          <Panel title="下一轮怎么走">
            <ol className="mission-loop-list">
              <li><span>01</span>先重做待补强题，不看答案说清思路。</li>
              <li><span>02</span>把仍卡住的点写成一张记忆卡。</li>
              <li><span>03</span>用一次限时复测验证，不追求刷题数量。</li>
              <li><span>04</span>在本轮学习记录里写下下一步。</li>
            </ol>
            <div className="mission-action-row mt-4">
              <Button asChild variant="ghost"><Link to="/practice">今日复习队列</Link></Button>
            </div>
          </Panel>
        </div>
        <label className="mission-draft">
          本轮学习记录
          <textarea rows={4} maxLength={10000} value={notes[`stage-${stage}`] || ""}
            onChange={e => setNotes({ ...notes, [`stage-${stage}`]: e.target.value })} />
        </label>
        <Button disabled={busy} onClick={() => progress({ notes })}>
          <Check />保存复盘记录
        </Button>
        <QuickAsk planId={plan.id}
          title="复盘教练"
          defaultOpen={false}
          context={[
            `计划：《${plan.title}》`,
            `当前阶段：${current.title}`,
            `已完成任务：${taskDone}/${taskTotal}`,
            `已作答：${answeredCount}/${allQuestions.length}`,
            `待补强：${weakLines.join("；") || "尚未记录"}`,
            `我的本轮记录：${notes[`stage-${stage}`] || "暂无"}`,
          ].join("\n")}
          prompts={[
            { label: "找出真正薄弱点", text: "根据上面的完成数据，指出最值得补的 3 个薄弱点，按影响大小排序，并各给一个 10 分钟内可完成的练习。" },
            { label: "安排下一轮", text: "帮我安排下一轮 30 分钟：复习哪些卡片、重做哪些题、如何验证已经掌握。不要一次列太多。" },
            { label: "追问一个知识点", text: "针对我最薄弱的点，用「是什么、为什么、怎么用、什么时候会错」四步解释，最后出一道应用题。" },
          ]}
        />
      </LoopSection>
      {error && (
        <p role="alert" className="mission-error">
          {error}
        </p>
      )}
    </div>
  );
}

function StageAssessment({ questions, timed, busy, latest, history, onSave }: {
  questions: Curriculum["stages"][number]["questions"];
  timed: boolean;
  busy: boolean;
  latest?: string;
  history?: string;
  onSave: (result: string) => Promise<boolean>;
}) {
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [submitted, setSubmitted] = useState(false);
  const [marks, setMarks] = useState<Record<number, string>>({});
  const [saved, setSaved] = useState(false);
  const [minutes, setMinutes] = useState(15);
  const [deadline, setDeadline] = useState(0);
  const [remaining, setRemaining] = useState(0);
  const [expired, setExpired] = useState(false);
  useEffect(() => {
    if (!deadline || submitted) return;
    const update = () => {
      const seconds = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
      setRemaining(seconds);
      if (!seconds) {
        setExpired(true);
        setSubmitted(true);
      }
    };
    update();
    const timer = window.setInterval(update, 250);
    return () => window.clearInterval(timer);
  }, [deadline, submitted]);
  return <details className="mission-details">
    <summary>阶段复测与历次结果</summary>
    {history && <pre className="mission-source-text">{history}</pre>}
    {latest && <pre className="mission-source-text">{latest}</pre>}
    <p>先独立作答，交卷后对照参考答案自判。未作答题也纳入补强。</p>
    {!questions.length && <p>本阶段暂无复测题。</p>}
    {timed && questions.length > 0 && !deadline && <div className="mission-action-row">
      <label>限时
        <select value={minutes} onChange={e => setMinutes(Number(e.target.value))}>
          {[5, 10, 15, 30].map(value => <option key={value} value={value}>{value} 分钟</option>)}
        </select>
      </label>
      <Button disabled={busy} onClick={() => {
        setRemaining(minutes * 60);
        setDeadline(Date.now() + minutes * 60_000);
      }}>开始限时复测</Button>
    </div>}
    {timed && !!deadline && !submitted && <p>剩余 {Math.floor(remaining / 60)} 分 {remaining % 60} 秒</p>}
    {expired && <p role="status">时间到，已交卷。请核对答案并保存结果。</p>}
    {(!timed || deadline > 0) && questions.map((q, i) => <div className="mission-note" key={i}>
      <strong>{i + 1}. {q.question}</strong>
      <textarea aria-label={`复测第${i + 1}题回答`} disabled={submitted}
        value={answers[i] || ""} maxLength={2000}
        onChange={e => setAnswers({ ...answers, [i]: e.target.value })} />
      {submitted && <>
        <p>参考答案：{q.reference}</p>
        <label>自判<select aria-label={`复测第${i + 1}题自判`} disabled={busy || saved || !answers[i]?.trim()}
          value={answers[i]?.trim() ? marks[i] || "" : "missed"} onChange={e => setMarks({ ...marks, [i]: e.target.value })}>
          <option value="">请选择</option><option value="correct">正确</option>
          <option value="missed">需要补强</option>
        </select></label>
      </>}
    </div>)}
    {questions.length > 0 && !submitted && (!timed || deadline > 0) && <Button onClick={() => setSubmitted(true)}>交卷并核对答案</Button>}
    {submitted && <Button disabled={busy || saved || questions.some((_, i) => answers[i]?.trim() && !marks[i])}
      onClick={async () => {
        const missed = questions.filter((_, i) => !answers[i]?.trim() || marks[i] !== "correct");
        const result = [
          `${new Date().toLocaleString("zh-CN")} · ${timed ? `限时 ${minutes} 分钟${expired ? "（到时交卷）" : ""} · ` : ""}自判正确 ${questions.length - missed.length}/${questions.length}`,
          ...missed.map(q => `待补强：${q.module || "未分模块"} · ${q.question.slice(0, 300)}`),
        ].join("\n");
        setSaved(await onSave(result));
      }}>保存复测结果</Button>}
  </details>;
}

function StageTune({ plan, stage, save, chapter, picks, runToken, lookupToken, covered, points, onOpenPoint }: {
  chapter?: string; picks: string[]; runToken: number; lookupToken: number; covered: boolean;
  points: { title: string; section: string; index: number }[]; onOpenPoint: (index: number) => void;
  plan: LearningPlan; stage: number; save: ReturnType<typeof useLearningPlans>["save"];
}) {
  const service = useLearningPlans();
  const [runId, setRunId] = useState("");
  const [runScope, setRunScope] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const started = useRef(runToken);
  const lookupStarted = useRef(lookupToken);
  const [lookup, setLookup] = useState(false);
  const [search, setSearch] = useState("");
  const path = `${service.base}/learning-plans/${plan.id}/runs`;
  const history = useQuery({
    queryKey: ["chapter-results", plan.id, chapter, plan.version],
    enabled: lookup && !!chapter,
    queryFn: async () => (await service.api.get<PlanRun[]>(path, { params: { chapter } })).data,
    refetchInterval: query => query.state.data?.some(item => item.status === "queued" || item.status === "running") ? 1500 : false,
  });
  useEffect(() => {
    if (lookupStarted.current === lookupToken) return;
    lookupStarted.current = lookupToken;
    setSearch("");
    if (lookup) void history.refetch();
    else setLookup(true);
  }, [lookupToken, lookup, history.refetch]);
  const result = useQuery({
    queryKey: ["stage-tune", plan.id, runId], enabled: !!runId,
    queryFn: async () => {
      const match = (await service.api.get<PlanRun[]>(path, { params: { run_id: runId } })).data.find(run => run.id === runId);
      if (!match) throw new Error("找不到该生成结果");
      return match;
    },
    refetchInterval: query => ["queued", "running"].includes(query.state.data?.status || "") ? 1500 : false,
  });
  const run = result.data;
  async function send(appendCount?: number, examDeep = false, only?: string[]) {
    setBusy(true); setError("");
    setRunScope([chapter, ...(only || [])].filter(Boolean).join(" · "));
    try {
      const response = await service.api.post<PlanRun>(`${service.base}/learning-plans/${plan.id}/generate`, {
        request_id: crypto.randomUUID(), expected_version: plan.version, allow_external: true,
        stage_index: stage, append_count: appendCount, exam_deep: examDeep, chapter: examDeep ? chapter : undefined,
        sections: examDeep && only?.length ? only : undefined,
        instruction: examDeep ? `面向「${plan.title}」考试补齐知识点，说明考试关联，并生成供练习环节使用的配套题。` : "补充本阶段尚未覆盖的概念、易错点与应用题",
      });
      setRunId(response.data.id);
    } catch (e) {
      const code = (e as { response?: { data?: { error?: { code?: string } } } })?.response?.data?.error?.code;
      if (code === "PLAN_CHAPTER_RUN_EXISTS" || code === "PLAN_CHAPTER_COVERED") {
        setLookup(true); setSearch(""); void history.refetch();
      } else setError(describeError(e));
    } finally { setBusy(false); }
  }
  // 点一次「生成考点」即发起一次请求：勾选了小节就按小节生成，否则整章生成。
  useEffect(() => {
    if (started.current === runToken) return;
    started.current = runToken;
    if (active || covered) return;
    void send(picks.length ? Math.max(4, Math.min(10, picks.length * 2)) : 6, true, picks);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runToken]);
  const active = busy || ["queued", "running"].includes(run?.status || "");
  const term = search.trim().toLowerCase();
  const matchingPoints = points.filter(point => `${point.section} ${point.title}`.toLowerCase().includes(term));
  const matchingRuns = history.data?.filter(item =>
    [item.chapter, ...(item.sections || []), ...(item.result?.stages[0]?.questions.map(question =>
      `${question.section || ""} ${question.knowledge_point || question.question}`) || [])].join(" ").toLowerCase().includes(term)
  ) || [];
  return <div id="exam-chapter-generation" className="mission-generate-status">
    {lookup && <section className="chapter-result-panel" aria-label="本章已有结果">
      <div className="chapter-result-toolbar">
        <input type="search" aria-label="搜索小节或考点" placeholder="搜索小节或考点" value={search}
          onChange={event => setSearch(event.target.value)} />
        <Button variant="ghost" onClick={() => setLookup(false)}>收起</Button>
      </div>
      {history.isError && <p role="alert">结果查询失败，请重试。</p>}
      {history.isFetching && !history.data && <p role="status">正在查询…</p>}
      {!history.isFetching && !history.isError && !matchingPoints.length && !matchingRuns.length && <p>没有匹配的结果。</p>}
      {matchingPoints.map(point => <div className="chapter-result-row" key={point.index}>
        <span>{point.section ? `${point.section} · ` : ""}{point.title}</span>
        <Button size="sm" variant="outline" onClick={() => onOpenPoint(point.index)}>已收录 · 查看</Button>
      </div>)}
      {matchingRuns.map(item => {
        const generatedSections = [...new Set(item.result?.stages[0]?.questions.map(question => question.section).filter(Boolean) || [])];
        const scope = (generatedSections.length ? generatedSections : item.sections)?.join("、") || "整章";
        const label = item.status === "ready" ? item.plan_version === plan.version ? "待确认" : "历史结果"
          : ({ queued: "排队中", running: "生成中", failed: "失败" } as Record<string, string>)[item.status] || item.status;
        return <div className="chapter-result-row" key={item.id}>
          <span>{scope}</span>
          <Button size="sm" variant="outline" onClick={() => {
            setError(""); setRunScope(scope); setRunId(item.id);
          }}>{label} · 查看</Button>
        </div>;
      })}
    </section>}
    {active && <p role="status">{runScope && `${runScope} · `}{busy ? "正在提交…" : run?.status === "queued" ? "排队中…" : "生成中…"}</p>}
    {run?.status === "failed" && <p role="alert">{run.error_message}</p>}
    {run?.token_budget_warning && <p role="status">{run.token_budget_warning}</p>}
    {(error || result.error) && <p role="alert">{error || describeError(result.error)}</p>}
    {run?.status === "ready" && run.result && <>
      {runScope && <strong>{runScope} · {run.plan_version === plan.version ? "待确认" : "历史结果"}</strong>}
      <p>{run.result.summary}</p>
      <div className="mission-stack">
        {!run.append_count && <p>{run.result.stages[0].objective}</p>}
        {run.result.stages[0].questions.map((question, index) => <details className="mission-details" key={index}>
          <summary>{[question.module, question.knowledge_point || question.question].filter(Boolean).join(" · ")}</summary>
          {question.study_material && <p>{question.study_material}</p>}
        </details>)}
      </div>
      <p>{run.append_count ? "收录后会更新本章知识点数量。" : "确认后替换当前阶段，清空本阶段的任务完成状态、回答和记忆标记。"}</p>
      <Button disabled={busy || run.plan_version !== plan.version} onClick={async () => {
        setBusy(true); setError("");
        try {
          const updated = await save("post", `/${plan.id}/stages/${stage}/confirm`, { expected_version: plan.version, run_id: run.id, curriculum: run.result });
          if (updated?.version === plan.version) setError("草稿中的考点已收录，可直接打开已有考点。");
          setRunId("");
        }
        catch (e) { setError(describeError(e)); } finally { setBusy(false); }
      }}>{run.append_count ? "确认收录知识点" : "确认本阶段微调"}</Button>
    </>}
  </div>;
}
