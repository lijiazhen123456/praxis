import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { useSession } from "@/contexts/session";

export type MissionKind = "career" | "exam" | "travel";
export type TravelWord = { word: string; meaning: string; sentence: string; scene: string; sound: string };
export type Mission = {
  kind: MissionKind;
  title: string;
  target: string;
  hours: number;
  brief: string;
  done: string[];
  ratings: Record<string, number>;
  drafts: Record<string, string>;
  answers: Record<string, number>;
  reviewed: string[];
  personalVocabulary?: TravelWord[];
  materials: { name: string; status: string; text?: string }[];
  jobs: { title: string; url: string; description: string }[];
};
export const missionMeta = {
  career: {
    label: "岗位成长",
    route: "/career",
    eyebrow: "CAREER LAB",
    title: "自定义岗位成长计划",
    subtitle: "从岗位要求，到独立交付",
    duration: "12 周训练模板",
    color: "indigo",
  },
  exam: {
    label: "考试备战",
    route: "/exam",
    eyebrow: "EXAM STUDIO",
    title: "自定义考试备战计划",
    subtitle: "让知识变成考场上的判断",
    duration: "阶段目标 · 2027 年 3 月",
    color: "amber",
  },
  travel: {
    label: "英语学习",
    route: "/travel",
    eyebrow: "ENGLISH LAB",
    title: "英语学习 · 场景与表达",
    subtitle: "把英语带进真实场景",
    duration: "每日 20 分钟 · 场景闭环",
    color: "sky",
  },
} as const;
export const careerSkills = [
  "需求澄清",
  "Python / API",
  "RAG 与评估",
  "架构与可靠性",
  "客户演示",
  "英文沟通",
];
export const stages: Record<
  MissionKind,
  { title: string; detail: string; tasks: string[] }[]
> = {
  career: [
    {
      title: "定位与诊断",
      detail: "第 1 周 · 知道差距在哪里",
      tasks: ["导入一份目标岗位 JD", "完成六项能力自评", "定义项目的验收条件"],
    },
    {
      title: "补齐核心能力",
      detail: "第 2—4 周 · 学完立即用",
      tasks: [
        "解释 RAG 的完整调用链",
        "设计一组有代表性的评估题",
        "记录一次技术选型取舍",
      ],
    },
    {
      title: "完成交付项目",
      detail: "第 5—9 周 · 做出可讲述的作品",
      tasks: [
        "设计金融制度问答方案",
        "验证超时与幂等边界",
        "完成演示和交付手册",
      ],
    },
    {
      title: "面试与上岗演练",
      detail: "第 10—12 周 · 接受追问",
      tasks: [
        "练习技术与系统设计面试",
        "用英文做一次项目介绍",
        "模拟入职首周的需求沟通",
      ],
    },
  ],
  exam: [
    {
      title: "建立知识地图",
      detail: "阶段 01 · 对齐资料与大纲",
      tasks: [
        "录入备考目标和阶段日期",
        "整理教材章节与考点",
        "完成一组基线练习",
      ],
    },
    {
      title: "章节与主动回忆",
      detail: "阶段 02 · 理解后再检验",
      tasks: ["练习架构质量属性", "整理错题原因", "脱离笔记解释一个知识点"],
    },
    {
      title: "案例与论文",
      detail: "阶段 03 · 训练表达与取舍",
      tasks: ["完成一份案例推理", "整理真实项目素材", "完成论文提纲自查"],
    },
    {
      title: "模拟与补弱",
      detail: "阶段 04 · 根据错题调整",
      tasks: ["完成限时短测", "重做未掌握的题目", "核对正式考试报名信息"],
    },
  ],
  travel: [
    {
      title: "旅程与基础诊断",
      detail: "第 1 站 · 先知道会用到什么",
      tasks: ["填写目的地和旅行需求", "学习机场高频表达", "听懂一句简单提问"],
    },
    {
      title: "场景听说",
      detail: "第 2 站 · 先听，再试着回答",
      tasks: ["练习酒店入住对话", "表达饮食限制", "请求对方放慢语速"],
    },
    {
      title: "阅读与词汇",
      detail: "第 3 站 · 在真实语境里记忆",
      tasks: ["阅读一段入住提示", "回忆五个旅行词汇", "整理本周常用表达"],
    },
    {
      title: "出发前彩排",
      detail: "第 4 站 · 完成一次完整旅程",
      tasks: [
        "完成机场到酒店情景练习",
        "练习问路和寻求帮助",
        "整理随身表达清单",
      ],
    },
  ],
};
function defaults(): Mission[] {
  const date = new Date();
  date.setDate(date.getDate() + 84);
  return (["career", "exam", "travel"] as MissionKind[]).map((kind) => ({
    kind,
    title: missionMeta[kind].title,
    target:
      kind === "career"
        ? date.toISOString().slice(0, 10)
        : kind === "exam"
          ? "2027-03-31"
          : "2027-02-01",
    hours: kind === "career" ? 8 : kind === "exam" ? 6 : 3,
    brief: "",
    done: [],
    ratings: {},
    drafts: {},
    answers: {},
    reviewed: [],
    materials: [],
    jobs: [],
  }));
}
type Value = {
  missions: Mission[];
  update: (kind: MissionKind, patch: Partial<Mission>) => void;
  toggle: (kind: MissionKind, id: string) => void;
  storageError: boolean;
};
const Context = createContext<Value | null>(null);
export function MissionProvider({ children }: { children: ReactNode }) {
  const { workspaceId, userId } = useSession();
  const key = `praxis.missions.v1:${userId || "local"}:${workspaceId}`;
  const [storageError, setStorageError] = useState(false);
  const [missions, setMissions] = useState<Mission[]>(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(key) || "null");
      if (saved?.version === 1 && Array.isArray(saved.missions)) {
        return defaults().map((base) => {
          const item = saved.missions.find(
            (m: Mission) => m.kind === base.kind,
          );
          return item &&
            typeof item.title === "string" &&
            Array.isArray(item.done) &&
            Array.isArray(item.materials) &&
            Array.isArray(item.jobs) &&
            item.drafts &&
            typeof item.drafts === "object" &&
            item.ratings &&
            typeof item.ratings === "object" &&
            item.answers &&
            typeof item.answers === "object" &&
            Array.isArray(item.reviewed)
            ? { ...base, ...item }
            : base;
        });
      }
    } catch {
      /* A blocked or corrupted store starts a fresh local prototype. */
    }
    return defaults();
  });
  useEffect(() => {
    try {
      localStorage.setItem(key, JSON.stringify({ version: 1, missions }));
      setStorageError(false);
    } catch {
      setStorageError(true);
    }
  }, [key, missions]);
  function update(kind: MissionKind, patch: Partial<Mission>) {
    setMissions((current) =>
      current.map((m) => (m.kind === kind ? { ...m, ...patch, kind } : m)),
    );
  }
  function toggle(kind: MissionKind, id: string) {
    setMissions((current) =>
      current.map((m) =>
        m.kind !== kind
          ? m
          : {
              ...m,
              done: m.done.includes(id)
                ? m.done.filter((x) => x !== id)
                : [...m.done, id],
            },
      ),
    );
  }
  return (
    <Context.Provider value={{ missions, update, toggle, storageError }}>
      {children}
    </Context.Provider>
  );
}
export function useMissions() {
  const value = useContext(Context);
  if (!value) throw new Error("MissionProvider required");
  return value;
}
export function useMission(kind: MissionKind) {
  const value = useMissions();
  return { ...value, mission: value.missions.find((m) => m.kind === kind)! };
}
