import { useState, type FormEvent } from "react";
import { Download, Plus } from "lucide-react";
import { ArchiveDateFilter, inArchiveRange, useArchivePage, useArchiveValue, type ArchiveRange } from "@/components/ArchiveControls";
import { Button } from "@/components/ui/button";
import { useSpace } from "@/services/v0";

const categories = ["身体与健康", "情绪与心理", "关系与边界", "个人成长", "日常生活"] as const;
const sections = ["选题", "资料卡", "小红书草稿"] as const;
const stages = ["整理中", "待核查", "已定稿", "已归档"] as const;
const sourceTypes = ["指南或机构资料", "研究论文", "产品调研", "个人观察"] as const;
type Entry = {
  id: string;
  section: typeof sections[number];
  category: typeof categories[number];
  title: string;
  body: string;
  updatedAt: string;
  stage: typeof stages[number];
  url: string;
  sourceType: typeof sourceTypes[number];
  sourceIds: string[];
};

const references = [
  { title: "Clue Encyclopedia", category: "身体与健康", url: "https://helloclue.com/articles", note: "按身体主题拆解问题，查看作者与引用，沿参考资料核对原始证据。" },
  { title: "Jean Hailes", category: "身体与健康", url: "https://www.jeanhailes.org.au/fact-sheets-in-english/", note: "参考主题事实表、关系与同意资料以及实用清单。涉及筛查时核对适用国家和人群。" },
  { title: "Daylio", category: "情绪与心理", url: "https://daylio.net/", note: "参考用情绪、事件与情境标签记录生活。写作时保留观察的范围和例外。" },
  { title: "The Good Trade", category: "个人成长", url: "https://www.thegoodtrade.com/", note: "观察生活方式编辑选题如何从具体经历进入自我照顾、关系和日常选择。" },
] as const;
const starters = [
  { category: "身体与健康", title: "30+ 后，我给自己的身体写了一份观察笔记", body: "选一个真实时刻开场。写下我观察到的变化、当时的情境和我还想查清的问题。准备一张读者也能用的记录清单。" },
  { category: "情绪与心理", title: "我开始给情绪补上发生的背景", body: "挑一件生活小事，记下当时发生的事、我的感受和后来想到的解释。留一个没有答案的问题。" },
  { category: "关系与边界", title: "那次我说「我想先想一想」", body: "还原一段适合公开的对话，写出我当时担心什么，以及哪一句话让我有了思考空间。去掉可识别他人的细节。" },
  { category: "个人成长", title: "我把完美计划换成了一个做得到的小动作", body: "写下一个落空的计划、一件后来真的做了的事，以及下次想保留或调整的部分。" },
  { category: "日常生活", title: "我的一周照顾自己小账本", body: "记录三个真实的小选择和各自的成本。允许有没做到的日子，写出最愿意继续的一件事。" },
] as const;

function emptyEntry(section: Entry["section"]): Entry {
  return { id: "", section, title: "", body: "", category: categories[0], stage: stages[0],
    url: "", sourceType: sourceTypes[0], sourceIds: [], updatedAt: "" };
}

function safeUrl(value: string) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : "";
  } catch { return ""; }
}

export default function WomensHealth() {
  const { userId, workspaceId } = useSpace();
  const key = `praxis.womens-health.${userId ?? "local"}.${workspaceId}`;
  return <EditorialWorkspace key={key} storageKey={key} />;
}

function EditorialWorkspace({ storageKey }: { storageKey: string }) {
  const [entries, saveEntries] = useArchiveValue<Entry[]>(storageKey, []);
  const [section, setSection] = useState<Entry["section"]>("选题");
  const [draft, setDraft] = useState<Entry>();
  const [category, setCategory] = useState("全部栏目");
  const [stage, setStage] = useState("全部状态");
  const [search, setSearch] = useState("");
  const [range, setRange] = useState<ArchiveRange>("all");
  const [notice, setNotice] = useState("");
  const sources = entries.filter(item => item.section === "资料卡");
  const filtered = entries.filter(item => item.section === section
    && (category === "全部栏目" || item.category === category)
    && (stage === "全部状态" || item.stage === stage)
    && inArchiveRange(item.updatedAt, range)
    && `${item.title} ${item.body}`.toLowerCase().includes(search.trim().toLowerCase()));
  const page = useArchivePage(filtered, JSON.stringify([section, category, stage, search, range]));

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!draft?.title.trim() || !draft.body.trim()) return;
    const url = draft.url.trim() && safeUrl(draft.url.trim());
    if (draft.url.trim() && !url) { setNotice("请输入有效的 HTTP 或 HTTPS 资料链接。"); return; }
    const entry = { ...draft, id: draft.id || crypto.randomUUID(), title: draft.title.trim(), url, updatedAt: new Date().toISOString() };
    const persisted = saveEntries([entry, ...entries.filter(item => item.id !== entry.id)]);
    setDraft(undefined);
    setSection(entry.section);
    setCategory("全部栏目");
    setStage("全部状态");
    setRange("all");
    setSearch("");
    setNotice(persisted ? "已保存到此浏览器。" : "浏览器存储不可用，这次编辑仅保留在当前页面。");
  }

  function exportDraft(item: Entry) {
    const citations = sources.filter(source => item.sourceIds.includes(source.id) && source.url);
    const markdown = [`# ${item.title}`, item.body.trim(), ...(citations.length
      ? ["## 参考资料", citations.map(source => `- ${source.title} — ${source.url}`).join("\n")] : [])].join("\n\n");
    const url = URL.createObjectURL(new Blob([markdown], { type: "text/markdown;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `${item.title.replace(/[<>:"/\\|?*]/g, "_").slice(0, 70)}.md`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function startDraft(item: Entry) {
    setSection("小红书草稿");
    setDraft({ ...emptyEntry("小红书草稿"), category: item.category, title: item.title,
      body: `【一个真实的生活片段】\n\n【我观察到什么】\n\n【我核对了什么、哪些还不确定】\n\n【一个可尝试的小行动】\n\n【想和读者聊的问题】\n\n编辑备注：${item.body}` });
    setNotice("");
  }

  return <main className="mission-workspace">
    <header className="loop-header">
      <div className="loop-header-copy">
        <h1>健康生活</h1>
        <p className="loop-subtitle">30+ 普通女生的自我成长记录 · 小红书编辑工作台</p>
        <p className="mt-2">认真了解身体，科学地照顾自己。聊女性健康、情绪、关系与生活。理性思考，也允许自己不完美。慢慢懂自己，慢慢把生活过好。</p>
      </div>
    </header>

    <div className="system-chat-actions flex-wrap" role="group" aria-label="编辑栏目">
      {sections.map(label => <Button key={label} variant={label === section ? "default" : "outline"} aria-pressed={label === section}
        onClick={() => { setSection(label); setDraft(undefined); setNotice(""); }}>{label}</Button>)}
      <Button variant="outline" onClick={() => { setDraft(emptyEntry(section)); setNotice(""); }}><Plus />新建{section}</Button>
    </div>
    {notice && <p role="status">{notice}</p>}
    {draft && <form className="praxis-panel grid gap-4" onSubmit={submit}>
      <h2>{draft.id ? "编辑" : "新建"}{draft.section}</h2>
      <label>标题<input autoFocus required maxLength={120} value={draft.title} onChange={event => setDraft({ ...draft, title: event.target.value })} /></label>
      <div className="dk-study-filters">
        <label>所属栏目<select value={draft.category} onChange={event => setDraft({ ...draft, category: event.target.value as Entry["category"] })}>
          {categories.map(value => <option key={value}>{value}</option>)}
        </select></label>
        <label>编辑状态<select value={draft.stage} onChange={event => setDraft({ ...draft, stage: event.target.value as Entry["stage"] })}>
          {stages.map(value => <option key={value}>{value}</option>)}
        </select></label>
      </div>
      {draft.section === "资料卡" && <>
        <label>资料类型<select value={draft.sourceType} onChange={event => setDraft({ ...draft, sourceType: event.target.value as Entry["sourceType"] })}>
          {sourceTypes.map(value => <option key={value}>{value}</option>)}
        </select></label>
        <label>原始链接<input type="url" value={draft.url} onChange={event => setDraft({ ...draft, url: event.target.value })} /></label>
      </>}
      <label>{draft.section === "资料卡" ? "摘记与适用范围" : "正文"}<textarea required rows={draft.section === "小红书草稿" ? 13 : 6}
        maxLength={20000} value={draft.body} onChange={event => setDraft({ ...draft, body: event.target.value })} /></label>
      {draft.section === "小红书草稿" && <>
        {sources.length > 0 && <label>引用资料卡<select multiple size={Math.min(sources.length, 5)} value={draft.sourceIds}
          onChange={event => setDraft({ ...draft, sourceIds: Array.from(event.target.selectedOptions, option => option.value) })}>
          {sources.map(source => <option key={source.id} value={source.id}>{source.title}</option>)}
        </select></label>}
        <p className="mission-muted">定稿前逐条核对健康主张的来源、适用人群与不确定性。把个人体验写成个人体验，并去除自己或他人可识别的隐私。</p>
      </>}
      <div className="mission-action-row">
        <Button type="submit">保存{draft.section}</Button>
        <Button type="button" variant="ghost" onClick={() => setDraft(undefined)}>取消编辑</Button>
      </div>
    </form>}

    <section className="praxis-panel mt-4" aria-label={section}>
      <h2>{section} · {filtered.length} 条</h2>
      <div className="dk-study-filters">
        <label>搜索{section}<input type="search" value={search} onChange={event => setSearch(event.target.value)} /></label>
        <label>筛选栏目<select value={category} onChange={event => setCategory(event.target.value)}>
          {["全部栏目", ...categories].map(value => <option key={value}>{value}</option>)}
        </select></label>
        <label>筛选状态<select value={stage} onChange={event => setStage(event.target.value)}>
          {["全部状态", ...stages].map(value => <option key={value}>{value}</option>)}
        </select></label>
        <ArchiveDateFilter value={range} onChange={setRange} label="修改日期" />
      </div>
      {page.controls}
      {filtered.length === 0 && <p className="mission-muted">暂无符合条件的{section}。</p>}
      {page.entries.map(item => <article className="border-b py-3" key={item.id}>
        <h3>{item.title}</h3>
        <p className="mission-muted">{item.category} · {item.stage}{item.section === "资料卡" && ` · ${item.sourceType}`}</p>
        {safeUrl(item.url) && <a href={safeUrl(item.url)} target="_blank" rel="noreferrer">打开原资料 ↗</a>}
        <div className="mission-action-row">
          <Button variant="outline" size="sm" onClick={() => { setDraft(item); setNotice(""); }}>编辑</Button>
          {item.section === "选题" && <Button variant="outline" size="sm" onClick={() => startDraft(item)}>写小红书草稿</Button>}
          {item.section === "小红书草稿" && <Button variant="outline" size="sm" onClick={() => exportDraft(item)}><Download />导出 Markdown</Button>}
        </div>
      </article>)}
    </section>
    {section === "选题" && <details className="praxis-panel mt-4">
      <summary>第一批选题灵感</summary>
      {starters.map(item => <div className="mission-action-row py-2" key={item.title}>
        <span>{item.category} · {item.title}</span>
        <Button variant="outline" size="sm" onClick={() => { setDraft({ ...emptyEntry("选题"), ...item }); setNotice(""); }}>采用选题</Button>
      </div>)}
    </details>}
    {section === "资料卡" && <details className="praxis-panel mt-4">
      <summary>产品调研与参考来源</summary>
      {references.map(item => <article className="border-b py-3" key={item.title}>
        <h3><a href={item.url} target="_blank" rel="noreferrer">{item.title} ↗</a></h3>
        <p>{item.note}</p>
        <Button variant="outline" size="sm" onClick={() => {
          setDraft({ ...emptyEntry("资料卡"), title: item.title, url: item.url, category: item.category, body: item.note, sourceType: "产品调研" });
          setNotice("");
        }}>收为资料卡</Button>
      </article>)}
    </details>}
  </main>;
}
