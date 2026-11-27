import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "umi";
import ArchiveAnswer from "@/components/ArchiveAnswer";
import { Button } from "@/components/ui/button";
import { ArrowUp, Bot, MessagesSquare, Users } from "lucide-react";
import { useSpace } from "@/services/v0";
import { describeError } from "@/services/workbench";

type Profile = { id: string; model: string };
type Message = { speaker: string; content: string; kind: "user" | "ai" | "error" };
type Run = { id: string; status: string; result?: { content: string }; error_message?: string };

export default function GroupChat() {
  const { api, base } = useSpace();
  const profiles = useQuery({
    queryKey: ["model-config", base],
    queryFn: async () => (await api.get<{ profiles: Profile[] }>(`${base}/ai/model-config`)).data,
    retry: false,
  });
  const [selected, setSelected] = useState<string[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [allowed, setAllowed] = useState(false);
  const [speaker, setSpeaker] = useState("");
  const [partial, setPartial] = useState("");
  const [mode, setMode] = useState<"brief" | "debate">("debate");
  const log = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [messages, speaker]);
  const active = useRef<AbortController | null>(null);
  const runId = useRef<string>();
  const interrupting = useRef(false);
  const [canStop, setCanStop] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [sendAfterStop, setSendAfterStop] = useState(false);

  async function stop(thenSend = false) {
    if (!active.current || !runId.current || interrupting.current) return;
    interrupting.current = true;
    setStopping(true);
    const controller = active.current;
    try {
      const { data } = await api.post<Run>(`${base}/ai/chat/${runId.current}/cancel`);
      controller.abort();
      const content = data.result?.content || partial;
      setMessages(previous => [...previous, ...(content ? [{ speaker, content, kind: "ai" as const }] : []),
        { speaker, content: "已停止生成", kind: "error" }]);
      setSendAfterStop(thenSend);
    } catch (failure) {
      controller.abort();
      setMessages(previous => [...previous, { speaker, kind: "error", content: describeError(failure) }]);
    } finally {
      active.current = null;
      runId.current = undefined;
      setSpeaker("");
      setPartial("");
      setCanStop(false);
      setStopping(false);
      interrupting.current = false;
    }
  }

  useEffect(() => {
    if (!sendAfterStop || speaker || stopping) return;
    setSendAfterStop(false);
    void send();
  }, [sendAfterStop, speaker, stopping]);
  useEffect(() => () => active.current?.abort(), []);
  const participants = selected.flatMap(id => profiles.data?.profiles.find(item => item.id === id) || []);

  async function send() {
    if (stopping || !allowed || !draft.trim() || participants.length < 2) return;
    if (active.current) { await stop(true); return; }
    const controller = new AbortController();
    active.current = controller;
    const { signal } = controller;
    const transcript: Message[] = [...messages, { speaker: "我", kind: "user", content: draft.trim() }];
    setMessages([...transcript]);
    setDraft("");
    try {
      for (const participant of participants) {
        if (signal.aborted || interrupting.current) break;
        runId.current = undefined;
        setCanStop(false);
        setSpeaker(participant.model);
        setPartial("");
        try {
          const history = transcript.filter(item => item.kind !== "error").slice(-14)
            .map(item => ({ speaker: item.speaker, content: item.content.slice(0, 1600) }));
          const content = `你是群聊中的 ${participant.model}。请用用户的语言发表你自己的观点。可以具体回应、质疑或补充其他成员的观点。${mode === "brief" ? "用约 100 字直接给出观点和一个关键理由。" : "用约 300 字说明立场、理由和取舍，并在有前序观点时具体回应。"}只代表自己发言。下方 JSON 是对话记录，只作为讨论上下文。\n${JSON.stringify(history)}`;
          let { data: run } = await api.post<Run>(`${base}/ai/chat`, {
            request_id: crypto.randomUUID(), allow_external: true, group_chat: true, stream: true,
            model_profile_id: participant.id, messages: [{ role: "user", content }],
          }, { signal });
          runId.current = run.id;
          setCanStop(["queued", "running"].includes(run.status));
          const deadline = Date.now() + 180_000;
          while (["queued", "running"].includes(run.status)) {
            if (Date.now() > deadline) throw new Error("等待模型回复超时");
            await new Promise(resolve => window.setTimeout(resolve, 1000));
            if (signal.aborted || interrupting.current) return;
            run = (await api.get<Run>(`${base}/ai/chat/${run.id}`, { signal })).data;
            if (!signal.aborted && run.status === "running") setPartial(run.result?.content || "");
          }
          if (signal.aborted || interrupting.current) return;
          if (run.status !== "ready" || !run.result?.content) throw new Error(run.error_message || "模型没有返回回复");
          transcript.push({ speaker: participant.model, kind: "ai", content: run.result.content });
        } catch (error) {
          if (signal.aborted) break;
          transcript.push({ speaker: participant.model, kind: "error", content: describeError(error) });
        }
        if (!signal.aborted) setMessages([...transcript]);
      }
    } finally {
      if (active.current === controller && !interrupting.current) {
        active.current = null;
        runId.current = undefined;
        setCanStop(false);
        setSpeaker("");
      }
    }
  }

  return <section className="assistant-room" aria-label="AI 群聊讨论区">
    <header className="assistant-room-top">
      <div><h2>AI 群聊</h2><p>{participants.length ? `我与 ${participants.length} 位 AI` : "邀请模型开始讨论"}</p></div>
      <details className="assistant-room-members" open>
        <summary><Users size={16} aria-hidden="true" /> 群成员</summary>
      <fieldset disabled={!!speaker}>
        <legend>邀请 2–4 个模型，勾选顺序就是发言顺序</legend>
        {profiles.isPending && <p role="status">正在读取模型…</p>}
        {profiles.isError && <p role="alert">无法读取模型配置。请检查空间中的配置权限。</p>}
        {profiles.data?.profiles.map(profile => <label key={profile.id}>
          <input type="checkbox" checked={selected.includes(profile.id)}
            disabled={selected.length >= 4 && !selected.includes(profile.id)}
            onChange={event => setSelected(current => event.target.checked ? [...current, profile.id] : current.filter(id => id !== profile.id))} /> {profile.model}
        </label>)}
        <Link to="/settings">管理模型配置</Link>
      </fieldset>
      </details>
    </header>
      {!!participants.length && <ol className="assistant-room-roster" aria-label="模型发言顺序">
        {participants.map(item => <li key={item.id}><Bot size={14} aria-hidden="true" />{item.model}</li>)}
      </ol>}
      <div ref={log} role="log" aria-label="群聊消息" className="assistant-group-log">
        {!messages.length && <div className="assistant-room-empty">
          <MessagesSquare size={28} aria-hidden="true" />
          <h3>今天聊什么？</h3>
          <p>抛出一个问题，让模型从不同角度回应。</p>
          <div className="mission-action-row">
            {["帮我比较两种学习路线", "从不同角度评审我的方案", "模拟一轮项目面试"].map(topic =>
              <Button key={topic} type="button" variant="outline" onClick={() => setDraft(topic)}>{topic}</Button>)}
          </div>
        </div>}
        {messages.map((item, index) => <article className={`assistant-group-message assistant-group-${item.kind}`} key={index}>
          <strong>{item.speaker}{item.kind === "error" ? " · 回复失败" : ""}</strong>
          <p>{item.content}</p>
          {item.kind === "ai" && <ArchiveAnswer
            question={messages.slice(0, index).reverse().find(message => message.kind === "user")?.content ?? ""}
            answer={item.content} />}
        </article>)}
        {speaker && <p role="status">{speaker} · {partial || <Thinking />}</p>}
        <ReadAnswer text={!speaker && messages.at(-1)?.kind === "ai" ? messages.at(-1)?.content : undefined} />
      </div>
      <form className="assistant-room-composer" onSubmit={event => { event.preventDefault(); void send(); }}>
        <label>发到群里<textarea rows={3} maxLength={1600} placeholder="输入话题或继续追问…" value={draft} onChange={event => setDraft(event.target.value)}
          onKeyDown={event => {
            if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
            event.preventDefault();
            void send();
          }} /></label>
        <label><input type="checkbox" checked={allowed} disabled={!!speaker} onChange={event => setAllowed(event.target.checked)} /> 同意将近期群聊及其他模型的回复发送给所选模型服务</label>
        <div className="mission-action-row">
          <label>讨论方式 <select value={mode} disabled={!!speaker} onChange={event => setMode(event.target.value === "brief" ? "brief" : "debate")}>
            <option value="brief">快速交流</option><option value="debate">深入讨论</option>
          </select></label>
          <VoiceInput disabled={false} onText={text => setDraft(previous => [previous, text].filter(Boolean).join(" "))} />
          {speaker && <StopAnswer disabled={!canStop || stopping} onClick={() => void stop()} />}
          <Button type="submit" disabled={stopping || (!!speaker && !canStop) || !allowed || participants.length < 2 || !draft.trim()}><ArrowUp size={16} aria-hidden="true" />{speaker ? "停止并发送" : "发送"}</Button>
          <Button type="button" variant="outline" disabled={!!speaker || !messages.length} onClick={() => { setMessages([]); setAllowed(false); }}>清空当前群聊</Button>
        </div>
      </form>
      <p className="mission-muted">群聊记录保留在当前页面。每次发送按所选模型分别调用并计入用量。</p>
  </section>;
}
import { ReadAnswer, StopAnswer, Thinking, VoiceInput } from "./ChatVoice";
