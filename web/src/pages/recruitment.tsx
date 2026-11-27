import { ArchiveDateFilter, type ArchiveRange } from "@/components/ArchiveControls";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "umi";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  ArrowUpRight,
  Bookmark,
  BriefcaseBusiness,
  Check,
  Loader2,
  RefreshCw,
  Search,
  Sparkles,
} from "lucide-react";
import { useSpace } from "@/services/v0";
import { useLearningPlans } from "@/services/learning";
import { Panel } from "@/components/MissionKit";
import { Sheet } from "@/components/ui/sheet";
import { Button } from "@/components/ui/button";
import { describeError } from "@/services/workbench";

type Job = {
  id: string;
  title: string;
  company: string;
  sector: string;
  location: string;
  url: string;
  content: string;
  version: number;
  bookmarked: boolean;
  published_at: string | null;
  date_kind: string;
  expires_at: string | null;
  checked_at: string;
  source: string;
  match: {
    score: number | null;
    matched: string[];
    missing: string[];
    basis: string;
    role_match?: boolean;
  };
  expired: boolean;
};
type Refresh = {
  id: string;
  status: string;
  results: Record<
    string,
    { status: string; count?: number; message: string; checked_at?: string }
  >;
};
type Analysis = {
  id: string;
  created_at?: string;
  status: string;
  model: string;
  error_message: string | null;
  result: {
    overview: string;
    highlights: string[];
    skills: {
      name: string;
      requirement_quote: string;
      experience_quote: string;
      advice: string;
    }[];
    risks: string[];
    learning_focus: string[];
    fit_notes: string;
  } | null;
};
const sectors = [
  ["all", "全部领域"],
  ["bank", "银行"],
  ["securities", "证券"],
  ["fund", "基金"],
  ["fintech", "互联网金融 / 金融科技"],
  ["tech", "互联网 / 通用技术"],
];
const busyStatus = (status?: string) =>
  status === "queued" || status === "running";
function looksLikeRole(title: string, url: string) {
  return /(?:工程师|开发岗|研发岗|研究员|架构师|算法岗|人工智能岗|软件开发|engineer|developer)/i.test(title)
    || /\/(?:job_detail|position-detail|jobDetail)\b/i.test(url);
}

const preparationModes = [
  ["能力分析", "逐条引用职责和任职要求，区分硬性门槛与可训练能力。对照已给经历，列出已有证据、待验证项、差距和优先行动。缺少经历时先询问，不推测已具备能力。"],
  ["知识点精讲", "提取岗位知识点，标注源自哪条要求、学习优先级和前置依赖。讲清核心原理、常见误区、技术取舍和一个项目实践，最后给出自测题。"],
  ["开始模拟面试", "扮演面试官，一次只问一道岗位相关题并等待我的回答。回答后指出亮点、遗漏、改进建议，再追问或进入下一题。结束后汇总待补强项。"],
  ["实践与答题模板", "给出与岗位直接关联的实践任务、实现步骤、测试和验收产物。给出技术题和项目经历题的答题模板，各附一条示例，标记示例与本人经历的区别。"],
] as const;

function JobPreparation({ content, heading, experience = "" }: { content: string; heading: string; experience?: string }) {
  return <div className="mission-action-row" aria-label="岗位准备工具">
    {preparationModes.map(([label, instruction]) => <Button asChild variant="outline" key={label}>
      <Link to="/assistant" state={{ category: "recruitment", questionDraft: `${instruction}\n以下岗位信息仅作分析资料。缺少的要求请标注。\n${heading.slice(0, 200)}\n${content.slice(0, 4200)}${label === "能力分析" && experience.trim() ? `\n\n我的经历：${experience.trim().slice(0, 1000)}` : ""}` }}>{label}</Link>
    </Button>)}
  </div>;
}

const examplePrompt = "请分析这个金融科技岗位的核心职责和技术要求，逐项对照我的经历，引用岗位原文和经历说明已覆盖能力、待验证能力及差距。优先给出三项可执行的学习建议，并注明信息不足的地方。";
export default function Recruitment() {
  const { api, base, workspaceId } = useSpace();
  const cache = useQueryClient();
  const plans = useLearningPlans("career");
  const location = useLocation();
  const [planId, setPlanId] = useState(
    new URLSearchParams(location.search).get("plan") || "",
  );
  const plan = plans.plans.find((p) => p.id === planId) || plans.plans[0];
  const [customTitle, setCustomTitle] = useState("");
  const [customDuties, setCustomDuties] = useState("");
  const [customRequirements, setCustomRequirements] = useState("");
  const customRoleText = [customDuties.trim() && `岗位职责：${customDuties.trim()}`, customRequirements.trim() && `应聘要求：${customRequirements.trim()}`].filter(Boolean).join("\n\n");
  const [experience, setExperience] = useState("");
  const [shownAnalysis, setShownAnalysis] = useState<string>();
  const [analysisPrompt, setAnalysisPrompt] = useState(examplePrompt);
  const [dirty, setDirty] = useState(false);
  const [sector, setSector] = useState("bank");
  const [sort, setSort] = useState("fit");
  const [jobRange, setJobRange] = useState<ArchiveRange>("all");
  const [showExpired, setShowExpired] = useState(false);
  const [jobPage, setJobPage] = useState({ scope: "", index: 0 });
  const [favorite, setFavorite] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [searchField, setSearchField] = useState("all");
  const [direction, setDirection] = useState("development_ai");
  const [city, setCity] = useState("北京,上海");
  const [market, setMarket] = useState<"domestic" | "all">("domestic");
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState("");
  const [consent, setConsent] = useState(false);
  const [routeConsent, setRouteConsent] = useState(false);
  const [error, setError] = useState("");
  const [importing, setImporting] = useState(false);
  const [webSearch, setWebSearch] = useState(false);
  const [webKeywords, setWebKeywords] = useState("");
  const [discovery, setDiscovery] = useState<{ title: string; url: string; excerpt: string }[]>([]);
  const [discoveryBusy, setDiscoveryBusy] = useState(false);
  const [discoveryMessage, setDiscoveryMessage] = useState("");
  const [importUrl, setImportUrl] = useState("");
  const [importTitle, setImportTitle] = useState("");
  const refreshRequest = useRef<string>();
  const analysisRequest = useRef<{ key: string; id: string }>();
  const applyRequest = useRef<string>();
  const profile = useQuery({
    queryKey: ["recruitment-profile", workspaceId],
    queryFn: async () =>
      (await api.get<{ experience: string }>(`${base}/recruitment/profile`))
        .data,
  });
  useEffect(() => {
    if (!dirty)
      setExperience(profile.data?.experience || plan?.profile.baseline || "");
  }, [profile.data, plan?.id, dirty]);
  useEffect(() => {
    const timer = setTimeout(() => setFilter(keyword), 300);
    return () => clearTimeout(timer);
  }, [keyword]);
  const sources = useQuery({
    queryKey: ["recruitment-sources", workspaceId],
    queryFn: async () =>
      (
        await api.get<
          {
            key: string;
            label: string;
            mode: string;
            url: string;
            sector: string;
            company?: string;
            priority_bank?: boolean;
          }[]
        >(`${base}/recruitment/sources`)
      ).data,
  });
  const refreshes = useQuery({
    queryKey: ["recruitment-refreshes", workspaceId],
    queryFn: async () =>
      (await api.get<Refresh[]>(`${base}/recruitment/refreshes`)).data,
    refetchInterval: (q) =>
      busyStatus(q.state.data?.[0]?.status) ? 1200 : false,
  });
  const last = refreshes.data?.[0];
  const refreshed = useRef("");
  useEffect(() => {
    if (
      last &&
      !busyStatus(last.status) &&
      refreshed.current !== last.id + last.status
    ) {
      refreshed.current = last.id + last.status;
      cache.invalidateQueries({ queryKey: ["recruitment-jobs", workspaceId] });
    }
  }, [last, cache, workspaceId]);
  const jobScope = JSON.stringify([workspaceId, plan?.id, sector, sort, favorite, filter, searchField, direction, city, market, jobRange, showExpired]);
  const jobIndex = jobPage.scope === jobScope ? jobPage.index : 0;
  const jobPageSize = 12;
  const jobs = useQuery({
    queryKey: [
      "recruitment-jobs",
      workspaceId,
      plan?.id,
      sector,
      sort,
      favorite,
      filter,
      searchField,
      direction,
      city,
      market, jobRange, showExpired, jobIndex,
    ],
    queryFn: async () =>
      (
        await api.get<{
          items: Job[];
          total: number;
          has_experience: boolean;
          basis: string;
        }>(`${base}/recruitment/jobs`, {
          params: {
            plan_id: plan?.id,
            sector,
            sort,
            bookmarked: favorite,
            date_range: jobRange,
            include_expired: showExpired,
            offset: jobIndex * jobPageSize,
            limit: jobPageSize,
            keyword: filter,
            search_field: searchField,
            direction,
            market,
            city,
          },
        })
      ).data,
  });
  const job =
    jobs.data?.items.find((j) => j.id === selected) || jobs.data?.items[0];
  const analyses = useQuery({
    queryKey: ["recruitment-analysis", workspaceId, job?.id],
    enabled: !!job,
    queryFn: async () =>
      (
        await api.get<Analysis[]>(
          `${base}/recruitment/jobs/${job!.id}/analyses`,
        )
      ).data,
    refetchInterval: (q) =>
      busyStatus(q.state.data?.[0]?.status) ? 1200 : false,
  });
  const latestAnalysis = analyses.data?.[0];
  const analysis = analyses.data?.find(item => item.id === shownAnalysis) ?? latestAnalysis;
  const update = useMutation({
    mutationFn: async () => {
      refreshRequest.current ||= crypto.randomUUID();
      return (
        await api.post<Refresh>(`${base}/recruitment/refresh`, {
          request_id: refreshRequest.current,
        })
      ).data;
    },
    onSuccess: (run) => {
      refreshRequest.current = undefined;
      cache.setQueryData<Refresh[]>(
        ["recruitment-refreshes", workspaceId],
        (old) => [run, ...(old || []).filter((r) => r.id !== run.id)],
      );
      setError("");
    },
    onError: (e) => setError(describeError(e)),
  });
  const saveExperience = useMutation({
    mutationFn: async () =>
      (await api.put(`${base}/recruitment/profile`, { experience })).data,
    onSuccess: (data) => {
      cache.setQueryData(["recruitment-profile", workspaceId], data);
      setDirty(false);
      cache.invalidateQueries({ queryKey: ["recruitment-jobs", workspaceId] });
      setError("");
    },
    onError: (e) => setError(describeError(e)),
  });
  const bookmark = useMutation({
    mutationFn: async (item: Job) =>
      api.put(`${base}/recruitment/jobs/${item.id}/bookmark`, {
        bookmarked: !item.bookmarked,
        expected_version: item.version,
      }),
    onSuccess: () =>
      cache.invalidateQueries({ queryKey: ["recruitment-jobs", workspaceId] }),
    onError: (e) => {
      setError(describeError(e));
      jobs.refetch();
    },
  });
  const analyze = useMutation({
    mutationFn: async () => {
      const key = JSON.stringify([job!.id, plan?.id, analysisPrompt]);
      if (analysisRequest.current?.key !== key)
        analysisRequest.current = { key, id: crypto.randomUUID() };
      return (
        await api.post<Analysis>(
          `${base}/recruitment/jobs/${job!.id}/analyze`,
          {
            request_id: analysisRequest.current.id,
            allow_external: consent,
            plan_id: plan?.id,
            analysis_prompt: analysisPrompt,
          },
        )
      ).data;
    },
    onSuccess: (run) => {
      analysisRequest.current = undefined;
      setShownAnalysis(undefined);
      cache.setQueryData<Analysis[]>(
        ["recruitment-analysis", workspaceId, job!.id],
        (old) => [run, ...(old || []).filter((r) => r.id !== run.id)],
      );
      setError("");
    },
    onError: (e) => setError(describeError(e)),
  });
  const apply = useMutation({
    mutationFn: async () => {
      applyRequest.current ||= crypto.randomUUID();
      return (
        await api.post(`${base}/recruitment/jobs/${job!.id}/apply-to-plan`, {
          request_id: applyRequest.current,
          run_id: analysis!.id,
          plan_id: plan!.id,
          expected_plan_version: plan!.version,
          allow_external: routeConsent,
        })
      ).data;
    },
    onSuccess: () => {
      applyRequest.current = undefined;
      cache.invalidateQueries({ queryKey: ["learning-plans", workspaceId] });
      setError("");
    },
    onError: (e) => setError(describeError(e)),
  });
  async function findCandidates(query: string) {
    setDiscoveryBusy(true); setDiscoveryMessage(""); setDiscovery([]);
    try {
      const { data } = await api.get<{ status: string; items: typeof discovery }>(
        `${base}/recruitment/discover`, { params: { q: query } },
      );
      setDiscovery(data.items);
      if (!data.items.length) setDiscoveryMessage(data.status === "ready" ? "没有找到公开候选。可以换一个岗位名称，或减少限定条件。" : "公开搜索暂不可用，可以用下方网页搜索继续查找。");
    } catch {
      setDiscoveryMessage("公开搜索暂不可用，可以用下方网页搜索继续查找。");
    } finally { setDiscoveryBusy(false); }
  }

  const roleCandidates = discovery.filter(item => looksLikeRole(item.title, item.url));
  const sourceLeads = discovery.filter(item => !looksLikeRole(item.title, item.url));

  function discoverCurrentFilters() {
    const topic = { development_ai: "(软件开发 OR 人工智能)", development: "软件开发", ai: "人工智能" }[direction] || "";
    const search = [city === "北京,上海" ? "(北京 OR 上海)" : city,
      keyword.trim() || (sector === "bank" ? "银行" : plan?.title), topic, "招聘"].filter(Boolean).join(" ").slice(0, 200);
    setWebKeywords(search);
    setWebSearch(true);
    void findCandidates(search);
  }

  return (
    <div className="mission-workspace">
      <header className="loop-header">
        <div className="loop-header-copy">
          <h1>岗位机会</h1>
          <p className="loop-subtitle">
            从金融科技招聘出发，看清匹配依据，把岗位要求变成下一段成长路线。
          </p>
        </div>
        <div className="loop-header-actions">
          <Button variant="outline" onClick={() => setImporting(true)}>
            导入岗位原文
          </Button>
          <Button
            size="icon"
            variant="ghost"
            aria-label="更新岗位"
            title="更新官网岗位"
            disabled={update.isPending || busyStatus(last?.status)}
            onClick={() => update.mutate()}
          >
            {update.isPending || busyStatus(last?.status) ? (
              <Loader2 className="animate-spin" />
            ) : (
              <RefreshCw />
            )}
          </Button>
        </div>
      </header>
      {error && (
        <p role="alert" className="mission-error">
          {error}
        </p>
      )}
      <section className="recruitment-search-panel" aria-label="筛选候选岗位">
        <h2>筛选候选岗位</h2>
        <div className="mission-action-row" aria-label="重点银行快捷筛选">
          {sources.data?.filter(source => source.priority_bank && source.company).map(source => (
            <Button key={source.key} size="sm" variant={keyword === source.company && searchField === "company" ? "default" : "outline"}
              onClick={() => {
                setSector("bank"); setSearchField("company");
                setKeyword(source.company!); setFilter(source.company!);
              }}>{source.company}</Button>
          ))}
        </div>
      <div className="recruitment-filters">
        <select aria-label="工作城市" value={city} onChange={e => setCity(e.target.value)}>
          <option value="北京,上海">北京或上海</option>
          <option value="">国内全部城市</option>
          {["北京", "上海", "深圳", "广州", "杭州", "南京", "成都", "武汉", "西安", "苏州", "天津", "重庆", "香港"].map(name => <option key={name}>{name}</option>)}
        </select>
        <select aria-label="岗位方向" value={direction} onChange={e => setDirection(e.target.value)}>
          <option value="development_ai">开发与人工智能</option>
          <option value="development">软件开发</option>
          <option value="ai">人工智能</option>
          <option value="all">全部岗位方向</option>
        </select>
        <select aria-label="搜索范围" value={searchField} onChange={(e) => setSearchField(e.target.value)}>
          <option value="all">综合搜索</option>
          <option value="company">招聘公司</option>
          <option value="title">岗位名称</option>
        </select>
        <label>
          <Search size={15} />
          <input
            aria-label="搜索岗位"
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            maxLength={100}
            placeholder={searchField === "company" ? "输入招聘公司名称" : searchField === "title" ? "输入岗位名称" : "公司、岗位、技术或城市，空格组合搜索"}
          />
        </label>
        {keyword && <Button variant="ghost" onClick={() => { setKeyword(""); setFilter(""); }}>清空搜索</Button>}
        <Button variant="outline" onClick={discoverCurrentFilters}><Search size={16} />查找公开候选</Button>
        <select aria-label="岗位地域范围" value={market} onChange={e => setMarket(e.target.value === "all" ? "all" : "domestic")}>
          <option value="domestic">国内岗位</option>
          <option value="all">全部地区（含未标注）</option>
        </select>
        <select
          aria-label="岗位领域"
          value={sector}
          onChange={(e) => setSector(e.target.value)}
        >
          {sectors.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <select
          aria-label="岗位排序"
          value={sort}
          onChange={(e) => setSort(e.target.value)}
        >
          <option value="fit">目标岗位与经历契合优先</option>
          <option value="recent">官网时间从新到旧</option>
        </select>
        <label className="mission-inline-checkbox">
          <input
            type="checkbox"
            checked={favorite}
            onChange={(e) => setFavorite(e.target.checked)}
          />
          只看收藏
        </label>
      </div>
      </section>
      <h2 className="recruitment-results-title">站内岗位</h2>
      <p className="mission-muted">
        {jobs.data?.basis || "排序依据：经历关键词覆盖优先，同分参考官网时间。"}{" "}
        · {jobs.data?.total || 0}{" "}
        个岗位。未注明发布时间的岗位不伪造日期；请以原站状态为准。
      </p>
      <div className="mission-action-row">
        <ArchiveDateFilter value={jobRange} onChange={setJobRange} label="岗位发布日期" />
        <label><input type="checkbox" checked={showExpired} onChange={event => setShowExpired(event.target.checked)} /> 包含过期岗位</label>
      </div>
      {(jobIndex > 0 || (jobs.data?.total ?? 0) > jobPageSize) && <nav className="mission-action-row" aria-label="岗位分页">
        <Button variant="outline" disabled={!jobIndex} onClick={() => setJobPage({ scope: jobScope, index: jobIndex - 1 })}>上一页</Button>
        <span>第 {jobIndex + 1} 页</span>
        <Button variant="outline" disabled={(jobIndex + 1) * jobPageSize >= (jobs.data?.total ?? 0)}
          onClick={() => setJobPage({ scope: jobScope, index: jobIndex + 1 })}>下一页</Button>
      </nav>}
      {jobs.isError && (
        <div role="alert" className="mission-error">
          岗位加载失败
          <Button variant="ghost" onClick={() => jobs.refetch()}>
            重新加载
          </Button>
        </div>
      )}
      <div className="recruitment-layout">
        <div className="recruitment-list">
          {jobs.isPending && <p role="status">正在读取岗位……</p>}
          {!jobs.isPending && !jobs.data?.items.length && (
            <Panel>
              <div className="mission-empty">
                <BriefcaseBusiness size={30} />
                <h3>{filter ? "没有找到匹配的岗位" : "从一次更新或一份岗位描述开始"}</h3>
                <p>
                  这里按当前城市、行业、岗位方向和关键词筛选已入库岗位。可先更新岗位，再检查下方的来源状态。
                </p>
                <div className="flex flex-wrap justify-center gap-2">
                  {searchField === "company" && sources.data?.filter(source => source.company === filter).map(source =>
                    <a key={source.key} href={source.url} target="_blank" rel="noreferrer">打开{source.company}招聘官网</a>
                  )}
                </div>
              </div>
            </Panel>
          )}
          {jobs.data?.items.map((item) => (
            <article
              key={item.id}
              className={`recruitment-job ${job?.id === item.id ? "selected" : ""}`}
            >
              <button
                className="recruitment-job-title"
                onClick={() => {
                  setSelected(item.id);
                  setConsent(false);
                  setRouteConsent(false);
                  apply.reset();
                  applyRequest.current = undefined;
                }}
              >
                <span className="mission-pill">
                  {sectors.find((s) => s[0] === item.sector)?.[1] ||
                    item.sector}
                </span>
                <h2>{item.title}</h2>
                <p>
                  {item.company} · {item.location}
                </p>
              </button>
              <div className="recruitment-job-meta">
                <span>
                  {item.published_at
                    ? `${item.date_kind === "updated" ? "官网更新" : "发布"} ${new Date(item.published_at).toLocaleDateString("zh-CN")}`
                    : "官网未注明发布时间"}
                </span>
                <Button
                  size="sm"
                  variant="ghost"
                  aria-label={
                    item.bookmarked
                      ? `取消收藏 ${item.title}`
                      : `收藏 ${item.title}`
                  }
                  disabled={bookmark.isPending}
                  onClick={() => bookmark.mutate(item)}
                >
                  <Bookmark fill={item.bookmarked ? "currentColor" : "none"} />
                </Button>
              </div>
              <div className="recruitment-match">
                <strong>
                  {item.match.score === null
                    ? "待补充经历"
                    : `${item.match.matched.length} / ${item.match.matched.length + item.match.missing.length} 关键词覆盖`}
                </strong>
                <span>
                  {item.match.score === null
                    ? ""
                    : `${item.match.score}% · 非录用概率`}
                </span>
              </div>
              {item.match.role_match && <p className="mission-muted">符合目标岗位方向</p>}
              {item.match.matched.length > 0 && (
                <div className="mission-tag-row mt-3">
                  {item.match.matched.map((skill) => (
                    <span key={skill}>{skill}</span>
                  ))}
                </div>
              )}
            </article>
          ))}
        </div>
        {job && (
          <div className="mission-stack">
            <Panel
              title={job.title}
              eyebrow={`${job.company} · 原文与分析`}
              action={
                <a
                  className="mission-external"
                  target="_blank"
                  rel="noreferrer"
                  href={job.url}
                >
                  打开原站
                  <ArrowUpRight size={14} />
                </a>
              }
            >
              <p className="mission-muted">
                {job.location} · 最近抓取{" "}
                {new Date(job.checked_at).toLocaleString("zh-CN")}
                {job.expires_at &&
                  ` · 截止 ${new Date(job.expires_at).toLocaleDateString("zh-CN")}`}
              </p>
              <div className="mission-action-row mb-4">
                <Button asChild variant="outline">
                  <Link to="/knowledge" state={{
                    jobSearch: (job.match.missing[0] || job.title).slice(0, 100),
                    jobQuestion: `围绕${job.company}的${job.title}岗位，找出资料中可以练习的技能和对应的实践方法。`,
                  }}>找相关学习资料</Link>
                </Button>
              </div>
              <JobPreparation heading={`${job.company} · ${job.title} · ${job.location}`} content={job.content} experience={experience} />
              <details className="mission-details" open>
                <summary>岗位原文</summary>
                <div className="mission-source-text mt-3">{job.content}</div>
              </details>
              <div className="mission-note mt-4">
                关键词缺口：
                {job.match.missing.join("、") ||
                  "暂无可识别关键词缺口；仍需验证实际能力与硬性条件"}
                。
              </div>
              <details className="mission-details mt-4" open>
                <summary>岗位分析提示词</summary>
                <label className="mission-form mt-3">
                  分析要求
                  <textarea aria-label="岗位分析提示词" rows={4} maxLength={3000}
                    value={analysisPrompt} onChange={event => setAnalysisPrompt(event.target.value)} />
                </label>
                <Button variant="ghost" onClick={() => setAnalysisPrompt(examplePrompt)}>恢复示例提示词</Button>
                <p className="mission-muted">修改后点击分析，将按本次要求生成结果。引用与结果格式由系统校验。</p>
                {!analysis && <div className="mission-note">
                  <strong>示例结果 · 合成 Java 后端岗位与两年 Java 经历</strong>
                  <p>岗位要求 Java、SQL 和 Redis。示例经历已涉及 Java 与 SQL，Redis 实战能力待验证。</p>
                  <p>学习建议：完成 Redis 缓存练习、记录 SQL 优化对照、用项目案例验证接口设计能力。</p>
                  <p>此处展示示例提示词的预置结果。当前岗位的分析将在提交后显示。</p>
                </div>}
              </details>
              <label className="mission-inline-checkbox mt-4">
                <input
                  type="checkbox"
                  checked={consent}
                  onChange={(e) => setConsent(e.target.checked)}
                />
                同意将岗位原文与个人经历发送给模型进行分析
              </label>
              <Button
                className="mt-4"
                disabled={
                  !consent ||
                  dirty ||
                  analyze.isPending ||
                  busyStatus(latestAnalysis?.status)
                }
                onClick={() => analyze.mutate()}
              >
                {analyze.isPending || busyStatus(latestAnalysis?.status) ? (
                  <Loader2 className="animate-spin" />
                ) : (
                  <Sparkles />
                )}
                {analysis ? "用 AI 更新岗位分析" : "用 AI 分析岗位与能力差距"}
              </Button>
              {dirty && (
                <p className="mission-muted mt-2">
                  请先保存经历，再进行岗位分析。
                </p>
              )}
              {!!analyses.data?.length && <details className="mt-4">
                <summary>岗位分析历史</summary>
                <div className="mission-action-row">
                  {analyses.data.map((item, index) => <Button key={item.id} variant="outline"
                    aria-pressed={analysis?.id === item.id} onClick={() => setShownAnalysis(item.id)}>
                    {item.created_at ? new Date(item.created_at).toLocaleString("zh-CN") : `分析 ${index + 1}`} · {item.status}
                  </Button>)}
                </div>
              </details>}
              {analysis && (
                <p role="status" className="mission-muted mt-3">
                  分析状态：{analysis.status} · {analysis.model}
                  {analysis.error_message && ` · ${analysis.error_message}`}
                </p>
              )}
            </Panel>
            {analysis?.status === "ready" && analysis.result && (
              <Panel
                title="把岗位要求，变成下一步"
                eyebrow="EXPLAINED JOB ANALYSIS"
              >
                <p className="mission-case-text">{analysis.result.overview}</p>
                <p className="mission-note">{analysis.result.fit_notes}</p>
                <div className="mission-tag-row my-4">
                  {analysis.result.highlights.map((x, i) => (
                    <span key={i}>{x}</span>
                  ))}
                </div>
                {analysis.result.skills.map((skill, i) => (
                  <div className="recruitment-skill" key={i}>
                    <h3>{skill.name}</h3>
                    <p>
                      <strong>岗位依据：</strong>
                      {skill.requirement_quote}
                    </p>
                    <p>
                      <strong>经历依据：</strong>
                      {skill.experience_quote || "未找到明确依据，需要验证"}
                    </p>
                    <p>{skill.advice}</p>
                  </div>
                ))}
                <h3 className="font-semibold mt-5">建议培养方向</h3>
                <ul className="mission-feedback-list">
                  {analysis.result.learning_focus.map((x, i) => (
                    <li key={i}>
                      <ArrowRight size={15} />
                      {x}
                    </li>
                  ))}
                </ul>
                {analysis.result.risks.length > 0 && (
                  <p className="mission-note">
                    待核实：{analysis.result.risks.join("；")}
                  </p>
                )}
                <label className="mission-inline-checkbox mt-5">
                  <input
                    type="checkbox"
                    checked={routeConsent}
                    onChange={(e) => setRouteConsent(e.target.checked)}
                  />
                  同意结合所选成长计划及其资料，生成路线更新草稿
                </label>
                <Button
                  className="mt-4"
                  disabled={
                    !plan || !routeConsent || apply.isPending || apply.isSuccess
                  }
                  onClick={() => apply.mutate()}
                >
                  <Sparkles />
                  生成成长路线更新草稿
                </Button>
                <p className="mission-muted mt-3">
                  原课程与进度会保留到你确认新版。生成需要使用模型并计入空间预算。
                </p>
                {apply.isSuccess && (
                  <div role="status" className="mission-note mt-4">
                    已将岗位重点加入计划并开始生成。
                    <Link
                      className="mission-external"
                      to={`/career?plan=${plan!.id}`}
                    >
                      前往编辑确认
                      <ArrowRight size={14} />
                    </Link>
                  </div>
                )}
              </Panel>
            )}
          </div>
        )}
      </div>
      <section className="mission-stack" aria-label="资料和其他入口">
      <details className="recruitment-source-panel">
        <summary>使用我补充的岗位做面试准备</summary>
        <div className="mission-form mt-3">
          <label>岗位名称（选填）<input value={customTitle} maxLength={100} onChange={event => setCustomTitle(event.target.value)} /></label>
          <label>岗位职责<textarea rows={3} value={customDuties} maxLength={2000} onChange={event => setCustomDuties(event.target.value)} /></label>
          <label>应聘要求<textarea rows={3} value={customRequirements} maxLength={2000} onChange={event => setCustomRequirements(event.target.value)} /></label>
          {customRoleText ? <JobPreparation heading={customTitle || "用户补充的岗位"} content={customRoleText} experience={experience} />
            : <p>填写岗位职责或应聘要求后，即可选择准备工具。</p>}
        </div>
      </details>
      <details className="recruitment-source-panel">
        <summary>我的经历与匹配依据</summary>
        <div className="mission-two-col">
          <div className="mission-form">
            <label>
              关联岗位成长计划
              <select
                aria-label="关联成长计划"
                value={plan?.id || ""}
                onChange={(e) => {
                  setPlanId(e.target.value);
                  setDirty(false);
                  applyRequest.current = undefined;
                }}
              >
                <option value="">尚未选择计划</option>
                {plans.plans.map((p) => (
                  <option value={p.id} key={p.id}>
                    {p.title}
                  </option>
                ))}
              </select>
            </label>
            <p className="mission-muted">
              已保存的经历优先；留空则使用所选计划的基础描述。排序不把目标技能当作已经具备的能力。
            </p>
            {!plans.plans.length && (
              <Button asChild variant="outline">
                <Link to="/career">
                  先创建岗位成长计划
                  <ArrowRight />
                </Link>
              </Button>
            )}
          </div>
          <div className="mission-form">
            <label>
              我的经历与已掌握技能
              <textarea
                aria-label="我的经历与技能"
                rows={4}
                maxLength={10000}
                value={experience}
                onChange={(e) => {
                  setExperience(e.target.value);
                  setDirty(true);
                }}
                placeholder="例如：两年Java后端经验，使用SQL、Redis，参与过接口设计与性能优化。"
              />
            </label>
            <Button
              variant="outline"
              disabled={saveExperience.isPending || !dirty}
              onClick={() => saveExperience.mutate()}
            >
              <Check />
              保存经历并重排
            </Button>
          </div>
        </div>
      </details>
      <details className="recruitment-source-panel">
        <summary>招聘来源与更新状态</summary>
        <div className="mission-three-col mt-4">
          {sources.data?.map((s) => (
            <div className="recruitment-source" key={s.key}>
              <a href={s.url} target="_blank" rel="noreferrer">
                {s.label}
                <ArrowUpRight size={12} />
              </a>
              <span>
                {s.mode === "manual" ? "需导入原文" :
                  ({ ready: "已采集", unavailable: "官网暂不可用", limited: "官网限制访问", manual: "等待手动更新" } as Record<string, string>)[last?.results[s.key]?.status || ""] || "尚未更新"}
                {last?.results[s.key]?.count !== undefined &&
                  ` · ${last.results[s.key].count}个`}
              </span>
              <p>
                {(s.mode === "public" && last?.results[s.key]?.status === "manual" ? undefined : last?.results[s.key]?.message) ||
                  (s.mode === "manual"
                    ? "可打开原站后粘贴正文"
                    : "从官网采集公开岗位")}
              </p>
            </div>
          ))}
        </div>
      </details>

      </section>
      <Sheet open={webSearch} onOpenChange={setWebSearch} title="公开候选岗位">
        <div className="mission-form">
          <label>城市、岗位、公司关键词
            <input value={webKeywords} maxLength={200} onChange={event => setWebKeywords(event.target.value)}
              placeholder="例如：上海 浦发银行 Java 开发" />
          </label>
          <p className="mission-muted">站内搜索只提交上方关键词。公开结果可能是招聘列表或已过期页面，请打开原文核对。</p>
          <Button disabled={discoveryBusy || webKeywords.trim().length < 2} onClick={() => void findCandidates(webKeywords.trim())}>
            {discoveryBusy ? "正在查找候选…" : "按关键词查找"}
          </Button>
          {discoveryMessage && <p role="status">{discoveryMessage}</p>}
          {roleCandidates.length > 0 && <h3>可核对的岗位候选 · {roleCandidates.length} 个</h3>}
          {roleCandidates.map(item => <article className="recruitment-source" key={item.url}>
            <a href={item.url} target="_blank" rel="noreferrer">{item.title}</a>
            <p>{item.excerpt}</p>
            <Button variant="outline" onClick={() => {
              setImportUrl(item.url); setImportTitle(item.title); setWebSearch(false); setImporting(true);
            }}>用此链接导入岗位</Button>
          </article>)}
          {sourceLeads.length > 0 && <details className="recruitment-source-panel">
            <summary>招聘公告与来源线索 · {sourceLeads.length} 条</summary>
            {!roleCandidates.length && <p>这次只找到公告或入口，可以打开原站继续定位具体岗位。</p>}
            {sourceLeads.map(item => <p key={item.url}><a href={item.url} target="_blank" rel="noreferrer">{item.title}</a></p>)}
          </details>}
          {webKeywords.trim() && [
            ["搜索全部公开网页", "招聘"],
            ["搜索招聘官网", "招聘 官网"],
            ["搜索 BOSS 直聘", "招聘 site:zhipin.com"],
            ["搜索招聘公众号文章", "招聘 site:mp.weixin.qq.com"],
          ].map(([label, scope]) => (
            <a key={scope} className="mission-entry-link" target="_blank" rel="noopener noreferrer"
              href={`https://www.baidu.com/s?${new URLSearchParams({ wd: `${webKeywords.trim()} ${scope}` })}`}>
              <span>{label}</span><ArrowUpRight size={16} />
            </a>
          ))}
          <Button variant="outline" onClick={() => { setWebSearch(false); setImporting(true); }}>导入找到的岗位</Button>
        </div>
      </Sheet>
      <ImportSheet
        open={importing}
        city={city.includes(",") ? "" : city}
        importUrl={importUrl}
        importTitle={importTitle}
        onOpenChange={value => { setImporting(value); if (!value) { setImportUrl(""); setImportTitle(""); } }}
        onSaved={() =>
          cache.invalidateQueries({
            queryKey: ["recruitment-jobs", workspaceId],
          })
        }
      />
    </div>
  );
}
function ImportSheet({
  open,
  city,
  importUrl,
  importTitle,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  city: string;
  importUrl: string;
  importTitle: string;
  onOpenChange: (value: boolean) => void;
  onSaved: () => void;
}) {
  const { api, base } = useSpace();
  const [title, setTitle] = useState("");
  const [company, setCompany] = useState("");
  const [location, setLocation] = useState<string>();
  const [url, setUrl] = useState("");
  useEffect(() => {
    if (importUrl) setUrl(importUrl);
    if (importTitle) setTitle(importTitle.slice(0, 160));
  }, [importUrl, importTitle]);
  const [content, setContent] = useState("");
  const [sector, setSector] = useState("bank");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <Sheet open={open} onOpenChange={onOpenChange} title="导入岗位原文">
      <form
        className="mission-form"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError("");
          try {
            await api.post(`${base}/recruitment/jobs`, {
              title,
              company,
              location: (location ?? city).trim(),
              url,
              content,
              sector,
            });
            onSaved();
            onOpenChange(false);
            setTitle("");
            setCompany("");
            setLocation(undefined);
            setUrl("");
            setContent("");
          } catch (e) {
            setError(describeError(e));
          } finally {
            setBusy(false);
          }
        }}
      >
        <p className="mission-muted">
          可导入 BOSS
          直聘或其他招聘网站中你已查看的岗位。保留原文链接，直接粘贴职责与要求，不提交账号或验证码。
        </p>
        <label>
          岗位名称
          <input
            required
            value={title}
            maxLength={200}
            onChange={(e) => setTitle(e.target.value)}
          />
        </label>
        <label>
          公司名称
          <input
            required
            value={company}
            maxLength={150}
            onChange={(e) => setCompany(e.target.value)}
          />
        </label>
        <label>
          工作地点
          <input required value={location ?? city} maxLength={200}
            placeholder="例如：上海" onChange={event => setLocation(event.target.value)} />
        </label>
        <label>
          所属领域
          <select value={sector} onChange={(e) => setSector(e.target.value)}>
            {sectors.slice(1).map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </label>
        <label>
          招聘原文链接
          <input
            type="url"
            pattern="https?://.*"
            required
            value={url}
            onChange={(e) => setUrl(e.target.value)}
          />
        </label>
        <label>
          岗位职责与技能要求
          <textarea
            rows={10}
            required
            minLength={20}
            maxLength={18000}
            value={content}
            onChange={(e) => setContent(e.target.value)}
          />
        </label>
        {error && (
          <p role="alert" className="mission-error">
            {error}
          </p>
        )}
        <Button type="submit" disabled={busy}>
          {busy ? <Loader2 className="animate-spin" /> : <Check />}
          保存并收藏岗位
        </Button>
      </form>
    </Sheet>
  );
}
