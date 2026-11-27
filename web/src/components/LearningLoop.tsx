import type { ReactNode } from "react";
import {
  ArrowRight,
  Check,
  CircleDashed,
  Layers3,
} from "lucide-react";
import { Button } from "@/components/ui/button";

export type LoopStep = {
  id: string;
  label: string;
  hint: string;
  done?: boolean;
  detail?: string;
};

export const coreLoop: LoopStep[] = [
  { id: "overview", label: "总览", hint: "今天先做什么" },
  { id: "knowledge", label: "知识点", hint: "讲义、例题与脑图" },
  { id: "practice", label: "练习", hint: "先学后练，立即反馈" },
  { id: "mock", label: "模拟", hint: "限时检验真实水平" },
  { id: "cards", label: "记忆卡", hint: "主动回忆与间隔复习" },
  { id: "review", label: "复盘", hint: "错题、薄弱点与下一步" },
];

export function LoopHeader({
  eyebrow,
  title,
  subtitle,
  meta,
  actions,
}: {
  eyebrow: string;
  title: string;
  subtitle: string;
  meta?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <header className="loop-header">
      <div className="loop-header-copy">
        <p className="loop-eyebrow">{eyebrow}</p>
        <h1>{title}</h1>
        <p className="loop-subtitle">{subtitle}</p>
        {meta && <div className="loop-meta">{meta}</div>}
      </div>
      {actions && <div className="loop-header-actions">{actions}</div>}
    </header>
  );
}

export function ProgressRing({
  value,
  label = "闭环进度",
  size = 74,
}: {
  value: number;
  label?: string;
  size?: number;
}) {
  const percent = Math.max(0, Math.min(100, Math.round(value * 100)));
  const radius = (size - 8) / 2;
  const circumference = 2 * Math.PI * radius;
  return (
    <div className="loop-ring" style={{ width: size, height: size }} role="img" aria-label={`${label} ${percent}%`}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden="true">
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke="currentColor" strokeWidth="5" className="loop-ring-track" />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="currentColor"
          strokeWidth="5"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - percent / 100)}
          transform={`rotate(-90 ${size / 2} ${size / 2})`}
          className="loop-ring-value"
        />
      </svg>
      <span>
        <strong>{percent}%</strong>
        <small>{label}</small>
      </span>
    </div>
  );
}

export function LoopNav({
  steps,
  active,
  onSelect,
  note,
}: {
  steps: LoopStep[];
  active: string;
  onSelect: (id: string) => void;
  note?: string;
}) {
  return (
    <nav className="loop-nav" aria-label="学习闭环">
      <div className="loop-nav-head">
        <span>学习闭环</span>
        <small>{note || "学 → 练 → 测 → 记 → 复盘，每一步都有记录"}</small>
      </div>
      <div className="loop-nav-track">
        {steps.map((step, index) => (
          <button
            key={step.id}
            type="button"
            aria-pressed={active === step.id}
            aria-label={`${step.label}：${step.hint}`}
            onClick={() => onSelect(step.id)}
            className={`${active === step.id ? "active" : ""} ${step.done ? "done" : ""}`}
          >
            <span className="loop-nav-index">
              {step.done ? <Check size={12} /> : String(index + 1).padStart(2, "0")}
            </span>
            <span className="loop-nav-copy">
              <strong>{step.label}</strong>
              <small>{step.detail || step.hint}</small>
            </span>
          </button>
        ))}
      </div>
    </nav>
  );
}

export function LoopOverview({
  progress,
  next,
  stats,
  steps,
  onStep,
  children,
}: {
  progress: number;
  next?: { title: string; detail: string; label: string; action: () => void };
  stats: { label: string; value: string; note?: string }[];
  steps: LoopStep[];
  onStep: (id: string) => void;
  children?: ReactNode;
}) {
  return (
    <section className="loop-overview" aria-labelledby="loop-overview-title">
      <div className="loop-overview-top">
        {next ? <div>
          <p className="loop-eyebrow">NEXT BEST ACTION</p>
          <h2 id="loop-overview-title">{next.title}</h2>
          <p>{next.detail}</p>
          <Button onClick={next.action}>
            {next.label}
            <ArrowRight />
          </Button>
        </div> : <h2 id="loop-overview-title">计划完成情况</h2>}
        <ProgressRing value={progress} />
      </div>
      <div className="loop-stats">
        {stats.map((item) => (
          <div key={item.label} className="loop-stat">
            <strong>{item.value}</strong>
            <span>{item.label}</span>
            {item.note && <small>{item.note}</small>}
          </div>
        ))}
      </div>
      {steps.length > 0 && <div className="loop-overview-map" aria-label="闭环环节">
        {steps.map((step, index) => (
          <button
            key={step.id}
            type="button"
            onClick={() => onStep(step.id)}
            className={step.done ? "done" : ""}
            aria-label={`前往${step.label}`}
          >
            <span className="loop-map-icon">{step.done ? <Check size={13} /> : <CircleDashed size={13} />}</span>
            <span>
              <strong>{index + 1}. {step.label}</strong>
              <small>{step.detail || step.hint}</small>
            </span>
          </button>
        ))}
      </div>}
      {children}
    </section>
  );
}

export function LoopSection({
  id,
  index,
  title,
  hint,
  done,
  open,
  hidden,
  action,
  children,
  className = "",
}: {
  id: string;
  index: number;
  title: string;
  hint: string;
  done?: boolean;
  open?: boolean;
  hidden?: boolean;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <details hidden={hidden} id={id} className={`loop-section ${className}`} open={open || undefined}>
      <summary>
        <span className="loop-section-index">{String(index).padStart(2, "0")}</span>
        <span className="loop-section-copy">
          <span role="heading" aria-level={2}>{title}</span>
          <small>{hint}</small>
        </span>
        <span className={`loop-section-state ${done ? "done" : ""}`}>
          {done ? "已记录" : "待完成"}
        </span>
      </summary>
      <div className="loop-section-body">
        {action && <div className="loop-section-action">{action}</div>}
        {children}
      </div>
    </details>
  );
}

export function LoopEmpty({
  title,
  detail,
  action,
}: {
  title: string;
  detail: string;
  action?: ReactNode;
}) {
  return (
    <div className="loop-empty">
      <span className="loop-empty-icon">
        <Layers3 size={22} />
      </span>
      <div>
        <h3>{title}</h3>
        <p>{detail}</p>
      </div>
      {action}
    </div>
  );
}
