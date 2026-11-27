import { ArchiveDateFilter, inArchiveRange, useArchivePage, type ArchiveRange } from "@/components/ArchiveControls";
import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useLocation } from "umi";
import {
  ArrowLeft,
  Check,
  FileQuestion,
  NotebookPen,
  PencilLine,
} from "lucide-react";
import { allTasks, useSpace } from "@/services/v0";
import { describeError } from "@/services/workbench";
import { Button } from "@/components/ui/button";

type Note = {
  id: string;
  title: string;
  summary: string;
  created_at: string;
  revision: number;
  uri?: string;
};
type Association = { task_id: string; artifact_version_id: string };
type Draft = { kind: string; title: string; content: string };
const kinds = ["笔记", "随笔", "提问"];

export default function Notes() {
  const { api, base, workspaceId } = useSpace();
  const location = useLocation();
  const incoming = (location.state as { noteDraft?: Draft } | null)?.noteDraft;
  const [taskId, setTaskId] = useState(
    new URLSearchParams(location.search).get("task_id") ?? "",
  );
  const [draft, setDraft] = useState<Draft>({
    kind: kinds.includes(incoming?.kind ?? "") ? incoming!.kind : "笔记",
    title: typeof incoming?.title === "string" ? incoming.title : "",
    content: typeof incoming?.content === "string" ? incoming.content : "",
  });
  const [noteRange, setNoteRange] = useState<ArchiveRange>("all");
  const [noteSearch, setNoteSearch] = useState("");
  const [filter, setFilter] = useState("全部");
  const cache = useQueryClient();
  const tasks = useQuery({
    queryKey: ["task-options", workspaceId],
    queryFn: () => allTasks(api, base),
  });
  const records = useQuery({
    queryKey: ["artifacts", workspaceId],
    queryFn: async () => (await api.get<Note[]>(`${base}/artifacts`)).data,
  });
  const associations = useQuery({
    queryKey: ["evidence", workspaceId],
    queryFn: async () =>
      (await api.get<Association[]>(`${base}/evidence`)).data,
  });
  const save = useMutation({
    mutationFn: async () =>
      api.post(`${base}/notes`, {
        kind: draft.kind,
        title: draft.title.trim(),
        content: draft.content.trim(),
        task_id: taskId || null,
      }),
    onSuccess: async () => {
      setDraft({ kind: "笔记", title: "", content: "" });
      await cache.invalidateQueries({ queryKey: ["artifacts", workspaceId] });
      await cache.invalidateQueries({ queryKey: ["evidence", workspaceId] });
      await cache.invalidateQueries({
        queryKey: ["task-evidence", workspaceId],
      });
    },
  });
  const ids = new Set(
    associations.data
      ?.filter((item) => item.task_id === taskId)
      .map((item) => item.artifact_version_id),
  );
  const notes =
    records.data?.filter(
      (item) =>
        (!taskId || ids.has(item.id)) &&
        (filter === "全部" || item.title.startsWith(`[${filter}]`)) &&
        inArchiveRange(item.created_at, noteRange) &&
        `${item.title} ${item.summary}`.toLowerCase().includes(noteSearch.trim().toLowerCase()),
    ) ?? [];
  const notePage = useArchivePage(notes, JSON.stringify([workspaceId, taskId, filter, noteRange, noteSearch]));
  const error =
    save.error || records.error || tasks.error || associations.error;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (draft.title.trim() && draft.content.trim() && !save.isPending)
      save.mutate();
  }
  return (
    <div className="space-y-7">
      <header className="loop-header">
        <div className="loop-header-copy">
          <h1>笔记与提问</h1>
          <p className="loop-subtitle">记录资料摘录、自己的理解和待澄清的问题。</p>
        </div>
      </header>
      {error && (
        <p
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800"
        >
          {describeError(error)}
        </p>
      )}
      {save.isSuccess && (
        <p
          role="status"
          className="flex items-center gap-2 text-sm text-primary"
        >
          <Check size={16} />
          记录已保存
        </p>
      )}
      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1.25fr)_minmax(300px,1fr)]">
        <section className="rounded-2xl border border-border bg-card p-6">
          <form onSubmit={submit} className="space-y-5">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <PencilLine size={17} />
              <h2>记录学习与思考</h2>
            </div>
            <div className="flex flex-wrap gap-2" aria-label="记录类型">
              {kinds.map((kind) => (
                <Button
                  key={kind}
                  type="button"
                  size="sm"
                  variant={draft.kind === kind ? "secondary" : "ghost"}
                  aria-pressed={draft.kind === kind}
                  onClick={() => setDraft({ ...draft, kind })}
                >
                  {kind}
                </Button>
              ))}
            </div>
            <label className="grid gap-2 text-xs text-muted-foreground">
              关联任务（可选）
              <select
                aria-label="关联任务"
                value={taskId}
                onChange={(event) => setTaskId(event.target.value)}
              >
                <option value="">独立记录</option>
                {tasks.data?.map((task) => (
                  <option key={task.id} value={task.id}>
                    {task.title}
                  </option>
                ))}
              </select>
            </label>
            <label className="grid gap-2 text-xs text-muted-foreground">
              标题
              <input
                required
                maxLength={90}
                value={draft.title}
                onChange={(event) =>
                  setDraft({ ...draft, title: event.target.value })
                }
                placeholder="一个值得留下的想法"
              />
            </label>
            <label className="grid gap-2 text-xs text-muted-foreground">
              正文
              <textarea
                required
                rows={11}
                maxLength={5000}
                value={draft.content}
                onChange={(event) =>
                  setDraft({ ...draft, content: event.target.value })
                }
                placeholder={
                  draft.kind === "提问"
                    ? "你想解决什么？尝试过什么？还卡在哪里？"
                    : "用自己的话解释，写下过程、判断和仍有疑问的地方。"
                }
              />
            </label>
            <div className="flex items-center justify-between gap-3">
              <span className="text-xs text-muted-foreground">
                {draft.content.length} / 5000
              </span>
              <Button
                type="submit"
                disabled={
                  save.isPending || !draft.title.trim() || !draft.content.trim()
                }
              >
                {save.isPending ? "正在保存…" : "保存记录"}
                <NotebookPen />
              </Button>
            </div>
          </form>
        </section>
        <section>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold">学习记录</h2>
            <select
              aria-label="筛选记录类型"
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
              className="text-xs"
            >
              {["全部", ...kinds].map((kind) => (
                <option key={kind}>{kind}</option>
              ))}
            </select>
          </div>
          <div className="dk-study-filters">
            <ArchiveDateFilter value={noteRange} onChange={setNoteRange} label="记录日期" />
            <label>搜索学习记录<input type="search" value={noteSearch} onChange={event => setNoteSearch(event.target.value)} /></label>
          </div>
          {records.isPending ? (
            <p
              role="status"
              className="rounded-xl bg-secondary p-5 text-sm text-muted-foreground"
            >
              正在读取记录…
            </p>
          ) : notes.length ? (
            <div className="space-y-3">
              {notePage.controls}
              {notePage.entries.map((note) => (
                <article
                  key={note.id}
                  className="rounded-xl border border-border bg-card p-5"
                >
                  <h3 className="text-sm font-medium">{note.title}</h3>
                  <p className="mt-3 whitespace-pre-wrap break-words text-sm leading-7 text-muted-foreground">
                    {note.summary}
                  </p>
                  <p className="mt-4 text-xs text-muted-foreground">
                    {new Date(note.created_at).toLocaleDateString("zh-CN")} · v
                    {note.revision}
                  </p>
                  <Button asChild variant="ghost" className="mt-2">
                    <Link to="/assistant" state={{ category: "notes", questionDraft: `请围绕这条学习记录解答疑问，区分已知事实和待验证信息，并给出一个可操作的练习。\n标题：${note.title}\n内容：${note.summary}` }}>带入智能问答</Link>
                  </Button>
                  {note.uri && (
                    <a
                      className="mt-2 inline-block text-xs text-primary"
                      href={note.uri}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      打开原记录链接 ↗
                    </a>
                  )}
                </article>
              ))}
            </div>
          ) : (
            <div className="rounded-xl border border-dashed border-border p-8 text-center">
              <FileQuestion
                className="mx-auto mb-3 text-muted-foreground"
                size={26}
              />
              <p className="text-sm text-muted-foreground">
                {records.data?.length ? "没有符合条件的学习记录。" : "还没有记录，写下第一条笔记或问题。"}
              </p>
            </div>
          )}
        </section>
      </div>
      {taskId && (
        <Button asChild variant="ghost">
          <Link to={`/tasks?task_id=${encodeURIComponent(taskId)}`}>
            <ArrowLeft />
            返回任务继续实践
          </Link>
        </Button>
      )}
    </div>
  );
}
