import { useState } from "react";
import { Button } from "@/components/ui/button";
import { describeError } from "@/services/workbench";
import type { LearningPlan, useLearningPlans } from "@/services/learning";

type Resource = { url: string; title: string; excerpt: string };
type LearningService = ReturnType<typeof useLearningPlans>;

export default function ExamResources({ plan, service, onImport }: {
  plan: LearningPlan;
  service: LearningService;
  onImport: () => void;
}) {
  const [query, setQuery] = useState(`${plan.title} 考试大纲 知识点`.slice(0, 200));
  const [results, setResults] = useState<Resource[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [message, setMessage] = useState("");
  const [manual, setManual] = useState("");
  const [url, setUrl] = useState("");
  const [snapshot, setSnapshot] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const path = `/${plan.id}`;
  let articleUrl: URL | undefined;
  try {
    const parsed = new URL(url.trim());
    if (parsed.origin === "https://mp.weixin.qq.com" && parsed.pathname.startsWith("/s")) articleUrl = parsed;
  } catch {
    // Keep the URL form editable while the link is incomplete.
  }
  async function importBrowserClip() {
    setBusy(true);
    setMessage("");
    try {
      const raw = await navigator.clipboard.readText();
      if (raw.length > 10 * 1024 * 1024) throw new Error("剪藏内容过大。");
      const clip = JSON.parse(raw);
      if (clip?.type !== "praxis-wechat-article" || typeof clip.url !== "string"
        || new URL(clip.url).origin !== "https://mp.weixin.qq.com" || typeof clip.html !== "string") {
        throw new Error("剪贴板里没有公众号剪藏，请先点浏览器里的「Praxis 公众号剪藏」。");
      }
      const clippedUrl = new URL(clip.url);
      if (articleUrl && (articleUrl.pathname !== clippedUrl.pathname
        || (articleUrl.pathname === "/s" && articleUrl.search !== clippedUrl.search))) {
        throw new Error("剪藏与输入框里的文章链接不同。请在当前文章重新剪藏，或清空链接后导入剪藏。");
      }
      const form = new FormData();
      form.set("expected_version", String(plan.version));
      form.set("url", clip.url);
      form.set("file", new File([clip.html], "wechat-article.html", { type: "text/html" }));
      await service.save("post", `${path}/web-snapshot`, form);
      setMessage("已将公众号文章保存为 Markdown，并提交到主知识库。");
    } catch (error) {
      setMessage(error instanceof SyntaxError || error instanceof DOMException
        ? "未读到剪藏。请先在浏览器剪藏文章，并允许 Praxis 读取剪贴板。"
        : error instanceof Error && !("response" in error) ? error.message : describeError(error));
    } finally {
      setBusy(false);
    }
  }
  async function search() {
    setBusy(true);
    setMessage("");
    setResults([]);
    setSelected([]);
    try {
      const { data } = await service.api.get<{ status: string; items: Resource[] }>(
        `${service.base}/learning-plans${path}/exam-resources`, { params: { q: query.trim() } },
      );
      setResults(data.items);
      if (data.status !== "ready") setMessage("搜索服务暂时不可用，可打开网页搜索并上传核对后的资料。");
      else if (!data.items.length) setMessage("没有找到资料，可尝试考试全名或具体考点。");
    } catch (error) {
      setMessage(describeError(error));
    } finally {
      setBusy(false);
    }
  }
  async function importText(text: string) {
    if (!text) return;
    setBusy(true);
    setMessage("");
    try {
      const form = new FormData();
      form.set("file", new File([text], `联网资料-${Date.now()}.txt`, { type: "text/plain" }));
      form.set("expected_version", String(plan.version));
      await service.save("post", `${path}/sources`, form);
      setSelected([]);
      setManual("");
      setMessage("已导入资料。可核对来源后生成知识点、脑图和记忆卡。");
    } catch (error) {
      setMessage(describeError(error));
    } finally {
      setBusy(false);
    }
  }
  return <>
    <details className="mission-details">
    <summary>导入网页与剪藏</summary>
    <div className="exam-web-import">
    <form className="flex flex-wrap items-end gap-3" onSubmit={async event => {
      event.preventDefault();
      setBusy(true); setMessage("");
      try {
        await service.save("post", `${path}/web-source`, { url: url.trim(), expected_version: plan.version });
        setUrl("");
        setMessage("已保存为 Markdown，并提交到主知识库。可以在学习资料里阅读和下载。");
      } catch (error) {
        setMessage(describeError(error));
      } finally { setBusy(false); }
    }}>
      <label className="grid flex-1 min-w-0 gap-2">网页链接<input className="w-full" type="url" value={url} required maxLength={2000} onChange={event => setUrl(event.target.value)} placeholder="https://…" /></label>
      <Button type="submit" disabled={busy || !url.trim()}>{busy ? "正在处理…" : "导入网页为 Markdown"}</Button>
    </form>
    <p>公开网页会连同原始链接保存。公众号正文中的图片会尝试识别为文字。</p>
    <div className="mission-stack">
      <p>微信提示登录或验证时，在微信原文页完成验证，保留原标签页。正文显示后，用浏览器扩展「Praxis 公众号剪藏」，再回这里导入。</p>
      <div className="flex flex-wrap items-center gap-3">
      {articleUrl && <a href={articleUrl.href} target="praxis-wechat-verification" rel="noopener noreferrer">打开微信原文／验证</a>}
      <Button type="button" variant="outline" disabled={busy} onClick={() => void importBrowserClip()}>导入浏览器剪藏</Button>
      </div>
    </div>
    <details className="mission-details">
      <summary>上传文章截图识别文字，或导入已保存网页</summary>
      <p>填写上方文章链接，再上传截图（PNG、JPEG、WebP，最多 4 MB）或浏览器保存的 HTML（最多 8 MB）。</p>
      <form className="mission-action-row" onSubmit={async event => {
        event.preventDefault();
        if (!snapshot || !url.trim()) return;
        const formElement = event.currentTarget;
        const form = new FormData();
        form.set("file", snapshot);
        form.set("url", url.trim());
        form.set("expected_version", String(plan.version));
        setBusy(true);
        setMessage("");
        try {
          await service.save("post", `${path}/web-snapshot`, form);
          formElement.reset();
          setSnapshot(null);
          setMessage("已保存为 Markdown，并提交到主知识库。可以在学习资料里核对识别结果。");
        } catch (error) {
          setMessage(describeError(error));
        } finally {
          setBusy(false);
        }
      }}>
        <label>截图或网页文件<input type="file" accept=".png,.jpg,.jpeg,.webp,.html,.htm" onChange={event => setSnapshot(event.target.files?.[0] ?? null)} /></label>
        <Button type="submit" disabled={busy || !snapshot || !url.trim()}>导入文件为 Markdown</Button>
      </form>
    </details>
    </div>
    </details>
    {message && <p role="status">{message}</p>}
    <details className="mission-details">
    <summary>联网找资料 · 初始化备考知识库</summary>
    <p>优先选择考试机构发布的大纲和样题。导入后保留标题、摘要与原始链接。</p>
    <form className="mission-action-row" onSubmit={event => { event.preventDefault(); void search(); }}>
      <input aria-label="备考资料关键词" value={query} maxLength={200} onChange={event => setQuery(event.target.value)} />
      <Button type="submit" disabled={busy || query.trim().length < 2}>搜索备考资料</Button>
      <a target="_blank" rel="noreferrer" href={`https://www.baidu.com/s?${new URLSearchParams({ wd: query })}`}>打开网页搜索</a>
    </form>
    {results.map(item => <article className="mission-stack" key={item.url}>
      <label><input type="checkbox" checked={selected.includes(item.url)} onChange={event => setSelected(
        current => event.target.checked ? [...current, item.url] : current.filter(url => url !== item.url),
      )} /> {item.title}</label>
      <p>{item.excerpt}</p>
      <a href={item.url} target="_blank" rel="noreferrer">核对原文</a>
    </article>)}
    <div className="mission-action-row">
      {!!results.length && <Button variant="outline" disabled={busy || !selected.length} onClick={() => importText(
        results.filter(item => selected.includes(item.url))
          .map(item => `${item.title}\n原始地址：${item.url}\n搜索摘要：${item.excerpt}`).join("\n\n"),
      )}>导入选中摘要</Button>}
      {!!plan.sources.length && <Button disabled={busy} onClick={onImport}>用资料生成备考内容草稿</Button>}
    </div>
    <details className="mission-details">
      <summary>粘贴核对后的资料</summary>
      <label>原文链接与摘录<textarea rows={4} maxLength={8000} value={manual} onChange={event => setManual(event.target.value)} /></label>
      <Button variant="outline" disabled={busy || !manual.trim()} onClick={() => importText(manual.trim())}>导入摘录</Button>
    </details>
    </details>
  </>;
}
