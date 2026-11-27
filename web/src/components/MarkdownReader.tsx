import { useMemo, useRef, useState } from "react";
import ReadingNote from "@/components/ReadingNote";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Button } from "@/components/ui/button";
import { describeError } from "@/services/workbench";
import { useSystemChat } from "@/components/SystemChat";

export const isMarkdownFile = (name?: string) => /\.(?:md|markdown)$/i.test(name ?? "");

export async function readMarkdown(blob: Blob) {
  if (blob.size > 5 * 1024 * 1024) throw new Error("在线阅读支持最多 5 MB 的 Markdown 文件。");
  return blob.text();
}

export function splitReadingCards(markdown: string) {
  const cards: { chapter: string; title: string; body: string }[] = [];
  let chapter = "导读";
  let title = chapter;
  let lines: string[] = [];
  let fence: string | undefined;
  function finish() {
    if (lines.some(line => line.trim())) cards.push({ chapter, title, body: lines.join("\n").trim() });
    lines = [];
  }
  for (const line of markdown.split(/\r?\n/)) {
    const marker = line.match(/^ {0,3}(`{3,}|~{3,})/);
    if (marker) {
      if (!fence) fence = marker[1];
      else if (marker[1][0] === fence[0] && marker[1].length >= fence.length) fence = undefined;
    } else if (!fence) {
      const heading = line.match(/^ {0,3}#{1,6}\s+(.+?)\s*#*$/);
      const label = (heading?.[1] ?? line).trim().replace(/^\*\*(.*?)\*\*$/, "$1");
      const question = label.match(/^(?:第\s*([0-9０-９]+)\s*[题題]|(?:[（(]\s*([0-9０-９]+)\s*[）)]|([0-9０-９]+)[.．、])(?!\d)|(?:Q(?:uestion)?\s*)([0-9]+)\b|试题\s*([一二三四五六七八九十]+|\d+))\s*[:：.．、]?\s*(.*)$/i);
      const section = /^第\s*[零一二三四五六七八九十百\d]+\s*[章节篇部]|^(?:[一二三四五六七八九十]+[、．.]\s*)?(?:单项选择题|多项选择题|选择题|案例分析(?:题)?|论文(?:题)?|综合知识)(?:\s|$|[（(：:])/.test(label);
      if (question) {
        finish();
        title = `第 ${question[1] || question[2] || question[3] || question[4] || question[5]} 题`;
      } else if (section || (heading && !/^(?:参考)?(?:正确)?答案(?:与解析|解析)?[：:]?$|^(?:解析|考点|解题思路|选项)(?:$|[：:])/.test(label))) {
        finish();
        chapter = label;
        title = label;
      }
    }
    lines.push(line);
  }
  finish();
  return cards;
}

export default function MarkdownReader({ filename, load, saveCopy, saveOriginal, planId }: {
  filename: string;
  planId?: string;
  load: () => Promise<string>;
  saveCopy?: (file: File) => Promise<unknown>;
  saveOriginal?: (file: File) => Promise<unknown>;
}) {
  const [text, setText] = useState<string>();
  const [selected, setSelected] = useState("");
  const [editing, setEditing] = useState(false);
  const [changed, setChanged] = useState(false);
  const [savedText, setSavedText] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [cardMode, setCardMode] = useState(false);
  const [cardIndex, setCardIndex] = useState(0);
  const [keyword, setKeyword] = useState("");
  const [recallMode, setRecallMode] = useState(false);
  const [answerVisible, setAnswerVisible] = useState(false);
  const openChat = useSystemChat();
  const cards = useMemo(() => splitReadingCards(text ?? ""), [text]);
  const currentIndex = Math.min(cardIndex, Math.max(0, cards.length - 1));
  const card = cards[currentIndex];
  const answerStart = card?.body.search(/^\s*(?:#{1,6}\s+)?(?:\*\*)?(?:(?:参考|正确)?答案(?:与?解析)?|解析)(?=[:：\s*]|$)/m) ?? -1;
  const recallAvailable = !!card && card.title !== card.chapter && answerStart > 0;
  const matchingCards = useMemo(() => {
    const query = keyword.trim().toLocaleLowerCase();
    return cards.flatMap((item, index) =>
      !query || `${item.chapter}\n${item.title}\n${item.body}`.toLocaleLowerCase().includes(query) ? [index] : []);
  }, [cards, keyword]);
  const chapters = new Map<string, number[]>();
  for (const index of matchingCards) {
    const name = cards[index].chapter;
    const indices = chapters.get(name) ?? [];
    indices.push(index);
    chapters.set(name, indices);
  }
  const position = matchingCards.findIndex(index => index >= currentIndex);
  const previousMatch = matchingCards[position < 0 ? matchingCards.length - 1 : position - 1];
  const nextMatch = position < 0 ? undefined : matchingCards[position + (matchingCards[position] === currentIndex ? 1 : 0)];
  function moveCard(index: number) {
    setCardIndex(index);
    setSelected("");
    setAnswerVisible(false);
    preview.current?.scrollTo(0, 0);
  }
  const preview = useRef<HTMLDivElement>(null);
  const copyName = filename.replace(/\.(?:md|markdown)$/i, "").slice(0, 95) + "-修订.md";
  const excerpt = selected
    ? `资料：${filename}\n\n摘录：\n${selected}\n\n`
    : `资料：${filename}\n\n`;
  function askAboutSelection(prompt: string) {
    openChat(prompt ? (excerpt + prompt).slice(0, 6000) : "", JSON.stringify({
      filename, text: (cardMode && card ? card.body : text ?? "").slice(0, 9000),
    }), planId);
  }

  async function perform(operation: () => Promise<void>) {
    setBusy(true);
    setMessage("");
    try {
      await operation();
    } catch (error) {
      setMessage(error instanceof Error && !("response" in error) ? error.message : describeError(error));
    } finally {
      setBusy(false);
    }
  }

  function captureSelection() {
    const selection = window.getSelection();
    if (selection?.anchorNode && selection.focusNode
      && preview.current?.contains(selection.anchorNode) && preview.current.contains(selection.focusNode)) {
      setSelected(selection.toString().trim().slice(0, 4500));
    }
  }

  function download() {
    const url = URL.createObjectURL(new Blob([text ?? ""], { type: "text/markdown;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = changed ? copyName : filename;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return <section className="mission-stack" aria-label={`Markdown 阅读 · ${filename}`}>
    {text === undefined ? <div>
      <Button type="button" variant="outline" disabled={busy}
        onClick={() => void perform(async () => setText(await load()))}>
        {busy ? "正在打开…" : "打开 Markdown"}
      </Button>
    </div> : <>
      <div className="flex flex-wrap items-center gap-2">
        <Button type="button" variant="outline" onClick={() => {
          setSelected("");
          setEditing(!editing);
        }}>{editing ? "预览文档" : "编辑文档"}</Button>
        <Button type="button" variant="outline" onClick={download}>{changed ? "下载修订稿" : "下载 Markdown"}</Button>
        {saveOriginal && changed && <Button type="button" disabled={busy || !text.trim()} onClick={() => void perform(async () => {
          await saveOriginal(new File([text], filename, { type: "text/markdown" }));
        })}>保存修改</Button>}
        {saveCopy && changed && <Button type="button" disabled={busy || !text.trim() || savedText === text} onClick={() => void perform(async () => {
          await saveCopy(new File([text], copyName, { type: "text/markdown" }));
          setSavedText(text);
          setMessage("已保存为新资料，原件仍可查看。");
        })}>另存为新资料</Button>}
      </div>
      {editing ? <>
        <label>Markdown 源文<textarea rows={16} value={text} onChange={event => {
          setText(event.target.value);
          setChanged(true);
        }} /></label>
        <p className="mission-muted">关闭前可下载修订稿{saveCopy ? "或另存为新资料" : ""}。</p>
      </> : <>
        <div className="flex flex-wrap items-center gap-2" aria-label="阅读方式">
          {cards.length > 1 && <>
          <Button type="button" variant={cardMode ? "outline" : "default"} aria-pressed={!cardMode}
            onClick={() => { setCardMode(false); setRecallMode(false); moveCard(0); }}>全文阅读</Button>
          <Button type="button" variant={cardMode ? "default" : "outline"} aria-pressed={cardMode}
            onClick={() => { setCardMode(true); moveCard(0); }}>章节与题卡</Button>
          </>}
        </div>
        <div className={cards.length > 1 ? "markdown-reader-layout" : undefined}>
          {cards.length > 1 && <nav className="markdown-reader-outline" aria-label="本文目录">
            <strong>本文目录</strong>
            <ul>{[...chapters].map(([chapter, indices]) => <li key={chapter}>
              <button type="button" aria-current={cardMode && card?.chapter === chapter ? "location" : undefined}
                onClick={() => { setCardMode(true); moveCard(indices[0]); }}>{chapter}</button>
            </li>)}</ul>
          </nav>}
          <div className="markdown-reader-content">
        {cardMode && card && cards.length > 1 && <div className="mission-stack">
          <label>搜索本文考点<input type="search" value={keyword} onChange={event => setKeyword(event.target.value)} /></label>
          {keyword.trim() && <p aria-live="polite">{matchingCards.length ? `找到 ${matchingCards.length} 张，可在目录中跳转` : "没有找到匹配的章节或题卡"}</p>}
          <div className="flex flex-wrap items-center gap-3">
            <Button type="button" variant="outline" disabled={previousMatch === undefined} onClick={() => moveCard(previousMatch!)}>上一张</Button>
            <label>跳转章节或题卡<select value={matchingCards.includes(currentIndex) ? currentIndex : ""} onChange={event => moveCard(Number(event.target.value))}>
              {!matchingCards.includes(currentIndex) && <option value="" disabled>请选择匹配结果</option>}
              {[...chapters].map(([chapter, indices]) => <optgroup label={chapter} key={chapter}>
                {indices.map(index => <option value={index} key={index}>
                  {`${index + 1}. ${cards[index].chapter === cards[index].title ? chapter : `${chapter} · ${cards[index].title}`}`}
                </option>)}
              </optgroup>)}
            </select></label>
            <Button type="button" variant="outline" disabled={nextMatch === undefined} onClick={() => moveCard(nextMatch!)}>下一张</Button>
            <span aria-live="polite">{currentIndex + 1} / {cards.length}</span>
            {recallAvailable && <Button type="button" variant="outline" aria-pressed={recallMode}
              onClick={() => { setRecallMode(!recallMode); setAnswerVisible(false); setSelected(""); }}>记忆卡</Button>}
            {recallMode && recallAvailable && <Button type="button" variant="outline"
              onClick={() => { setAnswerVisible(!answerVisible); setSelected(""); }}>{answerVisible ? "隐藏答案" : "翻卡看答案"}</Button>}
          </div>
        </div>}
        <div className="markdown-reader-body" ref={preview} tabIndex={0} onMouseUp={captureSelection}
          onKeyUp={captureSelection} onTouchEnd={captureSelection}>
          <Markdown remarkPlugins={[remarkGfm]} skipHtml
            components={{
              img: ({ alt }) => <span>{alt ? `[图片：${alt}]` : "[图片]"}</span>,
              table: ({ children }) => <div className="markdown-reader-table" tabIndex={0}><table>{children}</table></div>,
            }}>
            {cardMode && card && cards.length > 1
              ? recallMode && recallAvailable && !answerVisible
                ? card.body.slice(0, answerStart).replace(/\s*✔/g, "")
                : card.body
              : text}
          </Markdown>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <ReadingNote filename={filename} excerpt={selected} />
          {selected && <Button type="button" variant="outline" onClick={() => askAboutSelection("请解释这段内容，并指出容易误解的地方。")}>用选中文字提问</Button>}
          {selected && <Button type="button" variant="outline" onClick={() => askAboutSelection("请面向考试解析所选考点，按概念、考试问法、易错辨析和一个例题讲解。说明哪些依据来自摘录，哪些属于补充。")}>解析选中考点</Button>}
          {!selected && <Button type="button" variant="outline" onClick={() => askAboutSelection("")}>就此资料提问</Button>}
          {selected && <Button type="button" variant="ghost" size="sm" onClick={() => setSelected("")}>清除摘录</Button>}
        </div>
        <p className="mission-muted">{selected ? `已摘录 ${selected.length} 字` : "选中文档里的文字后，可以摘录或向 AI 提问。"}</p>
          </div>
        </div>
      </>}
    </>}
    {message && <p role="status">{message}</p>}
  </section>;
}
