import { connectLocally } from './sessionHelper';
import { test, expect, type Page } from "@playwright/test";
const curriculum = {
  summary: "从基础到独立完成练习",
  assumptions: ["考试日期待核实"],
  skills: [{ name: "核心知识", criterion: "能够解释并应用" }],
  stages: [
    {
      title: "诊断与基础",
      objective: "掌握基础概念",
      tasks: [
        {
          title: "完成一次基础练习",
          minutes: 30,
          acceptance: "能够解释练习结果",
        },
      ],
      questions: [
        {
          question: "如何验证你的理解？",
          reference: "先解释，再通过实例验证。",
        },
      ],
    },
  ],
};
test.beforeEach(async ({ context }) => {
  let plans: any[] = [];
  const runs: Record<string, any[]> = {};
  await context.route("**/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    if (path.endsWith('/auth/login') || path.endsWith('/auth/register')) return route.fulfill({ json: { token: 'account-test-token' } });
    const method = request.method();
    const json = (data: unknown, status = 200) =>
      route.fulfill({ json: data, status });
    if (path.endsWith("/travel/state"))
      return json({ version: 0, state: null });
    if (path.endsWith("/travel/expressions")) return json([]);
    if (path.endsWith("/travel/weekly"))
      return json({ status: "unavailable", items: [], source: "BBC" });
    if (path.endsWith("/me"))
      return json({
        id: "mission-user",
        display_name: "成长者",
        workspaces: [
          { id: "mission-space", name: "个人成长空间", role: "owner" },
        ],
      });
    if (path.endsWith("/context"))
      return json({ id: "mission-space", name: "个人成长空间", role: "owner" });
    if (path.endsWith("/learning-plans")) {
      if (method === "GET")
        return json(
          plans.filter(
            (p) =>
              !url.searchParams.get("kind") ||
              p.kind === url.searchParams.get("kind"),
          ),
        );
      const data = request.postDataJSON();
      const plan = {
        ...data,
        id: `plan-${plans.length + 1}`,
        version: 1,
        status: "draft",
        profile: {
          goal: "",
          baseline: "",
          requirements: "",
          preferences: "",
          wizard_step: 0,
          ...data.profile,
        },
        progress: {},
        curriculum: null,
        sources: [],
      };
      plans.push(plan);
      return json(plan, 201);
    }
    if (path.endsWith("/learning-plans/study-library")) return json([{
      id: "tip-1", title: "阅读主题句", module: "阅读",
      versions: [{ plan: "日语 N2", version: 1, content: "主题句概括段落含义。", sources: [] }],
    }]);
    const match = path.match(/\/learning-plans\/(plan-\d+)(.*)/);
    if (match) {
      const plan = plans.find((p) => p.id === match[1]);
      const tail = match[2];
      if (!plan) return json({}, 404);
      if (!tail && method === "GET") return json(plan);
      if (!tail && method === "PUT") {
        Object.assign(plan, request.postDataJSON(), {
          version: plan.version + 1,
          status: "draft",
        });
        return json(plan);
      }
      if (tail === "/sources" && method === "POST") {
        plan.sources.push({
          id: "source-1",
          filename: "培养计划.md",
          text: "Java 与 SQL 培养计划：先理解，再实践。",
        });
        plan.version++;
        return json(plan);
      }
      if (tail === "/generate") {
        const input = request.postDataJSON();
        if (input.exam_deep) {
          expect(input.allow_external).toBe(true);
          expect(input.instruction).toContain(`「${plan.title}」考试`);
          const result = { ...curriculum, stages: [{ ...curriculum.stages[0], questions: [{
            knowledge_point: "助词辨析", question: "助词怎么用？", reference: "用上下文判断。",
            module: input.chapter, section: input.sections[0], study_material: "助词提示词语之间的关系。",
          }] }] };
          const run = { id: "chapter-new", status: "ready", plan_version: plan.version, append_count: 4, result };
          runs[plan.id] = [run];
          return json(run, 202);
        }
        runs[plan.id] = [
          {
            id: "generated-1",
            status: "ready",
            model: "test-model",
            plan_version: plan.version,
            result: curriculum,
            error_message: null,
          },
        ];
        return json(runs[plan.id][0], 202);
      }
      if (tail === "/runs") return json(runs[plan.id] || []);
      if (tail === "/stages/0/confirm" && method === "POST") {
        plan.curriculum.stages[0].questions.push(...request.postDataJSON().curriculum.stages[0].questions);
        plan.version++;
        return json(plan);
      }
      if (tail === "/web-source" && method === "POST") {
        const { url } = request.postDataJSON();
        plan.sources.push({ id: "web-source", filename: "公众号考点.md", text: `# 考点解析\n原始链接：${url}` });
        plan.version++;
        return json(plan);
      }
      if (tail === "/sources/web-source/download") return route.fulfill({
        contentType: "text/markdown; charset=utf-8",
        body: "# 考点解析\n\n先找主题句，再验证整段主旨。",
      });
      if (tail === "/web-snapshot" && method === "POST") {
        expect(request.postData()).toContain("浏览器剪藏测试正文");
        plan.sources.push({ id: "clipped", filename: "已剪藏.md", text: "浏览器剪藏测试正文" });
        plan.version++;
        return json(plan);
      }
      if (tail === "/chapter-outline") return json([
        { name: "第一章 阅读", source: "教材.md" },
        { name: "第二章 语法", source: "教材.md", topics: ["2.1 助词"] },
        { name: "第三章 听力", source: "教材.md" },
      ]);
      if (tail === "/exam-resources") return json({ status: "ready", items: [{
        title: "考试机构发布的样题", url: "https://example.com/exam", excerpt: "阅读理解需要识别段落主旨。",
      }] });
      if (tail === "/exam" || tail.startsWith("/exam/")) {
        if (method === "POST" && tail === "/exam") {
          plan.attempt = {
            id: "mock-exam", mode: "mock",
            deadline: new Date(Date.now() + 300_000).toISOString(),
            items: [{ module: "阅读", question: "如何定位主旨？", options: ["找主题句", "只看单词"] }],
            answers: {},
          };
        } else if (method === "PUT") {
          const { item, option } = request.postDataJSON();
          plan.attempt.answers[item] = option;
        } else if (tail.endsWith("/submit")) {
          plan.attempt.result = [{ ...plan.attempt.items[0], correct: 0, selected: 0, passed: true }];
        }
        return json({ attempt: plan.attempt || null, server_now: new Date().toISOString(), history: [] });
      }
      if (tail === "/confirm") {
        plan.curriculum = request.postDataJSON().curriculum;
        if (plan.kind === "exam") {
          for (const question of plan.curriculum.stages[0].questions) question.module = "阅读";
        }
        if (plan.title === "日语 N2") {
          plan.curriculum.stages[0].questions[0].source_quotes = [{
            filename: "阅读练习资料.docx", quote: "阅读段落时先识别主题句，再用上下文核对作者观点。".repeat(12),
          }];
        }
        plan.status = "active";
        plan.version++;
        return json(plan);
      }
      if (tail === "/progress") {
        const body = request.postDataJSON();
        plan.progress = {
          done: body.done,
          notes: body.notes,
          ratings: body.ratings,
        };
        plan.version++;
        return json(plan);
      }
    }
    if (path.endsWith("/chat-conversations"))
      return json([
        { id: "conversation-1", title: "如何学习 SQL？", status: "ready" },
      ]);
    if (path.endsWith("/chat-conversations/conversation-1"))
      return json({
        history: [
          { role: "user", content: "如何学习 SQL？" },
          { role: "assistant", content: "先了解 SELECT。" },
        ],
        question: "再举一个例子",
        mode: "agent",
        run: {
          id: "past-run",
          status: "ready",
          model: "test",
          result: {
            content: "用查询练习验证理解。",
            truncated: false,
            steps: [],
          },
        },
      });
    if (path.endsWith("/ai/chat"))
      return json(
        {
          id: "chat-ready",
          status: "ready",
          model: "test",
          result: {
            content: "根据你的计划继续学习。",
            truncated: false,
            steps: [{ name: "read_my_learning_plans", status: "completed" }],
          },
        },
        202,
      );
    return json({ error: { message: "No prototype backend" } }, 404);
  });
});
async function connect(page: Page, path: string) {
  await connectLocally(page, path);
}
async function guide(page: Page, kind: "career" | "exam", title: string) {
  await connect(page, `/${kind}`);
  await page
    .getByLabel(
      kind === "career" ? "目标岗位 / 培养方向" : "考试名称 / 学习目标",
    )
    .fill(title);
  await page
    .getByLabel("你希望最终能做到什么？")
    .fill("能够独立理解知识、完成实践与复盘。");
  await page.getByRole("button", { name: "下一步：了解起点" }).click();
  await page.getByLabel("目前的知识与经验").fill("已经有基础，希望系统训练。");
  await page.getByLabel("偏好的学习方式与限制").fill("每周学习，以实践为主。");
  await page.getByRole("button", { name: "保存并继续" }).click();
}
test("自定义岗位可逐步引导、导入资料、生成确认并保存训练进度", async ({
  page,
}) => {
  await guide(page, "career", "Java 后端工程师");
  await page
    .getByLabel("补充要求 / 粘贴已有计划")
    .fill("训练 API、SQL 和可靠性。");
  await page.getByLabel("上传计划资料").setInputFiles({
    name: "培养计划.md",
    mimeType: "text/markdown",
    buffer: Buffer.from("Java 与 SQL 培养计划"),
  });
  await expect(page.getByText("培养计划.md", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "保存并继续" }).click();
  await expect(
    page.getByRole("button", { name: "生成个性化学习计划" }),
  ).toBeDisabled();
  await page
    .getByRole("checkbox", { name: "同意将上述内容发送给模型服务" })
    .check();
  const generation = page.waitForRequest("**/generate");
  await page.getByRole("button", { name: "生成个性化学习计划" }).click();
  expect((await generation).postDataJSON()).toMatchObject({
    allow_external: true,
  });
  await page.getByLabel("能力名称 1").fill("Java 工程能力");
  const addQuestion = page.getByRole("button", { name: /增加练习题/ });
  await addQuestion.click();
  const emptyQuestion = page.getByText("第 2 题 · 未填写题目", { exact: true });
  await emptyQuestion.click();
  const questionInput = page.locator("details").filter({ has: page.locator("summary", { hasText: /^第 2 题/ }) }).locator("textarea").first();
  await questionInput.fill("仅填题干");
  await expect(page.getByRole("button", { name: "确认并开始学习" })).toBeDisabled();
  await questionInput.fill("");
  const confirmation = page.waitForRequest("**/confirm");
  await page.getByRole("button", { name: "确认并开始学习" }).click();
  expect((await confirmation).postDataJSON().curriculum.stages[0].questions).toHaveLength(1);
  await expect(page.getByText("已确认 · 学习中")).toBeVisible();
  await expect(page.getByRole("navigation", { name: "学习闭环" })).toHaveCount(1);
  await expect(page.locator(".loop-overview-map")).toHaveCount(0);
  const nav = page.getByRole("navigation", { name: "学习闭环" });
  await nav.getByRole("button", { name: /^项目实践：/ }).click();
  await expect(page.locator("#loop-overview-section")).toBeHidden();
  await expect(page.locator("#exam-knowledge")).toBeHidden();
  await page.getByRole("checkbox", { name: /完成一次基础练习/ }).check();
  await expect(nav.getByText("1/1 项任务完成")).toBeVisible();
  await page.getByLabel("自评 Java 工程能力").selectOption("2");
  await nav.getByRole("button", { name: /^实践演练：/ }).click();
  await page.getByRole("button", { name: /答题 · 独立练习/ }).click();
  await page.getByLabel("练习回答 1").fill("通过可重复实验验证理解。");
  await page.getByRole("button", { name: "保存练习与学习记录" }).click();
  await page.screenshot({
    path: "test-results/guided-career-desktop.png",
    fullPage: true,
  });
  await page
    .getByRole("navigation", { name: "主导航" })
    .getByRole("link", { name: "成长实践台", exact: true })
    .click();
  await page.getByRole("region", { name: "模块进度" }).getByRole("link", { name: /岗位成长.*Java 后端工程师/ }).click();
  await expect(page.getByText("已完成 1 / 1 项")).toBeVisible();
  await nav.getByRole("button", { name: /^实践演练：/ }).click();
  await page.getByRole("button", { name: /答题 · 独立练习/ }).click();
  await expect(page.getByLabel("练习回答 1")).toHaveValue(
    "通过可重复实验验证理解。",
  );
  await page.getByText("阶段复测与历次结果", { exact: true }).click();
  await expect(page.getByText(/^参考答案：先解释/)).toHaveCount(0);
  await page.getByRole("button", { name: "交卷并核对答案" }).click();
  await expect(page.getByText(/^参考答案：先解释/)).toBeVisible();
  const assessmentSaved = page.waitForResponse(response =>
    response.url().endsWith("/progress") && response.request().method() === "PUT",
  );
  await page.getByRole("button", { name: "保存复测结果" }).click();
  expect((await assessmentSaved).request().postDataJSON().notes["assessment-latest-0"])
    .toContain("待补强");
  await page.getByText("阶段复测与历次结果", { exact: true }).click();
  await expect(page.getByText(/待补强：.*如何验证你的理解/)).toBeVisible();
});
test("考试不限软考，支持无模型的手工计划和多份计划", async ({ page }) => {
  await guide(page, "exam", "日语 N2");
  await page.getByRole("button", { name: "保存并继续" }).click();
  await page.getByRole("button", { name: "手工整理计划" }).click();
  await page.getByLabel("能力名称 1").fill("日语阅读");
  await page.getByLabel("能力标准 1").fill("能理解中等难度文章");
  await page.getByLabel("阶段名称 1").fill("词汇与阅读");
  await page.getByLabel("阶段目标 1").fill("建立词汇和阅读基础");
  await page.getByLabel("任务 1-1", { exact: true }).fill("阅读一篇文章");
  await page.getByLabel("验收标准", { exact: true }).fill("能复述文章要点");
  await page.getByRole("button", { name: /增加练习题/ }).click();
  await page.getByText("第 1 题 · 未填写题目", { exact: true }).click();
  await page.getByLabel("题目", { exact: true }).fill("如何定位文章主旨？");
  await page.getByLabel("参考答案", { exact: true }).fill("先看主题句。");
  await page.getByLabel("学习讲解", { exact: true }).fill("先找段落的主题句，再用上下文验证。".repeat(30));
  await page.getByRole("button", { name: /增加练习题/ }).click();
  await page.getByText("第 2 题 · 未填写题目", { exact: true }).click();
  await page.getByLabel("题目", { exact: true }).last().fill("如何验证主题句？");
  await page.getByLabel("参考答案", { exact: true }).last().fill("用上下文核对。");
  await page.getByRole("button", { name: "确认并开始学习" }).click();
  await expect(page.getByRole("heading", { name: "日语 N2", exact: true })).toBeVisible();
  const navigation = page.getByRole("navigation", { name: "学习闭环" });
  await navigation.getByRole("button", { name: /^知识点：/ }).click();
  await expect(page.getByRole("heading", { name: "先学知识点" })).toBeVisible();
  const stageMap = page.getByRole("navigation", { name: /知识脑图/ });
  await expect(stageMap.getByRole("link", { name: "如何定位文章主旨？" })).toHaveAttribute("href", "#chapter-point-0-0");
  await expect(page.getByRole("button", { name: "查看已有知识点" })).toBeEnabled();
  await expect(page.getByRole("combobox", { name: "章节" })).toHaveValue("阅读");
  let duplicateRequests = 0;
  await page.route("**/learning-plans/*/generate", route => {
    duplicateRequests++;
    return route.fallback();
  });
  await page.getByRole("button", { name: "查看已有知识点" }).click();
  await expect(page.locator("#chapter-point-0-0")).toBeInViewport();
  expect(duplicateRequests).toBe(0);
  await stageMap.getByRole("listitem").filter({ hasText: "如何定位文章主旨？" }).getByRole("button", { name: "记忆卡" }).click();
  const inlineCard = page.getByRole("region", { name: "知识点记忆卡" });
  await expect(inlineCard).toBeVisible();
  await inlineCard.getByRole("button", { name: "翻卡查看答案" }).click();
  const memoryAnswer = inlineCard.getByRole("region", { name: "记忆卡答案" });
  await expect(memoryAnswer).toContainText("先找段落的主题句");
  await expect(page.getByLabel("练习回答 1")).toBeHidden();
  await page.setViewportSize({ width: 390, height: 900 });
  await expect.poll(() => inlineCard.evaluate(element => element.scrollWidth - element.clientWidth)).toBe(0);
  await page.setViewportSize({ width: 1280, height: 900 });
  await navigation.getByRole("button", { name: /^练习：/ }).click();
  await expect(page.getByLabel("练习回答 1")).toBeVisible();
  await expect(inlineCard).toBeHidden();
  await page.getByText("阶段复测与历次结果", { exact: true }).click();
  await expect(page.getByLabel("复测第1题回答")).toHaveCount(0);
  await page.clock.install();
  await page.getByRole("combobox", { name: "限时", exact: true }).selectOption("5");
  await page.getByRole("button", { name: "开始限时复测" }).click();
  await expect(page.getByLabel("复测第1题回答")).toBeEnabled();
  await page.clock.fastForward(300_001);
  await expect(page.getByText("时间到，已交卷。", { exact: false })).toBeVisible();
  await expect(page.getByLabel("复测第1题回答")).toBeDisabled();
  await expect(page.getByText("参考答案：先看主题句。")).toBeVisible();
  await navigation.getByRole("button", { name: /^模拟：/ }).click();
  await page.getByText("跨阶段诊断与模拟考试", { exact: true }).click();
  await page.getByRole("button", { name: "开始模拟考试", exact: true }).click();
  await page.getByRole("radio", { name: "找主题句" }).click();
  await expect(page.getByRole("radio", { name: "找主题句" })).toBeChecked();
  await page.getByRole("button", { name: "提交试卷", exact: true }).click();
  await expect(page.getByText("参考答案：找主题句")).toBeVisible();
  await navigation.getByRole("button", { name: /^知识点：/ }).click();
  await inlineCard.getByRole("button", { name: "返回讲解" }).click();
  await page.locator("#chapter-point-0-0").getByRole("button", { name: "翻看记忆卡" }).click();
  await expect(inlineCard).toBeVisible();
  await navigation.getByRole("button", { name: /^资料库：/ }).click();
  const library = page.locator("#exam-learning-library");
  const tools = library.locator(".exam-library-tools");
  await expect(tools.locator(":scope > details")).toHaveCount(4);
  await expect(tools.locator(":scope > details[open]")).toHaveCount(0);
  await page.getByText("联网找资料 · 初始化备考知识库", { exact: true }).click();
  await page.getByRole("button", { name: "搜索备考资料" }).click();
  await page.getByRole("checkbox", { name: "考试机构发布的样题" }).check();
  await page.getByRole("button", { name: "导入选中摘要" }).click();
  await expect(page.getByText(/已导入资料/)).toBeVisible();
  await navigation.getByRole("button", { name: /^知识点：/ }).click();
  await expect(page.getByRole("button", { name: "查看已有知识点" })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "章节" })).toHaveValue("第一章 阅读");
  await page.getByRole("button", { name: "下一章", exact: true }).click();
  await expect(page.getByText("第二章 语法 尚未收录知识点。", { exact: false })).toBeVisible();
  await expect(page.getByRole("button", { name: "AI 生成知识点" })).toBeVisible();
  await page.getByText(/^小节：/).click();
  await page.getByRole("checkbox", { name: /2.1 助词/ }).check();
  await expect(page.getByText(/^小节：已选 1 个/)).toBeVisible();
  await page.route("**/runs?*", route => route.fulfill({ json: [{
    id: "saved-chapter", status: "ready", chapter: "第二章 语法", sections: ["2.1 助词"],
    plan_version: 0, append_count: 4, result: curriculum,
  }] }));
  await page.getByRole("button", { name: "查询已有结果" }).click();
  const results = page.getByRole("region", { name: "本章已有结果" });
  await results.getByRole("searchbox").fill("助词");
  await results.getByRole("button", { name: "历史结果 · 查看" }).click();
  await expect(page.getByText("2.1 助词 · 历史结果", { exact: true })).toBeVisible();
  await page.unroute("**/runs?*");
  await expect(page.getByText("同意外发", { exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "AI 生成知识点" }).click();
  await page.getByRole("button", { name: "确认收录知识点" }).click();
  await expect(page.getByRole("combobox", { name: "章节" }).locator("option:checked")).toContainText("1 知识点");
  await page.getByRole("button", { name: "下一章" }).click();
  await expect(page.getByText("第三章 听力 尚未收录知识点。", { exact: false })).toBeVisible();
  await page.getByLabel(/仅用资料学习/).check();
  await expect(page.getByRole("heading", { name: "先学知识点" })).toHaveCount(0);
  await expect(library.getByText("备考资料库", { exact: true })).toBeVisible();
  await expect(library.getByLabel("上传计划资料")).toBeHidden();
  await library.getByRole("searchbox", { name: "搜索资料" }).fill("不存在的教材");
  await expect(library.getByText("没有匹配的资料。")).toBeVisible();
  await library.getByRole("searchbox", { name: "搜索资料" }).fill("");
  const desktop = page.viewportSize();
  if (desktop) {
    await page.setViewportSize({ width: 390, height: desktop.height });
    await expect.poll(() => tools.evaluate(element => element.scrollWidth - element.clientWidth)).toBe(0);
    await page.setViewportSize(desktop);
  }
  await library.getByText("跨计划查知识点", { exact: true }).click();
  await expect(library.getByText("阅读主题句 · 1 份讲解")).toBeVisible();
  await expect(page.getByText("我的知识库 · 跨计划", { exact: true })).toHaveCount(0);
  await expect(library.getByLabel("网页链接", { exact: true })).toBeHidden();
  await library.getByText("导入网页与剪藏", { exact: true }).click();
  await page.getByRole("textbox", { name: "网页链接" }).fill("https://mp.weixin.qq.com/s/example");
  await page.getByRole("button", { name: "导入网页为 Markdown" }).click();
  await expect(page.getByText("公众号考点.md", { exact: false })).toBeVisible();
  await page.getByText("公众号考点.md", { exact: false }).click();
  await page.getByRole("button", { name: "打开 Markdown", exact: true }).click();
  await expect(page.getByRole("heading", { name: "考点解析", exact: true })).toBeVisible();
  await page.evaluate(() => Object.defineProperty(navigator, "clipboard", { configurable: true, value: {
    readText: async () => JSON.stringify({
      type: "praxis-wechat-article", url: "https://mp.weixin.qq.com/s/example",
      html: '<section id="js_content">浏览器剪藏测试正文</section>',
    }),
  } }));
  await page.getByRole("button", { name: "导入浏览器剪藏" }).click();
  await expect(page.getByText("已剪藏.md", { exact: false })).toBeVisible();
  await expect(page.getByRole("button", { name: "阶段题库", exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "限时模拟", exact: true })).toHaveCount(0);
  await page.getByLabel(/仅用资料学习/).uncheck();
  await navigation.getByRole("button", { name: /^练习：/ }).click();
  await expect(page.getByRole("region", { name: "本阶段知识点和练习" })).toBeVisible();
  await navigation.getByRole("button", { name: /^模拟：/ }).click();
  await page.getByText("跨阶段诊断与模拟考试", { exact: true }).click();
  await expect(page.getByRole("button", { name: "开始模拟考试", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "创建新计划" }).click();
  await page.getByLabel("考试名称 / 学习目标").fill("注册会计师");
  await page.getByRole("button", { name: "下一步：了解起点" }).click();
  await expect(page.getByRole("button", { name: "日语 N2", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "注册会计师", exact: true })).toBeVisible();
  await page.screenshot({
    path: "test-results/guided-exam-desktop.png",
    fullPage: true,
  });
});
test("本地 Markdown 可预览、编辑下载并将选中文字带入笔记和问答", async ({ page }) => {
  let savedCopy = "";
  await page.route("**/documents", async route => {
    if (route.request().method() !== "POST") return route.fallback();
    savedCopy = route.request().postData() ?? "";
    await route.fulfill({ json: { id: "markdown-copy" } });
  });
  const select = async () => {
    const passage = page.locator(".markdown-reader-body").getByText("共享锁可以并行读取。", { exact: true });
    await passage.evaluate(element => {
      window.getSelection()?.selectAllChildren(element);
      element.dispatchEvent(new MouseEvent("mouseup", { bubbles: true }));
    });
  };
  const open = async () => {
    await page.getByLabel("打开已下载的 Markdown").setInputFiles({
      name: "复习.md", mimeType: "text/markdown",
      buffer: Buffer.from("# 数据库\n\n共享锁可以并行读取。\n\n|概念|用途|\n|---|---|\n|锁|控制并发|\n\n" + "复习资料正文。\n\n".repeat(85)),
    });
    await page.getByRole("button", { name: "打开 Markdown", exact: true }).click();
    await expect(page.getByRole("heading", { name: "数据库", exact: true })).toBeVisible();
    await expect(page.getByRole("columnheader", { name: "概念" })).toBeVisible();
  };
  await connect(page, "/knowledge");
  await open();
  const reader = page.locator(".markdown-reader-body");
  await expect(page.getByRole("button", { name: "就此资料提问" })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "聊天消息" })).toBeHidden();
  expect(await reader.evaluate(element => {
    const before = window.scrollY;
    element.scrollTop = 100;
    const result = element.scrollTop > 0 && window.scrollY === before;
    element.scrollTop = 0;
    return result;
  })).toBe(true);
  await page.getByRole("button", { name: "编辑文档" }).click();
  await page.getByLabel("Markdown 源文").fill("# 修订标题");
  await page.getByRole("button", { name: "预览文档" }).click();
  await expect(page.getByRole("heading", { name: "修订标题" })).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "下载修订稿" }).click();
  expect((await download).suggestedFilename()).toBe("复习-修订.md");
  await page.getByRole("button", { name: "另存为新资料" }).click();
  await expect(page.getByText("已保存为新资料，原件仍可查看。")).toBeVisible();
  expect(savedCopy).toContain("修订标题");
  await open();
  await select();
  await page.route("**/notes", route => route.fulfill({ status: 201, json: { id: "reading-note" } }));
  await page.getByRole("button", { name: "将选中文字加入笔记" }).click();
  const note = page.getByRole("dialog", { name: "阅读笔记" });
  await expect(note.getByLabel("笔记正文")).toHaveValue(/共享锁可以并行读取/);
  const sentNote = page.waitForRequest("**/notes");
  await note.getByRole("button", { name: "保存笔记" }).click();
  expect((await sentNote).postDataJSON()).toMatchObject({ kind: "笔记", title: "复习.md", content: expect.stringContaining("共享锁可以并行读取") });
  await expect(page.getByRole("status").filter({ hasText: "已保存到" })).toContainText("笔记与提问");
  await expect(page).toHaveURL(/\/knowledge$/);
  await note.getByRole("button", { name: "收起笔记" }).click();
  await select();
  await page.getByRole("button", { name: "用选中文字提问" }).click();
  const drawer = page.getByRole("dialog", { name: "智能问答" });
  await expect(drawer.getByRole("textbox", { name: "聊天消息" })).toHaveValue(/共享锁可以并行读取/);
  await expect(drawer.getByText("模式与高级设置", { exact: false })).toHaveCount(0);
  const submitted = page.waitForRequest(request => request.method() === "POST" && request.url().endsWith("/ai/chat"));
  await drawer.getByRole("button", { name: "发送消息", exact: true }).click();
  expect((await submitted).postDataJSON().messages.at(-1).content).toContain("仍用可靠的通用知识完成解释");
  await expect(page).toHaveURL(/\/knowledge$/);
  await expect(page.getByRole("heading", { name: "数据库", exact: true })).toBeVisible();
});
test("Markdown 题卡按章节跳转并逐题翻阅", async ({ page }) => {
  await connect(page, "/knowledge");
  await page.getByLabel("打开已下载的 Markdown").setInputFiles({
    name: "试题.md", mimeType: "text/markdown",
    buffer: Buffer.from("# 第一章 数据库\n\n第1题 共享锁题干\n\n### 答案解析\n\n选择 A\n\n2. 排他锁题干\n\n## 第二章 网络\n\n（1）TCP 题干"),
  });
  await page.getByRole("button", { name: "打开 Markdown", exact: true }).click();
  await page.getByRole("button", { name: "章节与题卡" }).click();
  await page.getByRole("button", { name: "下一张" }).click();
  await expect(page.getByText("选择 A", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "记忆卡", exact: true }).click();
  await expect(page.getByText("选择 A", { exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "翻卡看答案" }).click();
  await expect(page.getByText("选择 A", { exact: true })).toBeVisible();
  await expect(page.getByText("排他锁题干", { exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "下一张" }).click();
  await expect(page.getByText("排他锁题干", { exact: true })).toBeVisible();
  await page.getByLabel("跳转章节或题卡").selectOption({ label: "5. 第二章 网络 · 第 1 题" });
  await expect(page.getByText("（1）TCP 题干")).toBeVisible();
  await page.getByRole("searchbox", { name: "搜索本文考点" }).fill("选择 A");
  await expect(page.getByText("找到 1 张，可在目录中跳转")).toBeVisible();
  await page.getByLabel("跳转章节或题卡").selectOption({ label: "2. 第一章 数据库 · 第 1 题" });
  await page.getByRole("button", { name: "翻卡看答案" }).click();
  await expect(page.getByText("选择 A", { exact: true })).toBeVisible();
});
test("全站问答恢复服务端历史并保留本机收藏", async ({ page }) => {
  await connect(page, "/exam");
  await page.getByRole("button", { name: "智能问答", exact: true }).click();
  const drawer = page.getByRole("dialog", { name: "智能问答" });
  await drawer.getByRole("button", { name: "历史对话", exact: true }).click();
  await drawer.locator("summary").filter({ hasText: "通用问答" }).click();
  await drawer.getByRole("button", { name: "收藏 如何学习 SQL？", exact: true }).click();
  await connect(page, "/knowledge");
  await page.getByRole("button", { name: "智能问答", exact: true }).click();
  await drawer.getByRole("button", { name: "历史对话", exact: true }).click();
  await drawer.getByRole("button", { name: "只看收藏", exact: true }).click();
  await drawer.locator("summary").filter({ hasText: "通用问答" }).click();
  await drawer.getByRole("button", { name: "如何学习 SQL？", exact: true }).click();
  await expect(drawer.getByRole("log")).toContainText("先了解 SELECT。");
  await expect(drawer.getByText(/模式与高级设置/)).toHaveCount(0);
  await drawer.getByRole("textbox", { name: "聊天消息" }).fill("再举一个例子");
  await expect(drawer.getByRole("checkbox")).toHaveCount(0);
  const sent = page.waitForRequest("**/ai/chat");
  await drawer.getByRole("button", { name: "发送消息" }).click();
  expect((await sent).postDataJSON()).toMatchObject({ allow_external: true, mode: "direct", conversation_id: "conversation-1" });
});

test("问答可编辑并分别归入知识库或学习计划", async ({ page }) => {
  const plan = { id: "archive-plan", kind: "career", title: "SQL 实践", status: "active", version: 4, sources: [] };
  await page.route("**/learning-plans", route => route.fulfill({ json: [plan] }));
  await page.route("**/documents", route => route.fulfill({ json: { document: { id: "note" } } }));
  await page.route("**/learning-plans/archive-plan/sources", route => route.fulfill({ json: plan }));
  await connect(page, "/assistant");
  await page.getByRole("button", { name: "历史对话", exact: true }).click();
  await page.locator(".system-chat-history-group > summary").click();
  await page.getByRole("button", { name: "如何学习 SQL？", exact: true }).click();
  const archive = page.getByRole("button", { name: "归纳到知识库" }).first();
  await archive.click();
  const dialog = page.getByRole("dialog", { name: "归纳到知识库" });
  await dialog.getByLabel("笔记正文（Markdown）").fill("## 我的归纳\n先学习查询。");
  const global = page.waitForRequest(request => request.url().endsWith("/documents") && request.method() === "POST");
  await dialog.getByRole("button", { name: "保存笔记" }).click();
  expect((await global).postData()).toContain("## 我的归纳");
  await expect(dialog.getByRole("status")).toHaveText("已保存到知识库。");
  await dialog.getByRole("button", { name: "完成" }).click();

  await archive.click();
  await dialog.getByLabel("保存范围").selectOption("archive-plan");
  const planUpload = page.waitForRequest("**/learning-plans/archive-plan/sources");
  await dialog.getByRole("button", { name: "保存笔记" }).click();
  expect((await planUpload).postData()).toContain('name="publish_to_library"');
  await expect(dialog.getByRole("status")).toHaveText("已保存到知识库与「SQL 实践」。");
});

test("智能问答恢复历史并以 Agent 模式连续追问", async ({ page }) => {
  await connect(page, "/assistant");
  await page.getByRole("button", { name: "历史对话", exact: true }).click();
  await page.locator(".system-chat-history-group > summary").click();
  await page.getByRole("button", { name: "如何学习 SQL？", exact: true }).click();
  await expect(page.getByRole("log")).toContainText("先了解 SELECT。");
  await page
    .getByRole("textbox", { name: "聊天消息" })
    .fill("结合我的计划再解释一下");
  const sent = page.waitForRequest("**/ai/chat");
  await page.getByRole("textbox", { name: "聊天消息" }).press("Enter");
  const body = (await sent).postDataJSON();
  expect(body).toMatchObject({
    mode: "agent",
    conversation_id: "conversation-1",
  });
  expect(body.messages).toHaveLength(5);
  await expect(page.getByRole("log")).toContainText("根据你的计划继续学习。");
  await page.screenshot({
    path: "test-results/assistant-desktop.png",
    fullPage: true,
  });
});
test("英语学习支持朗读降级、词汇回忆与阅读参考", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, "speechSynthesis", {
      configurable: true,
      value: { cancel() {}, speak() {} },
    });
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: {
        getUserMedia: async () => {
          throw new Error("denied");
        },
      },
    });
  });
  await connect(page, "/travel");
  await page.getByRole("tab", { name: "场景练习" }).click();
  await page.getByRole("button", { name: "酒店入住", exact: true }).click();
  await page.getByRole("button", { name: "听场景提问" }).click();
  await page.getByRole("button", { name: "查看原文与含义" }).click();
  await expect(
    page.getByText("Good evening. Do you have a reservation?", { exact: true }),
  ).toBeVisible();
  await page.getByLabel("先写下你会怎么说").fill("I want check in.");
  await page.getByRole("button", { name: "查看表达建议" }).click();
  await expect(page.getByText("固定表达参考 · 非 AI 纠音")).toBeVisible();
  await page.getByRole("button", { name: "录音并回听" }).click();
  await expect(page.getByRole("status")).toContainText(/麦克风|不支持本地录音/);
  await page.getByRole("tab", { name: "记忆卡" }).click();
  await page.locator("#english-word-card").getByRole("button", { name: "回忆后翻面" }).click();
  await expect(page.getByText("预订", { exact: true })).toBeVisible();
  await page.locator("#english-word-card").getByRole("button", { name: "我能想起来" }).click();
  await expect(page.getByText("1 / 70 已自评掌握")).toBeVisible();
  await page.getByRole("combobox", { name: "场景", exact: true }).selectOption("机场");
  await page.getByText(/浏览词汇与例句/).click();
  await expect(page.getByText("Does this bag count as a carry-on?")).toBeVisible();
  await page.getByText("添加个人词汇卡", { exact: true }).click();
  await page.getByLabel("单词或短语", { exact: true }).fill("power adapter");
  await page.getByLabel("中文释义", { exact: true }).fill("电源适配器");
  await page.getByLabel("英文例句", { exact: true }).fill("Could I borrow a power adapter?");
  await page.getByRole("button", { name: "加入词库" }).click();
  await expect(page.getByText("已保存到本机词库。")).toBeVisible();
  await connect(page, "/travel");
  await page.getByRole("tab", { name: "记忆卡" }).click();
  await page.getByLabel("只看个人词汇").check();
  await page.getByLabel("搜索词汇").fill("适配器");
  await page.getByText(/浏览词汇与例句/).click();
  await expect(page.getByText("Could I borrow a power adapter?")).toBeVisible();
  await page.getByRole("tab", { name: "影视听力" }).click();
  await expect(page.getByText(/Wait\. Why is everyone/)).toHaveCount(0);
  await page.getByRole("radio", { name: "7 分钟" }).check();
  await expect(page.getByText("回答正确。")).toBeVisible();
  await page.getByRole("button", { name: "查看台词并逐句跟读" }).click();
  await expect(page.getByText(/Wait\. Why is everyone/)).toBeVisible();
  await page.getByRole("tab", { name: "英语周刊" }).click();
  await expect(
    page.getByText("实时内容与本地练习", { exact: false }),
  ).toBeVisible();
  await page.getByLabel("周刊主题").selectOption("work");
  await expect(
    page.getByRole("heading", { name: "这一周，把想法说清楚。" }),
  ).toBeVisible();
  await page
    .getByLabel("我的阅读理解")
    .fill("Check-in at 3 p.m. Bring a passport.");
  await page.getByRole("button", { name: "对照参考答案" }).click();
  await expect(
    page.getByText("下午 3 点开始入住", { exact: false }),
  ).toBeVisible();
  await page.screenshot({
    path: "test-results/mission-travel-desktop.png",
    fullPage: true,
  });
});

test("成长总览和任意岗位考试引导在窄屏正常导航", async ({ page }) => {
  await connect(page, "/missions");
  await page.screenshot({
    path: "test-results/mission-hub-desktop.png",
    fullPage: true,
  });
  await page.setViewportSize({ width: 360, height: 800 });
  for (const [label, heading] of [
    ["岗位成长", "岗位成长"],
    ["考试备战", "考试备战"],
    ["英语学习", "英语学习 · 场景与表达"],
  ]) {
    await page.getByRole("button", { name: "展开菜单" }).click();
    await page
      .getByRole("navigation", { name: "主导航" })
      .getByRole("link", { name: label, exact: true })
      .click();
    await expect(
      page.getByRole("heading", { name: heading, exact: true }),
    ).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(360);
  }
  await page.screenshot({
    path: "test-results/mission-travel-mobile.png",
    fullPage: true,
  });
});
test("本机录音可回放且切换页签会释放麦克风", async ({ page }) => {
  await page.addInitScript(() => {
    const state = window as any;
    state.tracksStopped = 0;
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: {
        getUserMedia: async () => ({
          getTracks: () => [
            {
              stop: () => {
                state.tracksStopped++;
              },
            },
          ],
        }),
      },
    });
    class Recorder {
      state = "inactive";
      mimeType = "audio/webm";
      ondataavailable: ((event: any) => void) | null = null;
      onstop: (() => void) | null = null;
      start() {
        this.state = "recording";
      }
      stop() {
        this.state = "inactive";
        this.ondataavailable?.({ data: new Blob(["mock audio"]) });
        this.onstop?.();
      }
    }
    Object.defineProperty(window, "MediaRecorder", {
      configurable: true,
      value: Recorder,
    });
  });
  await connect(page, "/travel");
  await page.getByRole("tab", { name: "场景练习" }).click();
  await page.getByRole("button", { name: "录音并回听" }).click();
  await expect(page.getByRole("button", { name: "结束录音" })).toBeVisible();
  await page.getByRole("tab", { name: "记忆卡" }).click();
  await expect
    .poll(() => page.evaluate(() => (window as any).tracksStopped))
    .toBeGreaterThan(0);
  await page.getByRole("tab", { name: "场景练习" }).click();
  await expect(page.locator("audio")).toHaveAttribute("src", /^blob:/);
  await page.getByRole("button", { name: "酒店入住", exact: true }).click();
  await expect(page.locator("audio")).toHaveCount(0);
});

test("岗位知识点桌面并排、小屏单列", async ({ page }) => {
  const stage = curriculum.stages[0];
  await page.route("**/learning-plans?kind=career", route => route.fulfill({ json: [{
    id: "plan-layout", kind: "career", title: "岗位知识排版", target_date: "2027-02-01", weekly_hours: 5,
    status: "active", version: 1, profile: { wizard_step: 0 }, progress: {}, sources: [],
    curriculum: { ...curriculum, stages: [{ ...stage, questions: ["分块", "混合检索", "评估"].map(module =>
      ({ ...stage.questions[0], module, question: `如何理解${module}？` })) }] },
  }] }));
  await page.setViewportSize({ width: 1440, height: 900 });
  await connect(page, "/career");
  await page.getByRole("navigation", { name: "学习闭环" }).getByRole("button", { name: /^知识点：/ }).click();
  const groups = page.locator(".career-knowledge-grid > section");
  await expect(groups).toHaveCount(3);
  const groupTops = () => groups.evaluateAll(elements => elements.map(element => element.getBoundingClientRect().top));
  await expect.poll(async () => new Set(await groupTops()).size).toBeLessThan(3);
  await page.setViewportSize({ width: 390, height: 860 });
  await expect.poll(async () => new Set(await groupTops()).size).toBe(3);
});

test("备考总览按计划进度、知识点、资料库和阶段任务排列", async ({ page }) => {
  await page.route("**/learning-plans?kind=exam", route => route.fulfill({ json: [{
    id: "plan-overview", kind: "exam", title: "备考总览验收", target_date: "2027-02-01", weekly_hours: 5,
    status: "active", version: 1, profile: { wizard_step: 0 }, progress: {}, curriculum, sources: [],
  }] }));
  await connect(page, "/exam");
  const overview = page.locator("#loop-overview-section");
  await expect(overview.getByRole("heading", { name: "计划完成情况" })).toBeVisible();
  await expect(overview.getByText(/当前阶段 1\/1/)).toBeVisible();
  await expect(overview.getByRole("button", { name: "练习下一道题" })).toHaveCount(0);
  expect(await page.locator("#loop-overview-section, #exam-knowledge, #exam-learning-library, #loop-tasks")
    .evaluateAll(elements => elements.map(element => element.id))).toEqual([
      "loop-overview-section", "exam-knowledge", "exam-learning-library", "loop-tasks",
    ]);
  const navigation = page.getByRole("navigation", { name: "学习闭环" });
  await navigation.getByRole("button", { name: /^资料库：/ }).click();
  await expect(page.locator("#exam-learning-library")).toBeVisible();
  await expect(overview).toBeHidden();
  await expect(page.locator("#exam-knowledge")).toBeHidden();
  await navigation.getByRole("button", { name: /^练习：/ }).click();
  await expect(page.locator("#exam-learning-library")).toBeHidden();
  await expect(page.getByRole("button", { name: "练习下一道题" })).toBeVisible();
});

test("个人设置保留入口并按区间和模型展示用量", async ({ page }) => {
  await page.route("**/ai/usage/history?*", route => route.fulfill({ json: {
    start: "2026-11-20", end: "2026-11-26", items: [
      { day: "2026-11-26", model: "model-a", currency: "CNY", calls: 2, tokens: 100, estimated_cost: "0.01", unpriced_runs: 0 },
      { day: "2026-11-25", model: "model-b", currency: null, calls: 1, tokens: 20, estimated_cost: null, unpriced_runs: 1 },
    ],
  } }));
  await connect(page, "/settings");
  await expect(page.getByRole("navigation", { name: "主导航" }).getByRole("link", { name: "个人设置" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "每日 Token 趋势" })).toBeVisible();
  await page.getByLabel("模型", { exact: true }).selectOption("model-a");
  await expect(page.getByText("另有 1 条运行缺少费用数据。")).toHaveCount(0);
  await page.getByRole("button", { name: "模型设置", exact: true }).click();
  await expect(page.getByRole("heading", { name: "模型连接", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "每日 Token 趋势" })).toBeHidden();
});

test("知识库显示计划归属并移除旧导航", async ({ page }) => {
  await page.route("**/documents", route => route.fulfill({ json: [
    { id: "library-1", title: "考试教材", original_filename: "教材.md", status: "ready", active_version: 1,
      learning_plans: [{ id: "plan-1", title: "系统架构设计师", kind: "exam" }] },
    { id: "library-2", title: "独立上传", original_filename: "摘录.txt", status: "ready", active_version: 1, learning_plans: [] },
  ] }));
  await connect(page, "/knowledge");
  const nav = page.getByRole("navigation", { name: "主导航" });
  await expect(nav.getByText("计划与执行")).toHaveCount(0);
  await expect(nav.getByText("更多工具")).toHaveCount(0);
  const row = page.getByRole("row").filter({ hasText: "考试教材" });
  await expect(row.getByRole("link", { name: "系统架构设计师" })).toHaveAttribute("href", "/exam?plan=plan-1");
  await page.getByText("全部功能", { exact: true }).click();
  await page.locator(".ant-select-dropdown").getByText("考试备战", { exact: true }).click();
  await expect(page.getByRole("row").filter({ hasText: "独立上传" })).toHaveCount(0);
});

test("考试资料预览可展开首页并翻到末页", async ({ page }) => {
  await page.route("**/learning-plans?kind=exam", route => route.fulfill({ json: [{
    id: "plan-preview", kind: "exam", title: "资料分页验收", target_date: "2027-02-01", weekly_hours: 5,
    status: "draft", version: 1, profile: { wizard_step: 0 }, progress: {}, curriculum: null,
    sources: [
      { id: "source-preview", filename: "教材.docx", text: "资料首页的段落", status: "ready", has_more: true },
      { id: "original-pdf", filename: "插图教材.pdf", text: "PDF 提取文字", status: "ready", has_more: false },
    ],
  }] }));
  await page.route("**/source-preview/preview?page=2", route => route.fulfill({ json: {
    id: "source-preview", filename: "教材.docx", text: "资料的最后一段", status: "ready", has_more: false,
  } }));
  let pdfRequests = 0;
  await page.route("**/original-pdf/download", route => {
    pdfRequests++;
    return route.fulfill({ contentType: "application/octet-stream", body: "%PDF-1.4\n%%EOF" });
  });
  await connect(page, "/exam");
  await page.getByText(/教材\.docx.*首页预览/).click();
  await page.getByRole("button", { name: "展开本页全部文字" }).click();
  await expect(page.getByText("资料首页的段落")).toHaveClass(/mission-source-expanded/);
  await page.getByRole("button", { name: "下一页资料" }).click();
  await expect(page.getByText("资料的最后一段")).toBeVisible();
  await expect(page.getByText("第 2 页 · 最后一页")).toBeVisible();
  await expect(page.getByRole("button", { name: "下一页资料" })).toBeDisabled();
  await page.getByText(/插图教材\.pdf.*已解析/).click();
  await expect(page.getByText("PDF 提取文字")).toBeHidden();
  expect(pdfRequests).toBe(0);
  await page.getByRole("button", { name: "阅读 PDF 原件" }).click();
  const frame = page.locator('iframe[title="PDF 阅读器：插图教材.pdf"]');
  await expect(frame).toHaveAttribute("src", /^blob:/);
  await expect(page.getByRole("link", { name: "在新标签页打开" })).toHaveAttribute("href", /^blob:/);
  expect(pdfRequests).toBe(1);
  await page.route("**/notes", route => route.fulfill({ status: 201, json: { id: "pdf-note" } }));
  await page.locator(".learning-pdf-reader").getByRole("button", { name: "打开笔记窗口" }).click();
  const note = page.getByRole("dialog", { name: "阅读笔记" });
  const handle = await note.locator(".reading-note-handle").boundingBox();
  expect(handle).not.toBeNull();
  await page.mouse.move(handle!.x + 25, handle!.y + 12);
  await page.mouse.down();
  await page.mouse.move(handle!.x - 85, handle!.y + 12, { steps: 5 });
  await page.mouse.up();
  expect((await note.locator(".reading-note-handle").boundingBox())!.x).toBeLessThan(handle!.x);
  await note.getByLabel("笔记正文").fill("从 PDF 粘贴的摘录");
  await note.getByRole("button", { name: "收起笔记" }).click();
  await page.getByRole("button", { name: "笔记", exact: true }).click();
  await expect(note.getByLabel("笔记正文")).toHaveValue("从 PDF 粘贴的摘录");
  const sentNote = page.waitForRequest("**/notes");
  await note.getByRole("button", { name: "保存笔记" }).click();
  expect((await sentNote).postDataJSON()).toMatchObject({ title: "插图教材.pdf", content: "从 PDF 粘贴的摘录" });
  await expect(frame).toHaveAttribute("src", /^blob:/);
  expect(pdfRequests).toBe(1);
  await page.getByRole("button", { name: "收起 PDF 原件" }).click();
  await expect(frame).toHaveCount(0);
  await page.getByText("查看提取文字", { exact: true }).click();
  await page.getByLabel("文字字号").selectOption("24");
  await expect(page.getByText("PDF 提取文字")).toHaveCSS("font-size", "24px");
  await note.getByLabel("笔记正文").fill("跨页面草稿");
  await page.getByRole("navigation", { name: "主导航" }).getByRole("link", { name: "笔记与提问" }).click();
  await expect(page).toHaveURL(/\/evidence$/);
  await expect(note.getByLabel("笔记正文")).toHaveValue("跨页面草稿");
});
