import { connectLocally } from './sessionHelper';
import { test, expect, type Page } from "@playwright/test";

const curriculum = {
  summary: "从岗位要求出发，先诊断再交付。",
  assumptions: ["目标岗位的具体技术栈待确认"],
  skills: [{ name: "需求澄清", criterion: "能写出可验收的范围与边界" }],
  stages: [
    {
      title: "定位与诊断",
      objective: "知道自己和目标的差距",
      tasks: [{ title: "导入一份目标岗位 JD", minutes: 30, acceptance: "能指出三项硬性要求" }],
      questions: [
        {
          question: "客户说需要一个 AI 助手，你首先澄清什么？",
          reference: "先确认使用者、流程、痛点和可衡量目标。",
          study_material: "需求澄清从使用者、场景、约束和验收四件事开始。",
          module: "需求",
          knowledge_point: "需求澄清",
          question_type: "概念",
        },
        {
          question: "首版验收条件应该怎么写？",
          reference: "写成可观察、可重复验证的条件。",
          study_material: "验收条件要能被第三方重复检查，而不是“体验好”。",
          module: "需求",
          knowledge_point: "验收条件",
          question_type: "应用",
        },
      ],
    },
  ],
};

const plan = {
  id: "plan-career",
  kind: "career",
  title: "Java 后端工程师",
  target_date: "2027-03-31",
  weekly_hours: 6,
  status: "active",
  version: 3,
  profile: { goal: "能独立交付后端模块", baseline: "有基础", requirements: "", preferences: "", wizard_step: 3 },
  curriculum,
  progress: { done: [], notes: {}, ratings: {} },
  sources: [],
};

const examPlan = { ...plan, id: "plan-exam", kind: "exam", title: "系统架构设计师" };

const sprintResult = {
  summary: "先补质量属性，再用案例题验证。",
  days: [1, 2, 3, 4, 5, 6, 7].map(day => ({
    day,
    focus: day <= 3 ? "质量属性" : "案例表达",
    minutes: 30,
    tasks: [{ title: "复述并举例", minutes: 20, acceptance: "不看资料说出三个属性及取舍" }],
    practice: "做一道案例题并自评",
    evidence: ["weak:1"],
  })),
  risks: ["时间紧，优先保证案例题"],
  next_check: "第 7 天做一次 15 分钟复测",
};

async function mock(page: Page) {
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    if (path.endsWith('/auth/login') || path.endsWith('/auth/register')) return route.fulfill({ json: { token: 'account-test-token' } });
    const method = request.method();
    const json = (data: unknown, status = 200) => route.fulfill({ json: data, status });
    if (path.endsWith("/me")) return json({
      id: "loop-user",
      display_name: "学习者",
      workspaces: [{ id: "loop-space", name: "个人学习空间", role: "owner" }],
    });
    if (path.endsWith("/context")) return json({ id: "loop-space", name: "个人学习空间", role: "owner" });
    if (path.endsWith("/travel/state")) return json({ version: 0, state: null });
    if (path.endsWith("/travel/weekly")) return json({ status: "unavailable", items: [], source: "BBC" });
    if (path.endsWith("/travel/expressions")) return json([]);
    if (path.endsWith("/travel/source")) return json({
      title: "Airport listening",
      url: "https://example.com/listening",
      text: "At the airport, please show your boarding pass and passport. Then go through security and find your gate. The departure time is on your boarding pass. Listen for the gate number before you board.",
    });
    if (path.endsWith("/ai/chat") || path.endsWith("/travel/study-ai")) return json({
      id: "words-run",
      status: "ready",
      result: {
        content: JSON.stringify({
          words: [
            { word: "boarding pass", sound: "/ˈbɔːr.dɪŋ pæs/", meaning: "登机牌", sentence: "please show your boarding pass", translation: "请出示你的登机牌", reason: "机场高频表达" },
            { word: "passport", sound: "/ˈpæs.pɔːrt/", meaning: "护照", sentence: "please show your boarding pass and passport", translation: "请出示登机牌和护照", reason: "出入境必备" },
            { word: "security", sound: "/sɪˈkjʊr.ə.ti/", meaning: "安检", sentence: "Then go through security", translation: "然后通过安检", reason: "机场流程" },
            { word: "departure", sound: "/dɪˈpɑːr.tʃɚ/", meaning: "出发；离港", sentence: "The departure time is on your boarding pass", translation: "出发时间在登机牌上", reason: "时间信息" },
            { word: "gate", sound: "/ɡeɪt/", meaning: "登机口", sentence: "find your gate", translation: "找到你的登机口", reason: "登机关键信息" },
          ],
        }),
      },
    });
    if (path.endsWith("/learning-plans/review-queue")) return json([]);
    if (path.endsWith("/ai/chat-conversations")) return json([{ id: "c1", title: "如何学习 SQL", category: "exam", status: "ready" }]);
    if (path.endsWith("/ai/chat-conversations/c1")) return json({
      history: [
        { role: "user", content: "如何学习 SQL？" },
        { role: "assistant", content: "先理解 SELECT，再用真实问题练习。" },
      ],
      question: "再举一个例子",
      mode: "direct",
      run: { id: "r1", status: "ready", model: "test", result: { content: "用查询练习验证理解。", truncated: false, steps: [] } },
    });
    if (path.endsWith("/learning-plans")) {
      if (method === "GET") {
        const kind = url.searchParams.get("kind");
        return json(kind === "exam" ? [examPlan] : kind === "career" ? [plan] : [plan, examPlan]);
      }
    }
    if (path.endsWith("/learning-plans/plan-career/runs") || path.endsWith("/learning-plans/plan-exam/runs")) return json([]);
    if (path.endsWith("/sprint-agent") && method === "POST") return json({
      id: "sprint-1",
      mode: "dynamic",
      status: "ready",
      result: sprintResult,
      loop: { reason: "model_finished", model_calls: 2, tool_calls: 1, budget_model_calls: 3, budget_tool_steps: 2 },
      trace: [
        { type: "model", name: "analyst", step: 1, decision: "tool_call" },
        { type: "tool", name: "read_weak_points", step: 1, count: 1, refs: ["weak:1"] },
        { type: "model", name: "analyst", step: 2, decision: "answer" },
      ],
    });
    if (path.endsWith("/sprint-agent/sprint-1")) return json({
      id: "sprint-1",
      mode: "dynamic",
      status: "ready",
      result: sprintResult,
      loop: { reason: "model_finished", model_calls: 2, tool_calls: 1, budget_model_calls: 3, budget_tool_steps: 2 },
      trace: [],
    });
    if (path.endsWith("/progress") && method === "PUT") {
      const body = request.postDataJSON();
      const progressPlan = path.includes("plan-exam") ? examPlan : plan;
      return json({
        ...progressPlan,
        version: progressPlan.version + 1,
        progress: { done: [], ratings: {}, notes: body.notes },
      });
    }
    if (path.endsWith("/chapter-outline")) return json([{ name: "需求", source: "JD.md", topics: ["澄清"] }]);
    if (path.endsWith("/learning-plans/plan-exam/exam") || path.endsWith("/learning-plans/plan-career/exam")) {
      return json({ attempt: null, server_now: new Date().toISOString(), history: [] });
    }
    if (path.endsWith("/exam-review")) return json([]);
    if (path.endsWith("/learning-plans/study-library")) return json([]);
    return json({ error: { message: `unmocked ${method} ${path}` } }, 404);
  });
}

async function connect(page: Page, path: string) {
  await connectLocally(page, path);
}

test.beforeEach(async ({ page }) => {
  await mock(page);
});

test("主导航按学习闭环分组，岗位成长可跳到练习、记忆卡与复盘", async ({ page }) => {
  await connect(page, "/career");
  const nav = page.getByRole("navigation", { name: "主导航" });
  await expect(nav.getByText("学习闭环")).toBeVisible();
  await expect(nav.getByRole("link", { name: "考试备战" })).toBeVisible();
  await expect(nav.getByRole("link", { name: "岗位成长" })).toBeVisible();
  await expect(nav.getByRole("link", { name: "英语学习" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "岗位成长", exact: true })).toBeVisible();

  const loop = page.getByRole("navigation", { name: "学习闭环" });
  await loop.getByRole("button", { name: /实践演练：/ }).click();
  await expect(page.locator("#exam-practice-section")).toBeVisible();
  await expect(page.getByRole("heading", { name: "练习与复盘" })).toBeVisible();

  await loop.getByRole("button", { name: /记忆卡：/ }).click();
  await page.getByRole("button", { name: "翻卡", exact: true }).first().click();
  await expect(page.getByRole("button", { name: "翻卡查看答案" }).first()).toBeVisible();
  await page.getByRole("button", { name: "翻卡查看答案" }).first().click();
  await expect(page.getByRole("region", { name: "记忆卡答案" }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "已记住" }).first()).toBeVisible();

  await loop.getByRole("button", { name: /复盘：/ }).click();
  await expect(page.getByRole("heading", { name: "学习复盘与下一步" })).toBeVisible();
  await expect(page.getByText("本轮待补强")).toBeVisible();
  await page.screenshot({ path: "test-results/learning-loop-career.png", fullPage: true });
});

test("英语学习有知识地图、自测模拟与复盘", async ({ page }) => {
  await connect(page, "/travel");
  await expect(page.getByRole("heading", { name: "英语学习 · 场景与表达", exact: true })).toBeVisible();
  const loop = page.getByRole("navigation", { name: "学习闭环" });
  await expect(loop).toBeVisible();

  await page.getByRole("tab", { name: "知识地图" }).click();
  await expect(page.getByText("把场景、功能和表达连起来")).toBeVisible();
  await page.screenshot({ path: "test-results/english-map.png", fullPage: true });

  await page.getByRole("tab", { name: "自测模拟" }).click();
  await page.getByRole("button", { name: "开始 8 分钟自测" }).click();
  for (let index = 0; index < 10; index += 1) {
    await page.getByRole("group", { name: new RegExp(`第 ${index + 1} 题选项`) })
      .getByRole("button").first().click();
    if (index < 9) await page.getByRole("button", { name: "下一题" }).click();
  }
  await page.getByRole("button", { name: "交卷并查看结果" }).click();
  await expect(page.getByRole("heading", { name: /得分 \d+ \/ 10/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "再测一次" })).toBeVisible();
  await page.getByRole("button", { name: "再测一次" }).click();
  await expect(page.getByRole("heading", { name: "你想确认这道菜是否含坚果，最清楚的问法是？" })).toBeVisible();
  await page.screenshot({ path: "test-results/english-quiz.png", fullPage: true });

  await page.getByRole("tab", { name: "学习复盘" }).click();
  await expect(page.getByRole("heading", { name: "学习复盘", exact: true })).toBeVisible();
  await expect(page.getByText("自测记录")).toBeVisible();
  await page.getByText("查看逐题作答").click();
  await expect(page.getByText("作答 I don't like peanuts. · 需复习")).toBeVisible();
});

test("英语链接素材可生成生词卡并回到素材重听", async ({ page }) => {
  await connect(page, "/travel");
  await page.getByRole("tab", { name: "听力生词" }).click();
  await page.getByRole("button", { name: /网页链接/ }).click();
  await page.getByLabel("公开网页链接").fill("https://example.com/listening");
  await page.getByRole("button", { name: "读取链接正文" }).click();
  await expect(page.getByLabel("素材标题")).toHaveValue("Airport listening");
  await expect(page.getByLabel("英文正文")).toHaveValue(/boarding pass/);

  await page.getByRole("checkbox", { name: /允许将这段文本发送给模型/ }).check();
  await page.getByRole("button", { name: "AI 生成生词卡" }).click();
  await expect(page.getByRole("heading", { name: "候选生词 · 5 张" })).toBeVisible();
  await page.screenshot({ path: "test-results/english-source-lab.png", fullPage: true });
  await page.getByRole("button", { name: "加入记忆卡" }).click();
  await expect(page.getByText(/已加入 5 张生词卡/)).toBeVisible();
  await expect(page.getByRole("heading", { name: "重新听这段素材" })).toBeVisible();

  await page.getByRole("button", { name: "显示原文" }).click();
  await expect(page.locator(".mission-source-text").filter({ hasText: "At the airport" })).toBeVisible();
  await page.getByRole("button", { name: "去记忆卡复习" }).click();
  await expect(page.getByRole("tab", { name: "记忆卡", selected: true })).toBeVisible();
  await page.getByLabel("搜索词汇").fill("boarding pass");
  await page.getByText(/浏览词汇与例句/).click();
  await expect(page.getByText(/boarding pass/).first()).toBeVisible();
  await page.getByRole("tab", { name: "听力生词" }).click();
  await expect(page.getByRole("heading", { name: "重新听这段素材" })).toBeVisible();
  await page.screenshot({ path: "test-results/english-source-link.png", fullPage: true });
});

test("英语听力可上传音频、从原文生成生词并在背词后重听", async ({ page }) => {
  await connect(page, "/travel");
  await page.getByRole("tab", { name: "听力生词" }).click();
  await page.getByRole("button", { name: /听力 \+ 原文/ }).click();
  await page.locator('input[type="file"][accept="audio/*"]').setInputFiles({
    name: "airport-check-in.mp3",
    mimeType: "audio/mpeg",
    buffer: Buffer.from("practice audio placeholder"),
  });
  await page.getByLabel("素材标题").fill("Airport check-in listening");
  await page.getByLabel("听力原文 / 字幕").fill(
    "At the airport, please show your boarding pass and passport. Then go through security and find your gate. The departure time is on your boarding pass. Listen for the gate number before you board.",
  );
  await page.getByRole("checkbox", { name: /允许将这段文本发送给模型/ }).check();
  await page.getByRole("button", { name: "AI 生成生词卡" }).click();
  await expect(page.getByRole("heading", { name: "候选生词 · 5 张" })).toBeVisible();
  await page.getByRole("button", { name: "加入记忆卡" }).click();
  await expect(page.getByRole("heading", { name: "重新听这段素材" })).toBeVisible();
  await expect(page.locator('audio[aria-label="当前听力素材"]')).toBeVisible();
  await page.getByRole("button", { name: "0.8x 慢速" }).click();
  await page.getByRole("button", { name: "显示原文" }).click();
  await expect(page.locator(".mission-source-text").filter({ hasText: "security" })).toBeVisible();
  await page.screenshot({ path: "test-results/english-source-listening.png", fullPage: true });
});

test("考试备战可运行 7 天冲刺 Agent 并保存草稿", async ({ page }) => {
  await connect(page, "/exam");
  await expect(page.getByRole("heading", { name: "系统架构设计师", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "打开冲刺 Agent" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("heading", { name: "7 天冲刺 Agent" })).toBeVisible();
  await dialog.getByRole("checkbox", { name: /允许将当前计划、薄弱点/ }).check();
  await dialog.getByRole("button", { name: "生成 7 天冲刺计划" }).click();
  await expect(dialog.getByText("先补质量属性，再用案例题验证。")).toBeVisible();
  await expect(dialog.getByText("Day 1 · 质量属性")).toBeVisible();
  await expect(dialog.getByText(/模型调用 2\/3/)).toBeVisible();
  await dialog.getByRole("button", { name: "确认并保存到学习记录" }).click();
  await expect(dialog.getByRole("button", { name: "已保存到学习记录" })).toBeVisible();
  await page.screenshot({ path: "test-results/exam-sprint-agent.png", fullPage: true });
});

test("智能问答直接输入，并可打开历史", async ({ page }) => {
  await connect(page, "/assistant");
  await page.setViewportSize({ width: 390, height: 800 });
  await expect(page.getByRole("heading", { name: "智能问答" })).toBeVisible();
  const composer = page.getByRole("textbox", { name: "聊天消息" });
  await composer.fill("解释一个概念");
  await composer.press("Shift+Enter");
  await expect(composer).toHaveValue("解释一个概念\n");
  const history = page.getByRole("button", { name: "历史对话", exact: true });
  await expect(history).toHaveAttribute("aria-expanded", "false");
  await history.click();
  const entry = page.getByRole("button", { name: "如何学习 SQL", exact: true });
  await expect(entry).toBeHidden();
  await page.locator("summary").filter({ hasText: "考试备战" }).click();
  await entry.click();
  await expect(page.getByRole("log")).toContainText("先理解 SELECT");
  await page.screenshot({ path: "test-results/assistant-compact.png", fullPage: true });
});
