import { createContext, useContext, useState, type ReactNode } from "react";

export const tracks = [
  {
    id: "general",
    label: "自主学习",
    short: "通用",
    title: "从自己的目标开始",
    detail: "先建立自己的岗位或考试计划，再围绕目标学习、实践与复盘。以下模板仅供参考。",
    stages: ["明确目标", "了解基础", "制定计划", "学习与实践", "验证与复盘"],
  },
  {
    id: "fde",
    label: "FDE 能力",
    short: "FDE",
    title: "把需求带到交付现场",
    detail: "从客户问题出发，练习需求澄清、方案验证与交付。",
    stages: [
      "发现业务问题",
      "澄清需求与约束",
      "方案与 PoC",
      "集成与验证",
      "演示交付与复盘",
    ],
  },
  {
    id: "architecture",
    label: "架构师",
    short: "架构",
    title: "让每个技术选择都有依据",
    detail: "在业务约束下设计系统，记录决策，并验证故障边界。",
    stages: [
      "理解质量属性",
      "划定系统边界",
      "比较方案取舍",
      "验证故障与恢复",
      "评审与演进",
    ],
  },
  {
    id: "ai",
    label: "AI 大模型",
    short: "AI",
    title: "用实验建立对模型的判断",
    detail: "从模型调用到检索与 Agent，用同一问题集观察质量、延迟和成本。",
    stages: [
      "模型与提示基础",
      "检索与引用",
      "评估与重排",
      "工具与 Agent",
      "部署与可观测性",
    ],
  },
  {
    id: "english",
    label: "英语表达",
    short: "英语",
    title: "用英语讲清你的方案",
    detail: "围绕技术与客户情景练习表达，把英语融入真实项目。",
    stages: [
      "核心技术词汇",
      "需求澄清表达",
      "架构讲解",
      "英文交付邮件",
      "项目演示",
    ],
  },
  {
    id: "exam",
    label: "软考备考",
    short: "软考",
    title: "把理解转成清晰的解题过程",
    detail: "梳理知识点、分析案例，并把项目经历组织成论述。",
    stages: ["梳理大纲", "专项练习", "案例分析", "论文表达", "模拟与错题复盘"],
  },
];
export type Track = (typeof tracks)[number];
const GrowthContext = createContext<{
  track: Track;
  setTrack: (id: string) => void;
} | null>(null);

export function GrowthProvider({ children }: { children: ReactNode }) {
  const [id, setTrack] = useState("general");
  return (
    <GrowthContext.Provider
      value={{ track: tracks.find((item) => item.id === id)!, setTrack }}
    >
      {children}
    </GrowthContext.Provider>
  );
}

export function useGrowth() {
  const context = useContext(GrowthContext);
  if (!context) throw new Error("GrowthProvider is required");
  return context;
}
