import { connectLocally } from './sessionHelper';
import { test, expect, type Page } from "@playwright/test";
const content = "使用Python、SQL、RAG开发金融知识助手，负责API设计与性能评估。";
const analysis = {
  overview: "金融AI开发岗位，侧重工程与检索评估",
  highlights: ["金融业务与AI落地"],
  skills: [
    {
      name: "Python",
      requirement_quote: "Python",
      experience_quote: "Python",
      advice: "用项目继续验证",
    },
  ],
  risks: ["状态以官网为准"],
  learning_focus: ["补齐RAG评估实践"],
  fit_notes: "Python经历有依据，RAG需要补齐",
};
test.beforeEach(async ({ context }) => {
  let experience = "Python SQL API";
  let bookmarked = false;
  let jobVersion = 1;
  let analyses: any[] = [];
  let refreshed = false;
  let cloud: any = null;
  let cloudVersion = 0;
  let corrected: any[] = [];
  let reviewed = false;
  let imported = false;
  let weekUpdated = false;
  const plan = {
    id: "plan-1",
    kind: "career",
    title: "金融技术成长",
    version: 3,
    target_date: "2027-03-01",
    weekly_hours: 5,
    profile: { baseline: "Python SQL API", goal: "金融工程", wizard_step: 3 },
    curriculum: null,
    progress: {},
    sources: [],
  };
  const job = () => ({
    id: "job-1",
    title: "金融AI工程师",
    company: "示例证券公司",
    sector: "securities",
    location: "上海",
    url: "https://careers.citics.com/social/headquarters",
    content,
    version: jobVersion,
    bookmarked,
    published_at: null,
    date_kind: "unknown",
    checked_at: "2026-11-19T08:00:00Z",
    expires_at: null,
    expired: false,
    source: "citics",
    match: {
      score: 67,
      matched: ["Python", "SQL"],
      missing: ["RAG"],
      basis: "关键词覆盖",
    },
  });
  await context.route("**/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    if (path.endsWith('/auth/login') || path.endsWith('/auth/register')) return route.fulfill({ json: { token: 'account-test-token' } });
    const method = request.method();
    const json = (data: unknown, status = 200) =>
      route.fulfill({ json: data, status });
    if (path.endsWith("/me"))
      return json({
        id: "study-user",
        display_name: "学习者",
        workspaces: [{ id: "study-space", name: "成长空间", role: "owner" }],
      });
    if (path.endsWith("/context"))
      return json({ id: "study-space", name: "成长空间", role: "owner" });
    if (path.endsWith("/learning-plans/review-queue"))
      return json(
        reviewed
          ? []
          : [
              {
                plan_id: "plan-1",
                title: "金融技术成长",
                kind: "career",
                expected_version: 3,
                stage: 0,
                question: 0,
                stage_title: "基础",
                prompt: "如何验证你的理解？",
                reference: "先解释，再做实验。",
                answer: "",
                due: "2026-11-19",
              },
            ],
      );
    if (path.endsWith("/learning-plans/plan-1/review")) {
      reviewed = true;
      return json(plan);
    }
    if (path.endsWith("/learning-plans")) return json([plan]);
    if (path.endsWith("/recruitment/profile")) {
      if (method === "PUT") experience = request.postDataJSON().experience;
      return json({ experience });
    }
    if (path.endsWith("/recruitment/sources"))
      return json([
        {
          key: "citics",
          label: "中信证券官网",
          mode: "public",
          url: "https://careers.citics.com",
          sector: "securities",
        },
        {
          key: "boss",
          label: "BOSS直聘原文导入",
          mode: "manual",
          url: "https://www.zhipin.com",
          sector: "fintech",
        },
      ]);
    if (path.endsWith("/recruitment/refreshes"))
      return json(
        refreshed
          ? [
              {
                id: "refresh-1",
                status: "ready",
                results: {
                  citics: {
                    status: "ready",
                    count: 1,
                    message: "公开查询完成",
                  },
                  boss: { status: "manual", message: "请导入原文" },
                },
              },
            ]
          : [],
      );
    if (path.endsWith("/recruitment/refresh")) {
      refreshed = true;
      return json(
        {
          id: "refresh-1",
          status: "ready",
          results: {
            citics: { status: "ready", count: 1, message: "公开查询完成" },
          },
        },
        202,
      );
    }
    if (path.endsWith("/recruitment/jobs")) {
      if (method === "POST") {
        imported = true;
        return json({ ...job(), ...request.postDataJSON() }, 201);
      }
      return json({
        items:
          url.searchParams.get("bookmarked") === "true" && !bookmarked
            ? []
            : refreshed || imported
              ? [job()]
              : [],
        total: refreshed || imported ? 1 : 0,
        has_experience: !!experience,
        basis: "个人经历关键词覆盖优先，同分按官网时间降序",
      });
    }
    if (path.endsWith("/jobs/job-1/bookmark")) {
      bookmarked = request.postDataJSON().bookmarked;
      jobVersion++;
      return json(job());
    }
    if (path.endsWith("/jobs/job-1/analyses")) return json(analyses);
    if (path.endsWith("/jobs/job-1/analyze")) {
      analyses = [
        { id: "analysis-1", status: "ready", model: "test", result: analysis },
      ];
      return json(analyses[0], 202);
    }
    if (path.endsWith("/jobs/job-1/apply-to-plan"))
      return json({ plan, run: { id: "generated-1", status: "queued" } }, 202);
    if (path.endsWith("/travel/state")) {
      if (method === "PUT") {
        cloud = request.postDataJSON().state;
        cloudVersion++;
      }
      return json({ version: cloudVersion, state: cloud });
    }
    if (path.endsWith("/travel/expressions")) {
      if (method === "POST") {
        const data = request.postDataJSON();
        corrected = [
          {
            id: "correct-1",
            status: "ready",
            scene: data.scene,
            answer: data.answer,
            result: {
              corrected_text: "Could I check in, please?",
              explanation: "使用礼貌请求表达。",
              alternatives: [],
              practice_tip: "跟读并连接check in。",
            },
          },
        ];
        return json(corrected[0], 202);
      }
      return json(corrected);
    }
    if (path.endsWith("/travel/weekly/refresh")) {
      weekUpdated = true;
      return json({
        status: "ready",
        source: "BBC",
        fetched_at: "2026-11-19T10:00:00Z",
        items: [
          {
            title: "Updated English episode",
            url: "https://www.bbc.co.uk/learningenglish",
            published_at: "2026-11-19T09:00:00Z",
            audio_url: "https://example.com/audio.mp3",
          },
        ],
      });
    }
    if (path.endsWith("/travel/weekly"))
      return json({
        status: "ready",
        source: "BBC",
        items: [
          {
            title: weekUpdated
              ? "Updated English episode"
              : "A new English episode",
            url: "https://www.bbc.co.uk/learningenglish",
            published_at: "2026-11-18T09:00:00Z",
            audio_url: "https://example.com/audio.mp3",
          },
        ],
      });
    return json({}, 404);
  });
});
async function connect(page: Page, path: string) {
  await connectLocally(page, path);
}
test("个人能力路径与实践任务来自自定义计划，未选岗位不展示FDE", async ({ page }) => {
  const personalPlan = {
    id: "custom-1", kind: "career", title: "数据分析成长", status: "active",
    target_date: "2027-03-01", weekly_hours: 3, version: 1, profile: {}, sources: [],
    curriculum: { summary: "以真实数据检验理解", assumptions: [], skills: [{ name: "SQL分析", criterion: "能解释执行计划" }],
      stages: [{ title: "查询实践", objective: "比较查询性能", tasks: [{ title: "完成查询对照实验", minutes: 45, acceptance: "保留执行计划和对照结果" }], questions: [] }] },
    progress: { done: [] as string[], notes: {} },
  };
  await page.route("**/learning-plans", route => route.fulfill({ json: [personalPlan] }));
  await page.route("**/learning-plans/custom-1/progress", route => {
    const data = route.request().postDataJSON();
    expect(data.expected_version).toBe(personalPlan.version);
    personalPlan.progress = data;
    personalPlan.version++;
    return route.fulfill({ json: personalPlan });
  });
  await page.route("**/learning-plans?kind=career", route => route.fulfill({ json: [personalPlan] }));
  await connect(page, "/growth");
  await expect(page).toHaveURL(/\/career$/);
  await expect(page.getByRole("heading", { name: "FDE 能力成长路径" })).toHaveCount(0);
  await expect(page.getByText("数据分析成长", { exact: true }).first()).toBeVisible();
  const loop = page.getByRole("navigation", { name: "学习闭环" });
  await loop.getByRole("button", { name: /^项目实践：/ }).click();
  const task = page.getByRole("checkbox", { name: /完成查询对照实验/ });
  await expect(task).toBeVisible();
  await task.check();
  await expect(loop.getByText("1/1 项任务完成")).toBeVisible();
  await task.uncheck();
  await expect(loop.getByText("0/1 项任务完成")).toBeVisible();
});

test("招聘更新、经历排序、收藏、分析与成长路线联动", async ({ page }) => {
  await connect(page, "/recruitment");
  await expect(page.getByRole("combobox", { name: "工作城市" })).toHaveValue("北京,上海");
  await expect(page.getByRole("combobox", { name: "岗位方向" })).toHaveValue("development_ai");
  const cityRequest = page.waitForRequest(request => {
    const url = new URL(request.url());
    return url.pathname.endsWith("/recruitment/jobs") && url.searchParams.get("city") === "上海";
  });
  await page.getByRole("combobox", { name: "工作城市" }).selectOption("上海");
  const filters = new URL((await cityRequest).url()).searchParams;
  expect(filters.get("market")).toBe("domestic");
  expect(filters.get("sector")).toBe("bank");
  expect(filters.get("direction")).toBe("development_ai");
  await page.getByRole("button", { name: "更新岗位", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "金融AI工程师" }).first(),
  ).toBeVisible();
  await page.getByText("我的经历与匹配依据", { exact: true }).click();
  await page.getByLabel("我的经历与技能").fill("使用Python和SQL做过API开发");
  await page.getByRole("button", { name: "保存经历并重排" }).click();
  await page
    .getByRole("button", { name: "收藏 金融AI工程师", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "取消收藏 金融AI工程师" }),
  ).toBeVisible();
  await page.getByRole("checkbox", { name: "只看收藏" }).check();
  await page
    .getByRole("checkbox", {
      name: "同意将岗位原文与个人经历发送给模型进行分析",
    })
    .check();
  await page.getByRole("button", { name: "分析岗位与能力差距" }).click();
  await expect(
    page.getByText("金融AI开发岗位，侧重工程与检索评估"),
  ).toBeVisible();
  await page
    .getByRole("checkbox", {
      name: "同意结合所选成长计划及其资料，生成路线更新草稿",
    })
    .check();
  const applied = page.waitForRequest("**/apply-to-plan");
  await page.getByRole("button", { name: "生成成长路线更新草稿" }).click();
  expect((await applied).postDataJSON()).toMatchObject({
    plan_id: "plan-1",
    expected_plan_version: 3,
    allow_external: true,
  });
  await expect(
    page.getByRole("link", { name: "前往编辑确认" }),
  ).toHaveAttribute("href", "/career?plan=plan-1");
  await page.screenshot({
    path: "test-results/recruitment-desktop.png",
    fullPage: true,
  });
});
test("BOSS岗位原文可导入，窄屏无横向溢出", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await connect(page, "/recruitment");
  await page.getByRole("combobox", { name: "工作城市" }).selectOption("上海");
  await page.getByRole("textbox", { name: "搜索岗位" }).fill("浦发银行");
  await page.route("**/recruitment/discover?**", route => route.fulfill({ json: { status: "ready", items: [
    { title: "浦发银行 Java 开发工程师", url: "https://www.zhipin.com/job_detail/example.html", excerpt: "上海软件开发" },
    { title: "浦发银行招聘首页", url: "https://job.spdb.com.cn/", excerpt: "招聘入口" },
  ] } }));
  await page.getByRole("button", { name: "查找公开候选" }).click();
  await expect(page.getByLabel("城市、岗位、公司关键词")).toHaveValue("上海 浦发银行 (软件开发 OR 人工智能) 招聘");
  const bossLink = await page.getByRole("link", { name: "搜索 BOSS 直聘" }).getAttribute("href");
  expect(new URL(bossLink!).searchParams.get("wd")).toContain("上海 浦发银行 (软件开发 OR 人工智能)");
  await expect(page.getByText("招聘公告与来源线索 · 1 条")).toBeVisible();
  await page.getByRole("button", { name: "用此链接导入岗位" }).click();
  await expect(page.getByLabel("岗位名称", { exact: true })).toHaveValue("浦发银行 Java 开发工程师");
  await expect(page.getByLabel("工作地点")).toHaveValue("上海");
  await page.getByLabel("岗位名称", { exact: true }).fill("金融AI工程师");
  await page.getByLabel("公司名称", { exact: true }).fill("金融科技公司");
  await page
    .getByLabel("招聘原文链接")
    .fill("https://www.zhipin.com/job_detail/example.html");
  await page.getByLabel("岗位职责与技能要求").fill(content);
  const imported = page.waitForRequest(request =>
    request.method() === "POST" && new URL(request.url()).pathname.endsWith("/recruitment/jobs"),
  );
  await page.getByRole("button", { name: "保存并收藏岗位" }).click();
  expect((await imported).postDataJSON()).toMatchObject({
    url: "https://www.zhipin.com/job_detail/example.html",
    location: "上海",
  });
  await expect(
    page.getByRole("heading", { name: "金融AI工程师" }).first(),
  ).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(360);
  await page.screenshot({
    path: "test-results/recruitment-mobile.png",
    fullPage: true,
  });
});
test("旅行云端保存、AI文本校对与实时英语更新", async ({ page }) => {
  await connect(page, "/travel");
  await page.getByRole("tab", { name: "场景练习" }).click();
  await page.getByRole("button", { name: "酒店入住", exact: true }).click();
  await page.getByLabel("先写下你会怎么说").fill("I want check in.");
  await page
    .getByRole("checkbox", { name: "同意将情景与文字回答发送给模型" })
    .check();
  await page.getByRole("button", { name: "AI校对当前表达" }).click();
  await expect(
    page.getByRole("heading", { name: "Could I check in, please?" }),
  ).toBeVisible();
  const saved = page.waitForRequest("**/travel/state");
  await page.getByRole("button", { name: "保存云端进度" }).click();
  expect((await saved).postDataJSON().state.drafts["scene-hotel"]).toBe(
    "I want check in.",
  );
  await expect(page.getByRole("status")).toContainText("云端进度已保存");
  await page.getByRole("tab", { name: "英语周刊" }).click();
  await page.getByRole("button", { name: "查看历史" }).click();
  await expect(
    page.getByRole("link", { name: "A new English episode" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "更新节目音频" }).click();
  await expect(
    page.getByRole("link", { name: "Updated English episode" }),
  ).toBeVisible();
  const backfill = page.waitForRequest("**/travel/weekly/refresh?backfill=true");
  await page.getByRole("button", { name: "补齐历史节目" }).click();
  expect((await backfill).method()).toBe("POST");
  await page.screenshot({
    path: "test-results/travel-live.png",
    fullPage: true,
  });
});
test("复习队列保存真实回答并安排下次复习", async ({ page }) => {
  await connect(page, "/practice");
  await page.getByLabel("本次回忆与回答").fill("先解释，再通过实验验证。");
  await page.getByRole("button", { name: "回忆后查看参考" }).click();
  const review = page.waitForRequest("**/plan-1/review");
  await page.getByRole("button", { name: "基本想起" }).click();
  expect((await review).postDataJSON()).toMatchObject({
    answer: "先解释，再通过实验验证。",
    outcome: "good",
  });
  await expect(
    page.getByRole("heading", { name: "当前没有到期练习" }),
  ).toBeVisible();
});

test("用户补充的职责与应聘要求可生成岗位准备草稿", async ({ page }) => {
  await connect(page, "/recruitment");
  await page.getByText("使用我补充的岗位做面试准备", { exact: true }).click();
  await page.getByLabel("岗位名称（选填）").fill("银行 AI 工程师");
  await page.getByLabel("岗位职责", { exact: true }).fill("负责搭建知识问答服务");
  await page.getByLabel("应聘要求", { exact: true }).fill("熟悉 Python 和向量检索");
  await page.getByRole("link", { name: "知识点精讲", exact: true }).click();
  await expect(page.getByRole("textbox", { name: "聊天消息" })).toHaveValue(/知识点[\s\S]*银行 AI 工程师[\s\S]*负责搭建知识问答服务[\s\S]*熟悉 Python 和向量检索/);
});
