import { Link } from "umi";
import { ArrowRight, BookOpen, Check, Clock3 } from "lucide-react";
import { useLearningPlans } from "@/services/learning";
import { useSession } from "@/contexts/session";
import ReviewQueue from "@/components/ReviewQueue";
import { LoopHeader } from "@/components/LearningLoop";
import { Panel } from "@/components/MissionKit";

export default function PracticePage() {
  const learning = useLearningPlans();
  const { userId, workspaceId } = useSession();
  const plans = learning.plans;
  const examPlans = plans.filter(plan => plan.kind === "exam");
  const careerPlans = plans.filter(plan => plan.kind === "career");
  let travelMastered = 0;
  try {
    const saved = JSON.parse(localStorage.getItem(`praxis.missions.v1:${userId || "local"}:${workspaceId}`) || "null");
    const travel = saved?.missions?.find((item: { kind: string }) => item.kind === "travel");
    travelMastered = Array.isArray(travel?.reviewed) ? travel.reviewed.length : 0;
  } catch {
    /* Local progress is optional. */
  }
  const answered = plans.reduce((sum, plan) => sum + Object.keys(plan.progress.notes || {})
    .filter(key => key.startsWith("question-")).length, 0);

  return (
    <div className="mission-workspace">
      <LoopHeader
        eyebrow="PRACTICE → RECALL → REVIEW"
        title="练习与复习"
        subtitle="把到期内容集中到一个入口：岗位与考试的练习队列、英语记忆卡、三套专项闭环。先独立回忆，再看参考。"
        meta={
          <>
            <span>{plans.length} 份个人计划</span>
            <span>{answered} 条练习回答</span>
            <span>{travelMastered} 张英语词卡已掌握</span>
          </>
        }
      />
      <ReviewQueue />
      <div className="mission-three-col">
        <Link to="/exam" className="mission-goal-card mission-goal-exam">
          <div className="mission-goal-top">
            <span className="mission-pill">考试备战</span>
            <ArrowRight size={18} />
          </div>
          <h3>知识点 → 练习 → 模拟 → 复盘</h3>
          <p>{examPlans.length ? `${examPlans.length} 份考试计划 · 错题按间隔到期` : "创建考试计划后，练习与模拟会自动进入闭环"}</p>
          <div className="mission-card-bottom">
            <span>{examPlans[0]?.title || "还没有考试计划"}</span>
            <strong>{examPlans.length ? "进入" : "创建"}</strong>
          </div>
        </Link>
        <Link to="/career" className="mission-goal-card">
          <div className="mission-goal-top">
            <span className="mission-pill">岗位成长</span>
            <ArrowRight size={18} />
          </div>
          <h3>任务 → 自评 → 模拟追问</h3>
          <p>{careerPlans.length ? `${careerPlans.length} 份岗位计划 · 练习与面试追问` : "从目标岗位反推能力与实践"}</p>
          <div className="mission-card-bottom">
            <span>{careerPlans[0]?.title || "还没有岗位计划"}</span>
            <strong>{careerPlans.length ? "进入" : "创建"}</strong>
          </div>
        </Link>
        <Link to="/travel" className="mission-goal-card mission-goal-travel">
          <div className="mission-goal-top">
            <span className="mission-pill">英语学习</span>
            <ArrowRight size={18} />
          </div>
          <h3>场景 → 记忆卡 → 自测 → 复盘</h3>
          <p>{travelMastered ? `${travelMastered} 张词卡已自评掌握 · 4 个真实场景` : "机场、酒店、点餐、问路，按场景练"}</p>
          <div className="mission-card-bottom">
            <span>每日 20 分钟</span>
            <strong>进入</strong>
          </div>
        </Link>
      </div>
      <Panel eyebrow="HOW TO USE" title="复习不是重看，而是先想起来">
        <div className="mission-three-col">
          {[
            { icon: BookOpen, title: "先独立回答", text: "不要先翻参考。写下或说出你的答案，再看差距。" },
            { icon: Clock3, title: "按真实情况自评", text: "需要再练、基本想起、能解释应用，决定下次复习时间。" },
            { icon: Check, title: "回到闭环", text: "错题回到对应模块补强，而不是只收藏一道题。" },
          ].map(({ icon: Icon, title, text }) => (
            <div key={title} className="mission-note">
              <Icon size={18} />
              <strong>{title}</strong>
              <p>{text}</p>
            </div>
          ))}
        </div>
        <p className="mission-muted mt-3">
          英语记忆卡和三套专项闭环分别记录进度；本页的岗位／考试队列来自服务端已确认计划。
        </p>
      </Panel>
    </div>
  );
}
