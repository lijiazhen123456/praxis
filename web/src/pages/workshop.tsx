import { useEffect, useState } from "react";
import { useSession } from "@/contexts/session";
import { Link } from "umi";
import {
  ArrowRight,
  Bot,
  Building2,
  MessageCircle,
  Network,
  PencilLine,
} from "lucide-react";
import { useGrowth } from "@/contexts/growth";
import { Button } from "@/components/ui/button";
import PersonalLearning from "@/components/PersonalLearning";

const scenarios = [
  {
    id: "delivery",
    icon: Building2,
    label: "需求与交付示例",
    title: "银行制度问答助手",
    description: "把业务诉求转成边界清晰、可以验收的方案。",
    context:
      "业务团队希望员工更快找到制度依据。合规团队要求答案可追溯，技术团队要求控制数据外发。",
    task: "提出三个澄清问题，定义首版范围，并写出一个可检验的验收条件。",
    question: "没有找到足够依据时，应如何回答？谁来判断引用是否足以支持结论？",
  },
  {
    id: "architecture",
    icon: Network,
    label: "架构设计",
    title: "模型超时后的系统设计",
    description: "在成本、延迟与可靠性之间，给出你的选择。",
    context:
      "金融问答服务偶尔出现模型超时。业务要求明确状态，运维需要定位问题，供应商可能已经计费。",
    task: "比较同步等待与异步作业，说明超时、重复提交和故障恢复的处理。",
    question: "请求超时后可以立即重试吗？怎样避免重复计费和状态丢失？",
  },
  {
    id: "experiment",
    icon: Bot,
    label: "AI 实验",
    title: "混合检索是否更有效",
    description: "固定问题集，比较召回、引用和最终回答。",
    context:
      "金融资料包含缩写、制度条款和跨段信息。关键词与向量检索分别会漏掉部分问题。",
    task: "设计一个包含可答、无答案和跨段问题的评估集，定义质量、延迟与成本指标。",
    question: "命中了相关片段却仍回答错误，应检查检索、上下文还是生成？",
  },
];

export default function Workshop() {
  const { userId, workspaceId } = useSession();
  const storageKey = `praxis:workshop:${userId || "local"}:${workspaceId}`;
  return <WorkshopBody key={storageKey} storageKey={storageKey} />;
}
function WorkshopBody({ storageKey }: { storageKey: string }) {
  const { track } = useGrowth();
  const [selected, setSelected] = useState("delivery");
  const [drafts, setDrafts] = useState<Record<string, string>>(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(storageKey) || "{}");
      return Object.fromEntries(scenarios.map(s => [s.id, typeof saved?.[s.id] === "string" ? saved[s.id].slice(0, 5000) : ""]));
    } catch { return {}; }
  });
  const [storageError, setStorageError] = useState(false);
  useEffect(() => {
    try { localStorage.setItem(storageKey, JSON.stringify(drafts)); setStorageError(false); }
    catch { setStorageError(true); }
  }, [drafts, storageKey]);
  const scenario = scenarios.find((item) => item.id === selected)!;
  const draft = drafts[selected] ?? "";
  return (
    <div className="space-y-7">
      <div>
        <p className="mb-2 text-xs text-primary">{track.label} · 项目式学习</p>
        <h1 className="text-3xl font-semibold tracking-tight">
          在真实问题里，练习你的判断。
        </h1>
        <p className="mt-3 text-sm text-muted-foreground">
          选一个场景，先写下自己的方案，再对照教练追问。
        </p>
      </div>
      <PersonalLearning mode="workshop" />
      <p className="text-sm text-muted-foreground">以下是可选的通用场景示例，不代表已为你选择岗位或生成训练计划。</p>
      <div className="grid gap-4 md:grid-cols-3">
        {scenarios.map(({ id, icon: Icon, label, title, description }) => (
          <button
            key={id}
            onClick={() => setSelected(id)}
            aria-pressed={selected === id}
            className={`rounded-xl border p-5 text-left transition-colors ${selected === id ? "border-primary/25 bg-primary/5" : "border-border bg-card hover:border-primary/25"}`}
          >
            <span className="mb-4 flex items-center gap-2 text-xs text-primary">
              <Icon size={17} />
              {label}
            </span>
            <h2 className="text-base font-semibold">{title}</h2>
            <p className="mt-2 text-xs leading-6 text-muted-foreground">
              {description}
            </p>
          </button>
        ))}
      </div>
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <section className="rounded-2xl border border-border bg-card p-6">
          <p className="mb-3 text-xs text-primary">训练示例</p>
          <h2 className="text-xl font-semibold">{scenario.title}</h2>
          <h3 className="mb-2 mt-6 text-sm font-medium">场景与约束</h3>
          <p className="text-sm leading-8 text-muted-foreground">
            {scenario.context}
          </p>
          <h3 className="mb-2 mt-6 text-sm font-medium">本次练习</h3>
          <p className="text-sm leading-8">{scenario.task}</p>
          <details className="mt-6 border-t border-border pt-5">
            <summary className="flex cursor-pointer list-none items-center gap-2 text-sm text-primary">
              <MessageCircle size={16} />
              查看教练追问
            </summary>
            <p className="mt-3 text-sm leading-8 text-muted-foreground">
              {scenario.question}
            </p>
          </details>
        </section>
        <section className="rounded-2xl border border-border bg-card p-6">
          <label
            htmlFor="training-draft"
            className="mb-4 flex items-center gap-2 text-sm font-semibold"
          >
            <PencilLine size={17} />
            我的思考
          </label>
          <textarea
            id="training-draft"
            className="w-full resize-y"
            rows={10}
            maxLength={5000}
            value={draft}
            onChange={(event) =>
              setDrafts({ ...drafts, [selected]: event.target.value })
            }
            placeholder="写下问题、假设、设计或实验方法……"
          />
          <p className="my-3 text-xs text-muted-foreground">
            {storageError ? "本机保存不可用，请及时整理成笔记保存。" : "草稿已自动保存在本机，按用户和空间区分。正式记录请整理成笔记保存。"}
          </p>
          <div className="flex flex-wrap gap-2">
            {draft.trim() ? (
              <Button asChild>
                <Link
                  to="/evidence"
                  state={{
                    noteDraft: {
                      kind: "笔记",
                      title: scenario.title,
                      content: draft,
                    },
                  }}
                >
                  整理成笔记
                  <ArrowRight />
                </Link>
              </Button>
            ) : (
              <Button disabled>整理成笔记</Button>
            )}
            <Button asChild variant="outline">
              <Link to="/projects">打开我的项目</Link>
            </Button>
          </div>
        </section>
      </div>
    </div>
  );
}
