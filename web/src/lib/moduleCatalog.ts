import { BookOpen, BriefcaseBusiness, Compass, Heart } from "lucide-react";

export const builtInModules = {
  exam: { path: "/exam", label: "考试备战", icon: Compass },
  career: { path: "/career", label: "岗位成长", icon: BriefcaseBusiness },
  travel: { path: "/travel", label: "英语学习", icon: BookOpen },
  health: { path: "/womens-health", label: "健康生活", icon: Heart },
} as const;
