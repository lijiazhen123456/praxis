export const chatCategoryLabels = {
  "exam": "考试备战",
  "womens-health": "健康生活",
  "english": "英语学习",
  "career": "岗位成长",
  "recruitment": "岗位机会",
  "discovery": "发现与学习",
  "knowledge": "知识库",
  "notes": "学习笔记",
  "practice": "复习实践",
  "general": "通用问答"
} as const;

export type ChatCategory = keyof typeof chatCategoryLabels;

export function chatCategoryForPath(path: string): ChatCategory {
  const route = path.split("/")[1];
  if (route === "travel") return "english";
  if (route === "today") return "discovery";
  switch (route) {
    case "womens-health":
    case "exam":
    case "career":
    case "recruitment":
    case "knowledge":
    case "notes":
    case "practice":
      return route;
    default:
      return "general";
  }
}
