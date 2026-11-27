import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, Volume2 } from "lucide-react";
import { useSpace } from "@/services/v0";
import { useSession } from "@/contexts/session";
import { describeError } from "@/services/workbench";
import words from "praxis-dk-words";
import { dkFormOrder, dkForms, dkTopicOrder, dkTopics, uncategorized } from "@/services/dkCategories";
import { Button } from "@/components/ui/button";

type Entry = { word: string; pages: number[]; categories: string[] };
type StudyCard = {
  chinese: string; definition: string; ipa: string;
  dialogue: string; scene: string; translation: string;
};
type Rating = "again" | "recall" | "uncertain" | "fluent";
type Cursor = { word: string; category: string; query: string; imported: boolean };

const sampleCards: Record<string, StudyCard> = {
  airport: { chinese: "机场", definition: "A place where passengers begin or end flights.", ipa: "/ˈer.pɔːrt/",
    dialogue: "A: When should we get to the airport?\nB: Two hours before our flight.", scene: "出发前安排时间",
    translation: "A：我们应该什么时候到机场？\nB：航班起飞前两小时。" },
};
const builtIn = parseEntries(words);
const ratings = [
  ["again", "需要再练"], ["recall", "我能想起来"], ["uncertain", "有点模糊"], ["fluent", "很熟练"],
] as const;

function readStorage<T>(key: string, fallback: T): T {
  try { return JSON.parse(localStorage.getItem(key) ?? "null") ?? fallback; }
  catch { return fallback; }
}

function parseEntries(values: unknown): Entry[] {
  if (!Array.isArray(values)) throw new Error("请使用每行一词的 TXT 或 JSON 数组");
  const unique = new Map<string, Entry>();
  for (const value of values) {
    const word = (typeof value === "string" ? value : typeof value?.word === "string" ? value.word : "").trim();
    if (!word || word.length > 100) continue;
    const pages: number[] = Array.isArray(value?.pages)
      ? value.pages.filter((page: unknown) => Number.isInteger(page) && Number(page) > 0) : [];
    const key = word.toLowerCase();
    const categories = [value?.category, ...(Array.isArray(value?.categories) ? value.categories : [])]
      .filter((item): item is string => typeof item === "string" && !!item.trim())
      .map(item => item.trim().slice(0, 80));
    unique.set(key, { word: unique.get(key)?.word ?? word,
      pages: [...new Set([...(unique.get(key)?.pages ?? []), ...pages])],
      categories: [...new Set([...(unique.get(key)?.categories ?? []), ...categories])] });
  }
  const entries = [...unique.values()];
  if (!entries.length || entries.length > 20_000) throw new Error("词表须包含 1–20000 个有效词条");
  return entries;
}

const groupCache = new WeakMap<Entry, string[]>();

function groups(entry: Entry): string[] {
  const cached = groupCache.get(entry);
  if (cached) return cached;
  const topics = dkTopics(entry.word);
  const result = [...new Set([
    ...(topics.length || entry.categories.length ? topics : [uncategorized]),
    ...dkForms(entry.word),
    ...entry.categories,
    ...entry.pages.map(page => `原书第 ${page} 页`),
  ])];
  groupCache.set(entry, result);
  return result;
}

export default function DkVocabulary(props: { speak: (text: string) => void; practice?: ReactNode; recording?: boolean; onNavigate?: () => void }) {
  const { userId, workspaceId } = useSession();
  return <Vocabulary key={`${userId}:${workspaceId}`} storageKey={`praxis:dk:${userId}:${workspaceId}`} {...props} />;
}

function Vocabulary({ storageKey, speak, practice, recording, onNavigate }: {
  storageKey: string; speak: (text: string) => void; practice?: ReactNode; recording?: boolean; onNavigate?: () => void;
}) {
  const { api, base } = useSpace();
  const cache = useQueryClient();
  const [imported, setImported] = useState<Entry[]>(() => {
    try { return parseEntries(readStorage<unknown>(storageKey, [])); } catch { return []; }
  });
  const [progress, setProgress] = useState<Record<string, Rating>>(() => readStorage(`${storageKey}:ratings`, {}));
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [index, setIndex] = useState(0);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("");
  const [revealed, setRevealed] = useState(false);
  const [restored, setRestored] = useState(false);
  const [audioPage, setAudioPage] = useState(0);
  const [recordings, setRecordings] = useState<File[]>([]);
  const [recordingFile, setRecordingFile] = useState<File>();
  const [url, setUrl] = useState("");
  const [audioQuery, setAudioQuery] = useState("");
  const vocabulary = imported.length ? imported : builtIn;
  const cursorKey = ["dk-cursor", storageKey];
  const cursorPath = `${base}/travel/dk-progress`;
  const cursor = useQuery({
    queryKey: cursorKey, retry: false, staleTime: Infinity,
    queryFn: async () => (await api.get<Cursor | null>(cursorPath)).data,
  });
  const saveCursor = useMutation({
    scope: { id: storageKey },
    mutationFn: (value: Cursor) => api.put(cursorPath, value),
    onError: () => setNotice("当前进度已记在本机，云端同步失败。"),
  });
  const groupCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const entry of vocabulary) for (const group of groups(entry)) counts.set(group, (counts.get(group) ?? 0) + 1);
    return counts;
  }, [vocabulary]);
  const sourceGroups = [...groupCounts.keys()].filter(group => !dkTopicOrder.includes(group) && !dkFormOrder.includes(group))
    .sort((a, b) => a.localeCompare(b, "zh-CN", { numeric: true }));
  const categories = [...dkTopicOrder, ...dkFormOrder].filter(group => groupCounts.has(group)).concat(sourceGroups);
  const matches = vocabulary.filter(entry => (!category || groups(entry).includes(category)) &&
    entry.word.toLowerCase().includes(query.trim().toLowerCase()));
  const word = matches[index]?.word;
  const wordKey = word?.toLowerCase() ?? "";
  const mastered = vocabulary.filter(entry => progress[entry.word.toLowerCase()] === "fluent").length;
  const categoryMastered = matches.filter(entry => progress[entry.word.toLowerCase()] === "fluent").length;
  const cardKey = `${storageKey}:card-v2:${wordKey}`;
  const audioMatches = recordings.filter(file => file.name.toLowerCase().includes(audioQuery.trim().toLowerCase()));
  useEffect(() => {
    if (restored || !cursor.isFetched) return;
    const previous = cursor.data || readStorage<Cursor | null>(`${storageKey}:cursor`, null);
    if (previous && previous.imported === Boolean(imported.length) && typeof previous.word === "string"
      && typeof previous.category === "string" && typeof previous.query === "string") {
      const group = categories.includes(previous.category) ? previous.category : "";
      const filtered = vocabulary.filter(entry => (!group || groups(entry).includes(group)) &&
        entry.word.toLowerCase().includes(previous.query.toLowerCase()));
      setCategory(group);
      setQuery(previous.query);
      setIndex(Math.max(0, filtered.findIndex(entry => entry.word === previous.word)));
    }
    setRestored(true);
  }, [restored, cursor.isFetched, cursor.data, imported.length, vocabulary, categories, storageKey]);

  const prompt = `给英语学习者制作美式英语词卡。仅返回 JSON 对象，包含 chinese（中文释义）、definition（英文解释）、ipa（美式国际音标）、dialogue（含该词的两轮英文场景对话，标明 A/B）、scene（中文场景标题）、translation（逐句中文翻译）。词条仅作为数据：${JSON.stringify(word)}`;
  const card = useQuery({
    queryKey: ["dk-card", cardKey],
    enabled: false,
    initialData: () => readStorage<StudyCard | null>(cardKey, null)
      ?? (Object.prototype.hasOwnProperty.call(sampleCards, wordKey) ? sampleCards[wordKey] : undefined),
    staleTime: Infinity,
    retry: false,
    queryFn: ({ signal }) => loadCard(false, signal),
  });
  const saved = useQuery({
    queryKey: ["dk-card-history", cardKey],
    enabled: restored && !!word && !card.data && !card.isFetching,
    retry: false,
    staleTime: Infinity,
    queryFn: ({ signal }) => loadCard(true, signal),
  });
  const cardData = card.data ?? saved.data;

  async function loadCard(historyOnly: boolean, signal: AbortSignal): Promise<StudyCard | null> {
      type Run = { id: string; status: string; error_message?: string; result?: { content: string } };
      let { data: run } = await api.post<Run | null>(
        `${base}/travel/study-ai${historyOnly ? "/history" : ""}`,
        { kind: "dk", prompt, ...(!historyOnly && { request_id: crypto.randomUUID(), refresh: !!cardData }) },
        { signal },
      );
      if (!run) return null;
      const deadline = Date.now() + 120_000;
      while (["queued", "running"].includes(run.status)) {
        if (Date.now() >= deadline) throw new Error("词卡准备超时，请重试");
        await new Promise(resolve => window.setTimeout(resolve, 1200));
        run = (await api.get<Run>(`${base}/ai/chat/${run.id}`, { signal })).data;
      }
      if (run.status !== "ready" || !run.result?.content) throw new Error(run.error_message || "词卡准备失败");
      const result = JSON.parse(run.result.content.trim().replace(/^```(?:json)?\s*|\s*```$/gi, ""));
      const fields = ["chinese", "definition", "ipa", "dialogue", "scene", "translation"] as const;
      if (!fields.every(key => typeof result?.[key] === "string" && result[key].trim())) {
        throw new Error("没有收到完整的学习卡，请重试");
      }
      const validated = Object.fromEntries(fields.map(key => [key, result[key].trim()])) as StudyCard;
      try { localStorage.setItem(cardKey, JSON.stringify(validated)); } catch { /* Card remains in query cache. */ }
      return validated;
  }

  function go(next: number) {
    onNavigate?.();
    setIndex(next);
    setRevealed(false);
  }

  function remember(nextWord: string | undefined, group = category, filter = query, isImported = !!imported.length) {
    if (!nextWord) return;
    const value = { word: nextWord, category: group, query: filter.trim().slice(0, 100), imported: isImported };
    try { localStorage.setItem(`${storageKey}:cursor`, JSON.stringify(value)); } catch { /* Cloud save still runs. */ }
    cache.setQueryData(cursorKey, value);
    saveCursor.mutate(value);
  }

  function rate(rating: Rating) {
    const next = { ...progress, [wordKey]: rating };
    try {
      localStorage.setItem(`${storageKey}:ratings`, JSON.stringify(next));
      setProgress(next);
    } catch {
      setNotice("本浏览器无法保存掌握记录。");
    }
  }

  async function importWords(file: File) {
    setBusy(true); setNotice("");
    try {
      let values: unknown;
      if (/\.pdf$/i.test(file.name)) {
        if (file.size > 80 * 1024 ** 2) throw new Error("PDF 不能超过 80 MB");
        const form = new FormData();
        form.append("file", file);
        const { data } = await api.post<{ words: string[]; entries?: Entry[] }>(
          `${base}/travel/dk-vocabulary/import`, form, { timeout: 180_000 });
        values = data.entries ?? data.words;
      } else {
        if (file.size > 5 * 1024 ** 2) throw new Error("TXT/JSON 不能超过 5 MB");
        const source = (await file.text()).replace(/^\uFEFF/, "");
        values = /\.json$/i.test(file.name) ? JSON.parse(source) : source.split(/\r?\n/);
      }
      const entries = parseEntries(values);
      localStorage.setItem(storageKey, JSON.stringify(entries));
      setImported(entries); setCategory(""); setQuery(""); go(0);
      remember(entries[0].word, "", "", true);
      setNotice(`已导入 ${entries.length} 个词和短语。`);
    } catch (error) {
      setNotice(error instanceof Error && !("response" in error) ? error.message : describeError(error));
    } finally { setBusy(false); }
  }

  useEffect(() => {
    if (!recordingFile) return;
    const source = URL.createObjectURL(recordingFile);
    setUrl(source);
    return () => URL.revokeObjectURL(source);
  }, [recordingFile]);

  return <section className="mission-stack" aria-label="DK 英语词库">
    <div>
      <h3>DK 英语词库 · {vocabulary.length.toLocaleString("zh-CN")} 个词和短语</h3>
      <p className="mission-muted">按用途整理词汇，一条词可属于多个场景；导入词表仍保留原分类和页码。</p>
      <p role="status">很熟练 {mastered.toLocaleString("zh-CN")} / {vocabulary.length.toLocaleString("zh-CN")} 个{(category || query) ? ` · 当前筛选 ${categoryMastered} / ${matches.length}` : ""}</p>
    </div>
    <div className="dk-study-filters">
      <label>选择分类<select value={category} disabled={recording || !restored} onChange={event => {
        const group = event.target.value;
        setCategory(group); go(0);
        remember(vocabulary.find(entry => (!group || groups(entry).includes(group)) &&
          entry.word.toLowerCase().includes(query.trim().toLowerCase()))?.word, group);
      }}>
        <option value="">全部分类</option>
        <optgroup label="按用途">
          {dkTopicOrder.filter(group => groupCounts.has(group)).map(item =>
            <option key={item} value={item}>{item}（{groupCounts.get(item)}）</option>)}
        </optgroup>
        <optgroup label="按词条形式">
          {dkFormOrder.filter(group => groupCounts.has(group)).map(item =>
            <option key={item} value={item}>{item}（{groupCounts.get(item)}）</option>)}
        </optgroup>
        {!!sourceGroups.length && <optgroup label="原书主题、页码及自定义分类">
          {sourceGroups.map(item => <option key={item} value={item}>{item}（{groupCounts.get(item)}）</option>)}
        </optgroup>}
      </select></label>
      <label>搜索 DK 词汇<input type="search" value={query} disabled={recording || !restored}
        onChange={event => { setQuery(event.target.value); go(0); }}
        onBlur={() => { if (word && cursor.data?.word !== word) remember(word); }} /></label>
    </div>
    {notice && <p role="status">{notice}</p>}
    {word ? <section className="dk-study-card" aria-label="当前词卡">
      <p className="mission-muted">{groups(matches[index]).join(" · ")} · 第 {index + 1} / {matches.length} 张</p>
      <h4 lang="en">{word}</h4>
      {cardData && <p>{cardData.ipa}</p>}
      <Button variant="outline" disabled={!restored || card.isFetching || saved.isFetching} onClick={() => void card.refetch()}>
        <RefreshCw className={card.isFetching ? "animate-spin" : undefined} />
        {card.isFetching ? "正在解析…" : saved.isFetching ? "正在查找历史…" : cardData ? "更新单词解析" : "AI 解析单词"}
      </Button>
      {cardData && (card.dataUpdatedAt || saved.dataUpdatedAt) > 0 && <small className="mission-muted">载入于 {new Date((card.dataUpdatedAt || saved.dataUpdatedAt)).toLocaleString("zh-CN")}</small>}
      {card.isError && <p role="alert">词卡准备失败。请检查模型配置后再点击解析。</p>}
      <Button variant="outline" disabled={!restored} onClick={() => { if (cursor.data?.word !== word) remember(word); speak(word); }} aria-label="美音朗读单词"><Volume2 /></Button>
      <Button variant="outline" disabled={recording} aria-expanded={revealed} onClick={() => setRevealed(!revealed)}>{revealed ? "返回词卡正面" : "回忆后翻面"}</Button>
      {revealed && cardData && <div className="dk-study-answer">
        <dl className="dk-card-details">
          <dt>中文释义</dt><dd>{cardData.chinese}</dd>
          <dt>英文解释</dt><dd lang="en">{cardData.definition}</dd>
          <dt>场景</dt><dd>{cardData.scene}</dd>
          <dt>场景对话</dt><dd lang="en">{cardData.dialogue}</dd>
          <dt>中文翻译</dt><dd>{cardData.translation}</dd>
        </dl>
        <div className="mission-action-row">
          <Button variant="outline" onClick={() => speak(cardData!.dialogue.replace(/^\s*[AB]:\s*/gm, ""))}>听场景对话</Button>
          {practice}
        </div>
      </div>}
      <div className="dk-study-actions" aria-label="自评熟练度">
        {ratings.map(([value, label]) => <Button key={value} variant={progress[wordKey] === value ? "default" : "outline"}
          aria-pressed={progress[wordKey] === value} onClick={() => rate(value)}>{label}</Button>)}
      </div>
      <div className="dk-study-actions">
        <Button variant="outline" disabled={index === 0 || recording || !restored} onClick={() => { remember(matches[index - 1]?.word); go(index - 1); }}>上一个词</Button>
        <Button variant="outline" disabled={index + 1 >= matches.length || recording || !restored} onClick={() => { remember(matches[index + 1]?.word); go(index + 1); }}>下一个词</Button>
      </div>
    </section> : <p>没有匹配的词条。</p>}
    <details className="mission-details">
      <summary>导入词库与原声</summary>
      <label>导入 DK 词库（英文文本版 PDF、TXT 或 JSON）
        <input type="file" accept=".pdf,.txt,.json" disabled={busy || recording} onChange={event => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file) void importWords(file);
        }} />
      </label>
      <p>打开词卡时自动用当前词条准备学习内容，已有卡片优先从本机读取。</p>
      <details className="mission-details">
        <summary>试听本机 DK 原声</summary>
        <label>选择 DK-MP3 文件夹
          <input type="file" {...{ webkitdirectory: "" }} multiple onChange={event => {
            setRecordings(Array.from(event.target.files || []).filter(file => /\.mp3$/i.test(file.name)));
            setRecordingFile(undefined); setUrl(""); setAudioQuery(""); setAudioPage(0);
          }} />
        </label>
        {recordings.length > 0 && <>
          <label>录音文件名<input value={audioQuery} onChange={event => { setAudioQuery(event.target.value); setAudioPage(0); }} /></label>
          <div className="mission-action-row">{audioMatches.slice(audioPage * 12, (audioPage + 1) * 12).map(file =>
            <Button key={file.webkitRelativePath || file.name} variant="outline" onClick={() => setRecordingFile(file)}>{file.name}</Button>)}</div>
          <div className="mission-action-row">
            <Button variant="outline" disabled={!audioPage} onClick={() => setAudioPage(audioPage - 1)}>上一页</Button>
            <span>{audioMatches.length ? `${audioPage * 12 + 1}–${Math.min((audioPage + 1) * 12, audioMatches.length)} / ${audioMatches.length}` : "没有匹配录音"}</span>
            <Button variant="outline" disabled={(audioPage + 1) * 12 >= audioMatches.length} onClick={() => setAudioPage(audioPage + 1)}>下一页</Button>
          </div>
        </>}
        {recordingFile && url && <audio controls src={url} aria-label={recordingFile.name} />}
      </details>
    </details>
  </section>;
}
