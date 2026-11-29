import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { Drawer } from "antd";
import { chatCategoryForPath, chatCategoryLabels, type ChatCategory } from "@/lib/chatCategory";
import { Folder, MessageSquare, Star } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { useLocation } from "umi";
import WorkspaceChat, { type ChatSnapshot } from "@/components/WorkspaceChat";
import { Button } from "@/components/ui/button";
import { useSpace } from "@/services/v0";
import { describeError } from "@/services/workbench";

const ChatContext = createContext<(prompt?: string, context?: string, planId?: string) => void>(() => {});
export const useSystemChat = () => useContext(ChatContext);

const DRAWER_WIDTH_KEY = "praxis.chat.drawerWidth";
function clampWidth(value: number) {
  const max = typeof window === "undefined" ? 960 : Math.max(360, window.innerWidth - 32);
  return Math.min(Math.max(Math.round(value), 380), max);
}
function readDrawerWidth() {
  try {
    const saved = Number(localStorage.getItem(DRAWER_WIDTH_KEY));
    if (Number.isFinite(saved) && saved > 0) return clampWidth(saved);
  } catch {
    /* 存储不可用时用默认宽度。 */
  }
  const viewport = typeof window === "undefined" ? 560 : window.innerWidth;
  return clampWidth(Math.min(viewport, 560));
}

function newChat(draft = ""): ChatSnapshot {
  return { draft, suggestedDraft: !!draft, history: [], allow: false, config: { base_url: "", model: "", api_key: "" } };
}

export default function SystemChat({ children, standalone = false, initialDraft = "", initialPlanId, initialCategory = "general" }: {
  children?: ReactNode;
  standalone?: boolean;
  initialDraft?: string;
  initialPlanId?: string;
  initialCategory?: ChatCategory;
}) {
  const { api, base, userId, workspaceId } = useSpace();
  const location = useLocation();
  const storageKey = `praxis.chat.favorites.${userId ?? "local"}.${workspaceId}`;
  function readFavorites(): string[] {
    try {
      const value: unknown = JSON.parse(localStorage.getItem(storageKey) ?? "[]");
      return Array.isArray(value) ? value.filter(item => typeof item === "string") : [];
    } catch {
      return [];
    }
  }
  const [favorites, setFavorites] = useState(readFavorites);
  const [drawerWidth, setDrawerWidth] = useState(readDrawerWidth);
  useEffect(() => {
    try {
      localStorage.setItem(DRAWER_WIDTH_KEY, String(drawerWidth));
    } catch {
      /* 存储不可用时只在本次会话生效。 */
    }
  }, [drawerWidth]);
  function startResize(event: React.PointerEvent<HTMLDivElement>) {
    event.preventDefault();
    const move = (moveEvent: PointerEvent) => setDrawerWidth(clampWidth(window.innerWidth - moveEvent.clientX));
    const stop = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", stop);
      document.body.style.userSelect = "";
    };
    document.body.style.userSelect = "none";
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", stop);
  }
  useEffect(() => {
    const sync = () => setFavorites(readFavorites());
    window.addEventListener(storageKey, sync);
    window.addEventListener("storage", sync);
    return () => {
      window.removeEventListener(storageKey, sync);
      window.removeEventListener("storage", sync);
    };
  }, [storageKey]);
  const [visible, setVisible] = useState(false);
  const [list, setList] = useState(false);
  const [historySearch, setHistorySearch] = useState("");
  const [onlyFavorites, setOnlyFavorites] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const restoreRequest = useRef(0);
  const [chat, setChat] = useState(() => ({ category: initialCategory, key: "initial", snapshot: newChat(initialDraft.slice(0, 6000)), context: "", planId: initialPlanId }));
  const conversations = useQuery({
    queryKey: ["system-conversations", userId, workspaceId],
    queryFn: async () => (await api.get<{ id: string; title: string; category?: ChatCategory }[]>(`${base}/ai/chat-conversations`)).data,
    enabled: list && (standalone || visible),
  });

  function show(prompt?: string, context = "", planId?: string) {
    if (prompt !== undefined) {
      restoreRequest.current++;
      setLoading(false);
      setChat({ category: standalone ? "general" : chatCategoryForPath(location.pathname), key: crypto.randomUUID(), snapshot: newChat(prompt), context, planId });
      if (!standalone) setList(false);
      setError("");
    }
    if (prompt === undefined && chat.key === "initial") {
      setChat(previous => ({ ...previous, key: crypto.randomUUID(), category: chatCategoryForPath(location.pathname) }));
    }
    setVisible(true);
  }

  async function restore(id: string, category: ChatCategory) {
    const request = ++restoreRequest.current;
    setLoading(true);
    setError("");
    try {
      const { data } = await api.get(`${base}/ai/chat-conversations/${id}`);
      if (request !== restoreRequest.current) return;
      setChat({
        category: data.category ?? category, key: crypto.randomUUID(), context: "", planId: initialPlanId,
        snapshot: {
          ...newChat(), history: data.history, conversationId: id, mode: standalone ? data.mode : "direct",
          current: { run: data.run, question: data.question, test: false },
        },
      });
      if (!standalone || !window.matchMedia("(min-width: 900px)").matches) setList(false);
    } catch (failure) {
      if (request === restoreRequest.current) setError(describeError(failure));
    } finally {
      if (request === restoreRequest.current) setLoading(false);
    }
  }

  function toggleFavorite(id: string) {
    const next = favorites.includes(id) ? favorites.filter(item => item !== id) : [...favorites, id];
    try {
      localStorage.setItem(storageKey, JSON.stringify(next));
      window.dispatchEvent(new Event(storageKey));
    } catch {
      setError("无法在此浏览器保存收藏。");
    }
  }

  const items = conversations.data?.filter(item => (!onlyFavorites || favorites.includes(item.id))
    && item.title.toLowerCase().includes(historySearch.trim().toLowerCase())) ?? [];
  const panel = <>
      <div className="system-chat-actions">
        <Button variant="outline" disabled={loading} onClick={() => show("")}>新对话</Button>
        <Button variant="outline" disabled={loading} aria-expanded={list} onClick={() => {
          setError("");
          setList(!list);
        }}>{list ? "收起历史对话" : "历史对话"}</Button>
      </div>
      {error && <p role="alert" className="mission-error">{error}</p>}
      <div className={standalone ? "system-chat-workspace" : undefined} data-history-open={list}>
      {list && <aside className="system-chat-history" aria-label="历史对话">
        <input type="search" aria-label="搜索对话标题" placeholder="搜索对话标题"
          value={historySearch} onChange={event => setHistorySearch(event.target.value)} />
        <Button variant="ghost" aria-pressed={onlyFavorites} onClick={() => setOnlyFavorites(!onlyFavorites)}>
          <Star />只看收藏
        </Button>
        {conversations.isError && <p role="alert">无法加载对话记录。</p>}
        {conversations.isPending && <p role="status">正在加载历史…</p>}
        {(Object.keys(chatCategoryLabels) as ChatCategory[]).map(category => {
          const entries = items.filter(item => (item.category ?? "general") === category);
          if (!entries.length) return null;
          return <details key={category} className="system-chat-history-group">
            <summary><Folder size={15} />{chatCategoryLabels[category]} <span>{entries.length}</span></summary>
            {entries.map(({ id, title }) => (
              <div className="system-chat-history-row" key={id}>
                <Button variant="ghost" disabled={loading} aria-current={chat.snapshot.conversationId === id}
                  onClick={() => void restore(id, category)} title={title}><span>{title}</span></Button>
                <Button variant="ghost" size="icon" aria-pressed={favorites.includes(id)}
                  aria-label={favorites.includes(id) ? `取消收藏 ${title}` : `收藏 ${title}`}
                  onClick={() => toggleFavorite(id)}>
                  <Star fill={favorites.includes(id) ? "currentColor" : "none"} />
                </Button>
              </div>
            ))}
          </details>;
        })}
        {conversations.data && !items.length &&
          <p>{historySearch.trim() ? "没有匹配的对话。" : onlyFavorites ? "暂无收藏对话。" : "暂无对话记录。"}</p>}
      </aside>}
      <div className="system-chat-active" hidden={!standalone && list}>
        {chat.context && <p className="mission-muted">发送时会附上资料摘录。</p>}
        <WorkspaceChat key={chat.key} snapshot={chat.snapshot} category={chat.category} contextText={chat.context} planId={chat.planId} simple hideHeading />
      </div>
      </div>
  </>;

  if (standalone) return panel;
  return <ChatContext.Provider value={show}>
    {children}
    {location.pathname !== "/assistant" && <Button className="system-chat-trigger" onClick={() => show()}><MessageSquare />智能问答</Button>}
    <Drawer title="智能问答" open={visible} onClose={() => setVisible(false)}
      width={drawerWidth} zIndex={1300} className="system-chat-drawer">
      <div className="system-chat-drawer-body">
        <div
          className="system-chat-resizer"
          role="separator"
          aria-orientation="vertical"
          aria-label="拖拽调整智能问答宽度"
          tabIndex={0}
          onPointerDown={startResize}
          onKeyDown={(event) => {
            if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
            event.preventDefault();
            const delta = event.key === "ArrowLeft" ? 40 : -40;
            setDrawerWidth(current => clampWidth(current + delta));
          }}
        />
        {panel}
      </div>
    </Drawer>
  </ChatContext.Provider>;
}
