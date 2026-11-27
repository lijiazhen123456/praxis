import { createContext, useContext, useEffect, useRef, useState, type PointerEvent, type ReactNode } from "react";
import { Input } from "antd";
import { Link } from "umi";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { GripHorizontal, NotebookPen, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useSpace } from "@/services/v0";
import { describeError } from "@/services/workbench";

const NoteContext = createContext<(filename?: string, excerpt?: string) => void>(() => {});

export default function ReadingNote({ filename, excerpt }: { filename: string; excerpt?: string }) {
  const show = useContext(NoteContext);
  return <Button variant="outline" type="button" onClick={() => show(filename, excerpt)}>
    {excerpt ? "将选中文字加入笔记" : "打开笔记窗口"}
  </Button>;
}

export function ReadingNoteProvider({ children }: { children: ReactNode }) {
  const { api, base, workspaceId } = useSpace();
  const cache = useQueryClient();
  const [open, setOpen] = useState(false);
  const [saved, setSaved] = useState(false);
  const [draft, setDraft] = useState({ title: "", content: "" });
  const [position, setPosition] = useState<{ x: number; y: number }>();
  const panel = useRef<HTMLElement>(null);
  const drag = useRef<{ x: number; y: number } | null>(null);
  useEffect(() => {
    const resetPosition = () => setPosition(undefined);
    window.addEventListener("resize", resetPosition);
    return () => window.removeEventListener("resize", resetPosition);
  }, []);
  const save = useMutation({
    mutationFn: (note: typeof draft) => api.post(`${base}/notes`, {
      kind: "笔记", title: note.title.trim(), content: note.content.trim(), task_id: null,
    }),
    onSuccess: () => {
      setSaved(true);
      setDraft({ title: "", content: "" });
      void cache.invalidateQueries({ queryKey: ["artifacts", workspaceId] });
    },
  });

  function show(filename?: string, excerpt?: string) {
    setOpen(true);
    if (save.isPending || !filename) return;
    setSaved(false);
    setDraft(previous => ({
      title: previous.title || filename.slice(0, 90),
      content: excerpt
        ? [previous.content, `资料：${filename}\n${excerpt}`].filter(Boolean).join("\n\n").slice(0, 5000)
        : previous.content,
    }));
  }

  function beginDrag(event: PointerEvent<HTMLDivElement>) {
    if (event.button !== 0 || !panel.current) return;
    const bounds = panel.current.getBoundingClientRect();
    drag.current = { x: event.clientX - bounds.left, y: event.clientY - bounds.top };
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  function moveDrag(event: PointerEvent<HTMLDivElement>) {
    if (!drag.current || !panel.current) return;
    const bounds = panel.current.getBoundingClientRect();
    setPosition({
      x: Math.max(0, Math.min(window.innerWidth - bounds.width, event.clientX - drag.current.x)),
      y: Math.max(0, Math.min(window.innerHeight - bounds.height, event.clientY - drag.current.y)),
    });
  }

  return <NoteContext.Provider value={show}>
    {children}
    <Button className="reading-note-trigger" variant="outline" onClick={() => show()}><NotebookPen />笔记</Button>
    {open && <section ref={panel} className="reading-note-window" role="dialog" aria-label="阅读笔记"
      style={position ? { left: position.x, top: position.y, bottom: "auto", right: "auto" } : undefined}>
      <header className="reading-note-header">
        <div className="reading-note-handle" onPointerDown={beginDrag} onPointerMove={moveDrag}
          onLostPointerCapture={() => { drag.current = null; }}>
          <GripHorizontal size={16} />阅读笔记
        </div>
        <Button variant="ghost" size="icon" aria-label="收起笔记" onClick={() => setOpen(false)}><X /></Button>
      </header>
      <form className="reading-note-form" onSubmit={event => {
        event.preventDefault();
        if (!save.isPending && draft.title.trim() && draft.content.trim()) save.mutate(draft);
      }}>
        <label>标题<Input maxLength={90} value={draft.title} disabled={save.isPending}
          onChange={event => { setSaved(false); setDraft({ ...draft, title: event.target.value }); }} /></label>
        <label>笔记正文<Input.TextArea rows={6} maxLength={5000} showCount value={draft.content}
          disabled={save.isPending} placeholder="粘贴资料摘录，或写下你的理解"
          onChange={event => { setSaved(false); setDraft({ ...draft, content: event.target.value }); }} /></label>
        {save.isError && <p role="alert" className="mission-error">{describeError(save.error)}</p>}
        <div className="learning-pdf-actions">
          <Button type="submit" disabled={save.isPending || !draft.title.trim() || !draft.content.trim()}>保存笔记</Button>
          {saved && <span role="status">已保存到 <Link to="/evidence">笔记与提问</Link></span>}
        </div>
      </form>
    </section>}
  </NoteContext.Provider>;
}
