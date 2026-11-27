import { useState, type ReactNode } from "react";
import { builtInModules } from "@/lib/moduleCatalog";
import { activeGeneratedModules, useGeneratedModules } from "@/services/generatedModules";
import { Link } from "umi";
import type { LearningPlan } from "@/services/learning";
import { useSpace } from "@/services/v0";
import { readArchive } from "@/components/ArchiveControls";
import {
  ArrowRight,
  Blocks,
  Check,
  CheckCheck,
  ChevronRight,
  Clock3,
  Flag,
  Settings2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/sheet";
import {
  missionMeta,
  stages,
  useMission,
  useMissions,
  type MissionKind,
} from "@/contexts/missions";

export function LocalNotice() {
  const { storageError } = useMissions();
  return (
    <div className="mission-notice" role={storageError ? "alert" : undefined}>
      <span className="mission-dot" />
      {storageError
        ? "浏览器存储不可用，当前记录只在本次页面会话中保留。"
        : "本机自动保存 · 可用云端按钮同步旅行进度，音频不上传"}
    </div>
  );
}
export function Panel({
  title,
  eyebrow,
  action,
  children,
  className = "",
}: {
  title?: string;
  eyebrow?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`mission-panel ${className}`}>
      {(title || eyebrow) && (
        <div className="mission-panel-head">
          <div>
            {eyebrow && <p className="mission-eyebrow">{eyebrow}</p>}
            {title && <h2>{title}</h2>}
          </div>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}
export function Tabs({
  items,
  value,
  onChange,
}: {
  items: [string, string][];
  value: string;
  onChange: (id: string) => void;
}) {
  return (
    <div className="mission-tabs" role="tablist" aria-label="计划工作区">
      {items.map(([id, label]) => (
        <button
          key={id}
          role="tab"
          id={`tab-${id}`}
          aria-selected={value === id}
          tabIndex={value === id ? 0 : -1}
          onKeyDown={(event) => {
            const index = items.findIndex((item) => item[0] === id);
            const next =
              event.key === "ArrowRight"
                ? (index + 1) % items.length
                : event.key === "ArrowLeft"
                  ? (index - 1 + items.length) % items.length
                  : event.key === "Home"
                    ? 0
                    : event.key === "End"
                      ? items.length - 1
                      : -1;
            if (next >= 0) {
              event.preventDefault();
              onChange(items[next][0]);
              document.getElementById(`tab-${items[next][0]}`)?.focus();
            }
          }}
          aria-controls={`panel-${id}`}
          onClick={() => onChange(id)}
        >
          {label}
        </button>
      ))}
    </div>
  );
}
export function Workspace({
  kind,
  tab,
  setTab,
  tabs,
  subnav,
  children,
}: {
  kind: MissionKind;
  tab: string;
  setTab: (id: string) => void;
  tabs: [string, string][];
  subnav?: ReactNode;
  children: ReactNode;
}) {
  const { mission } = useMission(kind);
  const [setup, setSetup] = useState(false);
  const meta = missionMeta[kind];
  return (
    <div className={`mission-workspace mission-${kind}`}>
      <header className="loop-header">
        <div className="loop-header-copy">
          <h1>{mission.title}</h1>
          <p className="loop-subtitle">{meta.subtitle}。</p>
        </div>
        <div className="loop-header-actions">
          <Button variant="outline" onClick={() => setSetup(true)}>
            <Settings2 />
            调整计划
          </Button>
        </div>
      </header>
      <LocalNotice />
      <div className="mission-context-strip">
        <span>
          <Flag size={14} />
          {kind === "exam" ? "阶段目标" : "目标日期"}{" "}
          {mission.target}
        </span>
        <span>
          <Clock3 size={14} />
          每周 {mission.hours} 小时
        </span>
        <span>
          <CheckCheck size={14} />
          {mission.done.length} / 12 项训练
        </span>
        {kind === "exam" && (
          <span className="mission-amber">正式考试时间待官方确认</span>
        )}
      </div>
      {subnav}
      <Tabs items={tabs} value={tab} onChange={setTab} />
      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
        {children}
      </div>
      <SetupSheet kind={kind} open={setup} onOpenChange={setSetup} />
    </div>
  );
}
export function SetupSheet({
  kind,
  open,
  onOpenChange,
}: {
  kind: MissionKind;
  open: boolean;
  onOpenChange: (value: boolean) => void;
}) {
  const { mission, update } = useMission(kind);
  return (
    <Sheet
      open={open}
      onOpenChange={onOpenChange}
      title={`${missionMeta[kind].label} · 目标设置`}
    >
      {open && (
        <SetupForm
          key={kind + mission.title + mission.target}
          kind={kind}
          onSaved={() => onOpenChange(false)}
        />
      )}
    </Sheet>
  );
}
function SetupForm({
  kind,
  onSaved,
}: {
  kind: MissionKind;
  onSaved: () => void;
}) {
  const { mission, update } = useMission(kind);
  const [title, setTitle] = useState(mission.title);
  const [target, setTarget] = useState(mission.target);
  const [hours, setHours] = useState(mission.hours);
  const [brief, setBrief] = useState(mission.brief);
  return (
    <form
      className="mission-form"
      onSubmit={(event) => {
        event.preventDefault();
        update(kind, { title: title.trim(), target, hours, brief });
        onSaved();
      }}
    >
      <p className="mission-muted">
        先确定目标、时间和你的起点。此版本使用可编辑训练模板，不会调用 AI
        生成计划。
      </p>
      <label>
        计划名称
        <input
          required
          maxLength={100}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
      </label>
      <div className="mission-form-grid">
        <label>
          {kind === "exam"
            ? "阶段完成日期"
            : kind === "travel"
              ? "计划出发日期"
              : "目标日期"}
          <input
            required
            type="date"
            value={target}
            onChange={(e) => setTarget(e.target.value)}
          />
        </label>
        <label>
          每周可投入小时
          <input
            type="number"
            required
            min={1}
            max={40}
            value={hours}
            onChange={(e) => setHours(Number(e.target.value))}
          />
        </label>
      </div>
      {kind === "exam" && (
        <p className="mission-note">
          2027 年 3
          月是你的阶段目标，不代表正式考试日期。报名、考试日期应以报考地官方公告为准。
        </p>
      )}
      <label>
        {kind === "career"
          ? "粘贴岗位 JD / 技能目标"
          : kind === "exam"
            ? "考试基础 / 备考要求"
            : "目的地 / 旅行需求"}
        <textarea
          rows={8}
          maxLength={10000}
          value={brief}
          onChange={(e) => setBrief(e.target.value)}
          placeholder={
            kind === "career"
              ? "例如：面向金融客户交付 AI 方案，掌握 RAG、API、架构设计与客户沟通……"
              : kind === "exam"
                ? "例如：有后端经验，架构理论薄弱，希望重点练习案例与论文……"
                : "例如：春节去新加坡，想能独立办理入住、点餐和问路……"
          }
        />
      </label>
      <div className="mission-note">
        保存后可进入能力诊断与训练。自动拆解、资料解析及动态排程将在后端阶段接入。
      </div>
      <Button
        type="submit"
        disabled={!title.trim() || !target || hours < 1 || hours > 40}
      >
        <Check />
        保存到本机
      </Button>
    </form>
  );
}
export function Journey({ kind }: { kind: MissionKind }) {
  const { mission, toggle } = useMission(kind);
  const [selected, setSelected] = useState(0);
  return (
    <div className="mission-journey">
      <div className="mission-stages">
        {stages[kind].map((stage, index) => (
          <button
            key={stage.title}
            onClick={() => setSelected(index)}
            aria-pressed={selected === index}
            className={selected === index ? "selected" : ""}
          >
            <span className="mission-stage-number">
              {String(index + 1).padStart(2, "0")}
            </span>
            <span>
              <strong>{stage.title}</strong>
              <small>{stage.detail}</small>
            </span>
            <ChevronRight size={15} />
          </button>
        ))}
      </div>
      <div className="mission-stage-detail">
        <span className="mission-pill">阶段 {selected + 1} / 4</span>
        <h3>{stages[kind][selected].title}</h3>
        <p className="mission-muted">
          按完成情况记录进展，勾选不等同于能力达标。
        </p>
        <div className="mission-task-list">
          {stages[kind][selected].tasks.map((task, index) => (
            <label
              key={task}
              className={
                mission.done.includes(`${selected}-${index}`) ? "done" : ""
              }
            >
              <input
                type="checkbox"
                checked={mission.done.includes(`${selected}-${index}`)}
                onChange={() => toggle(kind, `${selected}-${index}`)}
              />
              <span>{task}</span>
              <span className="mission-muted">
                {index === 0 ? "学习" : index === 1 ? "练习" : "产出"}
              </span>
            </label>
          ))}
        </div>
      </div>
    </div>
  );
}
export function Draft({
  kind,
  name,
  label,
  placeholder,
  rows = 6,
}: {
  kind: MissionKind;
  name: string;
  label: string;
  placeholder?: string;
  rows?: number;
}) {
  const { mission, update } = useMission(kind);
  return (
    <label className="mission-draft">
      {label}
      <textarea
        rows={rows}
        maxLength={10000}
        value={mission.drafts[name] || ""}
        onChange={(e) =>
          update(kind, {
            drafts: { ...mission.drafts, [name]: e.target.value },
          })
        }
        placeholder={placeholder}
      />
      <small>自动保存在本机 · {mission.drafts[name]?.length || 0} 字</small>
    </label>
  );
}
const guidedCards = [
  { kind: "career", ...builtInModules.career },
  { kind: "exam", ...builtInModules.exam },
] as const;

export function MissionCards({ plans, loading, failed }: { plans: LearningPlan[]; loading: boolean; failed: boolean }) {
  const { mission: travel } = useMission("travel");
  const { userId, workspaceId } = useSpace();
  const catalog = useGeneratedModules();
  const generated = activeGeneratedModules(catalog.data);
  const healthEntries = readArchive<unknown>(`praxis.womens-health.${userId ?? "local"}.${workspaceId}`, []);
  const health = Array.isArray(healthEntries) ? healthEntries : [];
  const healthPending = health.filter(item => item?.stage === "待核查").length;
  const scenes = Object.entries(travel.drafts).filter(([key, value]) => key.startsWith("scene-") && value.trim()).length;
  const mastered = new Set(travel.reviewed).size;

  return <div className="today-module-grid">
    {guidedCards.map(({ kind, label, icon: Icon }) => {
      const available = plans.filter(item => item.kind === kind && item.status !== "archived");
      const plan = available.find(item => item.status === "active") ?? available[0];
      const tasks = plan?.curriculum?.stages.flatMap((stage, i) => stage.tasks.map((_, j) => `${i}-${j}`)) ?? [];
      const completed = new Set(plan?.progress.done ?? []);
      const done = tasks.filter(id => completed.has(id)).length;
      return <Link key={kind} to={plan ? `/${kind}?plan=${encodeURIComponent(plan.id)}` : `/${kind}`}
        className="today-module">
        <div className="today-module-heading"><span><Icon size={18} />{label}</span><ArrowRight size={16} /></div>
        <h3>{plan?.title ?? (loading ? "读取计划…" : failed ? "计划暂不可用" : "创建计划")}</h3>
        {tasks.length > 0 ? <>
          <p>{done} / {tasks.length} 项完成 · {tasks.length - done} 项待办</p>
          <progress aria-label={`${label}任务完成情况`} max={tasks.length} value={done} />
        </> : <p>{plan ? "打开计划查看并设置学习任务" : "进入模块查看计划"}</p>}
        {available.length > 1 && <small>共 {available.length} 份计划</small>}
      </Link>;
    })}
    <Link to={builtInModules.travel.path} className="today-module">
      <div className="today-module-heading"><span><builtInModules.travel.icon size={18} />{builtInModules.travel.label}</span><ArrowRight size={16} /></div>
      <h3>场景与表达</h3>
      <p>{scenes} 个场景已练习 · {mastered} 张词卡已标记掌握</p>
      <small>{scenes ? "继续练习或复习词卡" : "待办 · 完成一次场景练习"}</small>
    </Link>
    <Link to={builtInModules.health.path} className="today-module">
      <div className="today-module-heading"><span><builtInModules.health.icon size={18} />{builtInModules.health.label}</span><ArrowRight size={16} /></div>
      <h3>选题、资料与写作</h3>
      <p>本机 {health.length} 条记录 · {healthPending} 项待核查</p>
      <small>{healthPending ? "继续核查资料" : "查看选题与草稿"}</small>
    </Link>
    {generated.map(({ module, path, spec }) => <Link key={module.id} to={path} className="today-module">
      <div className="today-module-heading"><span><Blocks size={18} />{spec.title}</span><ArrowRight size={16} /></div>
      <p>{spec.summary}</p>
      <small>{spec.sections.length} 项功能 · 打开模块</small>
    </Link>)}
  </div>;
}
