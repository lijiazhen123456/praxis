import { useState } from "react";
import { Link } from "umi";
import { ArrowRight, Waypoints } from "lucide-react";
import { useGrowth, type Track } from "@/contexts/growth";
import { Button } from "@/components/ui/button";
import PersonalLearning from "@/components/PersonalLearning";

export default function GrowthPage() {
  const { track } = useGrowth();
  const [preview, setPreview] = useState(false);
  return <div className="space-y-7">
    <h1 className="text-3xl font-semibold">我的能力路径</h1>
    <p className="text-sm text-muted-foreground">路径来自你创建并确认的计划，系统不会默认替你选择 FDE 或其他岗位。</p>
    <PersonalLearning mode="path" />
    <Button variant="outline" onClick={() => setPreview(!preview)}>{preview ? "收起参考模板" : "浏览参考模板"}</Button>
    {preview && <TrackPath key={track.id} track={track} />}
  </div>;
}

function TrackPath({ track }: { track: Track }) {
  const [stage, setStage] = useState(0);
  return (
    <div className="space-y-7">
      <div>
        <p className="mb-2 text-xs text-primary">成长方向 · {track.label}</p>
        <h1 className="text-3xl font-semibold tracking-tight">
          每一阶段，都有下一步。
        </h1>
        <p className="mt-3 text-sm text-muted-foreground">{track.detail}</p>
      </div>
      <Link to="/missions" className="mission-entry-link">
        <span>
          <strong>从一个具体目标，开启专项成长计划</strong>
          <small>岗位成长 / 考试备战 / 旅行英语 · 分别组织学习与实践</small>
        </span>
        <ArrowRight size={18} />
      </Link>
      <div className="rounded-lg border border-primary/15 bg-primary/5 px-4 py-3 text-xs text-primary">
        路径模板预览 · 阶段安排和能力评估将在后续接入，当前可浏览并选择训练。
      </div>
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.2fr)_minmax(280px,1fr)]">
        <section className="rounded-2xl border border-border bg-card p-6">
          <h2 className="mb-6 text-sm font-semibold">{track.label}成长路径</h2>
          <ol className="list-none space-y-3 !p-0">
            {track.stages.map((title, index) => (
              <li key={title}>
                <button
                  onClick={() => setStage(index)}
                  aria-pressed={stage === index}
                  className={`flex w-full items-center gap-4 rounded-xl border p-4 text-left transition-colors ${stage === index ? "border-primary/20 bg-primary/5" : "border-border bg-card hover:bg-secondary/50"}`}
                >
                  <span
                    className={`flex size-9 shrink-0 items-center justify-center rounded-lg ${stage === index ? "bg-primary text-primary-foreground" : "bg-secondary text-muted-foreground"}`}
                  >
                    <Waypoints size={17} />
                  </span>
                  <span className="flex-1 text-sm font-medium">{title}</span>
                  <ArrowRight size={15} className="text-muted-foreground" />
                </button>
              </li>
            ))}
          </ol>
        </section>
        <section className="self-start rounded-2xl border border-border bg-card p-6">
          <p className="mb-2 text-xs text-primary">阶段练习建议</p>
          <h2 className="text-xl font-semibold">{track.stages[stage]}</h2>
          <div className="my-6 space-y-5 text-sm">
            <div>
              <h3 className="mb-2 font-medium">先理解</h3>
              <p className="leading-7 text-muted-foreground">
                选择一个真实业务问题，写下背景、已有知识和待核实的信息。
              </p>
            </div>
            <div>
              <h3 className="mb-2 font-medium">再练习</h3>
              <p className="leading-7 text-muted-foreground">
                围绕本阶段完成一次小型演练，记录判断及其依据。
              </p>
            </div>
            <div>
              <h3 className="mb-2 font-medium">检查理解</h3>
              <p className="leading-7 text-muted-foreground">
                能否向他人解释思路？约束变化时，你会怎样调整？
              </p>
            </div>
          </div>
          <Button asChild className="w-full">
            <Link to="/workshop">
              进入实战工坊
              <ArrowRight />
            </Link>
          </Button>
          <Button asChild variant="ghost" className="mt-2 w-full">
            <Link to="/goals">关联我的成长目标</Link>
          </Button>
        </section>
      </div>
    </div>
  );
}
