import { ArchiveDateFilter, inArchiveRange, useArchivePage, useArchiveValue, type ArchiveRange } from "@/components/ArchiveControls";
import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowUpRight,
  Check,
  History,
  Loader2,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import { useSpace } from "@/services/v0";
import { useMission, type Mission } from "@/contexts/missions";
import { Panel } from "@/components/MissionKit";
import { Button } from "@/components/ui/button";
import { describeError } from "@/services/workbench";
export function TravelCloud() {
  const { api, base, workspaceId } = useSpace();
  const cache = useQueryClient();
  const { mission, update } = useMission("travel");
  const initial = useRef(JSON.stringify(mission));
  const loaded = useRef(false);
  const [message, setMessage] = useState("");
  const state = useQuery({
    queryKey: ["travel-cloud", workspaceId],
    queryFn: async () =>
      (
        await api.get<{ version: number; state: Partial<Mission> | null }>(
          `${base}/travel/state`,
        )
      ).data,
    refetchOnWindowFocus: false,
  });
  useEffect(() => {
    if (state.data && !loaded.current) {
      loaded.current = true;
      if (state.data.state) {
        if (JSON.stringify(mission) === initial.current) {
          update("travel", state.data.state);
          setMessage("已读取云端进度，本机后续修改请点击保存。");
        } else setMessage("检测到本机新编辑，未自动覆盖；可手动读取云端版本。");
      }
    }
  }, [state.data]);
  const save = useMutation({
    mutationFn: async () => {
      const { materials, jobs, ...payload } = mission;
      return (
        await api.put(`${base}/travel/state`, {
          expected_version: state.data!.version,
          state: { ...payload, kind: "travel" },
        })
      ).data;
    },
    onSuccess: (data) => {
      cache.setQueryData(["travel-cloud", workspaceId], data);
      setMessage("云端进度已保存。");
    },
    onError: (e) => setMessage(describeError(e)),
  });
  return (
    <div className="travel-cloud">
      <div>
        <strong>我的英语学习进度</strong>
        <p>本机自动保存；云端保存后可在同一用户空间恢复。录音不会上传。</p>
        {state.isError && (
          <p className="mission-error">云端读取失败，本机练习仍可用。</p>
        )}
        {message && <p role="status">{message}</p>}
      </div>
      <div className="mission-action-row">
        <Button
          size="sm"
          variant="outline"
          disabled={!state.data?.state || save.isPending}
          onClick={() => {
            if (state.data?.state) {
              update("travel", state.data.state);
              setMessage("已用读取的云端版本恢复本机进度。");
            }
          }}
        >
          读取云端版本
        </Button>
        <Button
          size="sm"
          disabled={!state.data || save.isPending}
          onClick={() => save.mutate()}
        >
          <Check />
          保存云端进度
        </Button>
        {state.isError && (
          <Button size="sm" variant="ghost" onClick={() => state.refetch()}>
            重试读取
          </Button>
        )}
      </div>
    </div>
  );
}

type Feed = {
  status: string;
  source: string;
  source_url: string;
  fetched_at: string | null;
  added_count?: number;
  items: {
    title: string;
    url: string;
    published_at: string | null;
    audio_url: string | null;
    category?: string;
  }[];
};
export function EnglishWeekly() {
  const { api, base, workspaceId, userId } = useSpace();
  const cache = useQueryClient();
  const [range, setRange] = useState<ArchiveRange>("all");
  const [reading, setReading] = useState("all");
  const player = useRef<HTMLDivElement>(null);
  const [activeUrl, setActiveUrl] = useState<string>();
  const [progress, setProgress] = useArchiveValue<{
    entries: Record<string, { done: boolean; seconds: number }>;
    last?: string;
  }>(`praxis.weekly.progress.${userId ?? "local"}.${workspaceId}`, { entries: {} });
  const [historyOpen, setHistoryOpen] = useState(false);
  const [sort, setSort] = useState<"newest" | "oldest">("newest");
  const [section, setSection] = useState("");
  const feed = useQuery({
    queryKey: ["english-weekly", workspaceId],
    queryFn: async () =>
      (await api.get<Feed>(`${base}/travel/weekly`, { timeout: 20000 })).data,
    staleTime: 900000,
    retry: false,
  });
  const refresh = useMutation({
    mutationFn: async (backfill: boolean) =>
      (
        await api.post<Feed>(`${base}/travel/weekly/refresh`, undefined, {
          timeout: 20000,
          params: backfill ? { backfill: true } : undefined,
        })
      ).data,
    onSuccess: (data) => cache.setQueryData(["english-weekly", workspaceId], data),
  });
  const items = feed.data?.items ?? [];
  const categoryOf = (item: Feed["items"][number]) => item.category || (item.audio_url ? "节目音频" : "文章阅读");
  const categories = [...new Set(items.map(categoryOf))].sort();
  const dateValue = (value: string | null) => value ? Date.parse(value) || 0 : 0;
  const visible = items.filter(item =>
    (!section || section === categoryOf(item))
    && inArchiveRange(item.published_at, range)
    && (reading === "all" || !!progress.entries[item.url]?.done === (reading === "read"))
  ).sort((a, b) => {
    const first = dateValue(a.published_at), second = dateValue(b.published_at);
    if (!first || !second) return Number(!first) - Number(!second);
    return sort === "newest" ? second - first : first - second;
  });
  const page = useArchivePage(visible, JSON.stringify([section, range, reading, sort]));
  const active = historyOpen ? items.find(item => item.url === activeUrl) : undefined;
  useEffect(() => { if (active) player.current?.scrollIntoView({ block: "nearest" }); }, [active?.url]);
  const last = items.find(item => item.url === progress.last && item.audio_url);
  const read = items.filter(item => progress.entries[item.url]?.done).length;

  function record(url: string, changes: { done?: boolean; seconds?: number }, resume = false) {
    setProgress({
      entries: {
        ...progress.entries,
        [url]: {
          done: changes.done ?? progress.entries[url]?.done ?? false,
          seconds: changes.seconds ?? progress.entries[url]?.seconds ?? 0,
        },
      },
      last: resume ? url : progress.last,
    });
  }

  return (
    <Panel
      eyebrow="LIVE SOURCE · ENGLISH AUDIO"
      title="最新英语音频与阅读入口"
      action={<div className="flex items-center gap-1">
        <Button
          size="icon"
          variant="ghost"
          aria-label="更新节目音频"
          title="更新节目音频"
          disabled={refresh.isPending}
          onClick={() => refresh.mutate(false)}
        >
          {refresh.isPending && !refresh.variables ? (
            <Loader2 className="animate-spin" />
          ) : (
            <RefreshCw />
          )}
        </Button>
        <Button variant="ghost" aria-expanded={historyOpen} aria-controls="english-weekly-history"
          onClick={() => setHistoryOpen(open => !open)}>
          <History />{historyOpen ? "收起历史" : "查看历史"}
        </Button>
      </div>}
    >
      <p className="mission-muted">
        BBC Learning English · 6 Minute English
        官方RSS。按来源实际发布时间展示，不把获取时间当作发布日。
      </p>
      {feed.isPending && <p role="status">正在读取已保存的节目……</p>}
      {feed.data?.fetched_at && <p className="mission-muted">
        上次更新 {new Date(feed.data.fetched_at).toLocaleString("zh-CN")}
      </p>}
      {feed.data?.status === "empty" && <p className="mission-muted">暂无节目，点击右上角刷新图标获取。</p>}
      {refresh.data?.status === "ready" && <p role="status" className="mission-muted">
        {refresh.data.added_count ? `新增 ${refresh.data.added_count} 期` : "已更新，暂无新增节目"}
      </p>}
      {(feed.isError ||
        refresh.isError ||
        feed.data?.status === "unavailable") && (
        <p className="mission-error">
          当前无法更新来源，仍可使用下方学习入口和自编练习。
        </p>
      )}
      {feed.data?.status === "stale" && (
        <p className="mission-note">当前显示上次成功更新的内容。</p>
      )}
      {items.length > 0 && <div className="mission-action-row">
        <span>已读 {read} / {items.length} · 未读 {items.length - read}</span>
        <progress aria-label="周刊阅读进度" value={read} max={items.length} />
        {last && <Button variant="outline" onClick={() => { setHistoryOpen(true); setActiveUrl(last.url); }}>
          继续收听 · {last.title}
        </Button>}
      </div>}
      <section id="english-weekly-history" hidden={!historyOpen} aria-label="节目历史">
        {historyOpen && <>
          <Button variant="outline" disabled={refresh.isPending} onClick={() => refresh.mutate(true)}>
            {refresh.isPending && refresh.variables && <Loader2 className="animate-spin" />}补齐历史节目
          </Button>
          {items.length > 0 && <div className="dk-study-filters">
            <label>栏目<select value={section} onChange={event => setSection(event.target.value)}>
              <option value="">全部栏目</option>
              {categories.map(name => <option key={name}>{name}</option>)}
            </select></label>
            <label>发布日期<select value={sort} onChange={event => setSort(event.target.value === "oldest" ? "oldest" : "newest")}>
              <option value="newest">最新在前</option><option value="oldest">最早在前</option>
            </select></label>
            <ArchiveDateFilter value={range} onChange={setRange} />
            <label>阅读状态<select value={reading} onChange={event => setReading(event.target.value)}>
              <option value="all">全部状态</option><option value="unread">未读</option><option value="read">已读</option>
            </select></label>
          </div>}
          {active?.audio_url && <div ref={player} className="mission-note" aria-label="当前节目">
            <strong>{active.title}</strong>
            <audio key={active.url} controls preload="metadata" src={active.audio_url}
              onLoadedMetadata={event => {
                const seconds = progress.entries[active.url]?.seconds ?? 0;
                if (seconds > 0 && seconds < event.currentTarget.duration) event.currentTarget.currentTime = seconds;
              }}
              onPlay={event => record(active.url, { seconds: event.currentTarget.currentTime }, true)}
              onTimeUpdate={event => {
                const seconds = Math.floor(event.currentTarget.currentTime);
                if (Math.abs(seconds - (progress.entries[active.url]?.seconds ?? 0)) >= 5) record(active.url, { seconds }, true);
              }}
              onPause={event => record(active.url, { seconds: event.currentTarget.currentTime }, true)}
              onEnded={() => record(active.url, { done: true, seconds: 0 }, true)} />
          </div>}
          {visible.length === 0 && <p>暂无符合条件的节目。</p>}
          <div className="english-weekly-columns">
            {categories.map(name => {
              const entries = page.entries.filter(item => categoryOf(item) === name);
              if (!entries.length) return null;
              return <section className="english-weekly-column" key={name} aria-label={name}>
                <h3>{name}</h3>
                {entries.map(item => <article key={item.url}>
                  <div className="flex flex-wrap items-center gap-2">
                    <a className="mission-external" href={item.url} target="_blank" rel="noreferrer">
                      {item.title}<ArrowUpRight size={13} />
                    </a>
                    <small>{item.published_at ? new Date(item.published_at).toLocaleDateString("zh-CN") : "来源未注明日期"}</small>
                    <small>{progress.entries[item.url]?.done ? "已读" : "未读"}</small>
                  </div>
                  <div className="mission-action-row">
                    {item.audio_url && <Button variant="outline" size="sm" onClick={() => setActiveUrl(item.url)}>
                      {progress.entries[item.url]?.seconds ? "续听音频" : "打开音频"}
                    </Button>}
                    <Button variant="ghost" size="sm" onClick={() => record(item.url, { done: !progress.entries[item.url]?.done })}>
                      {progress.entries[item.url]?.done ? "标为未读" : "标为已读"}
                    </Button>
                  </div>
                </article>)}
              </section>;
            })}
          </div>
          {page.controls}
        </>}
      </section>
    </Panel>
  );
}

type Run = {
  id: string;
  status: string;
  answer: string;
  scene: string;
  error_message: string | null;
  result: {
    corrected_text: string;
    explanation: string;
    alternatives: string[];
    practice_tip: string;
  } | null;
};
export function ExpressionCoach({
  scene,
  context,
  answer,
}: {
  scene: string;
  context: string;
  answer: string;
}) {
  const { api, base, workspaceId } = useSpace();
  const cache = useQueryClient();
  const [consent, setConsent] = useState(false);
  const request = useRef<{ answer: string; id: string }>();
  const [error, setError] = useState("");
  const runs = useQuery({
    queryKey: ["travel-expression", workspaceId, scene],
    queryFn: async () =>
      (
        await api.get<Run[]>(`${base}/travel/expressions`, {
          params: { scene },
        })
      ).data,
    refetchInterval: (q) =>
      ["queued", "running"].includes(q.state.data?.[0]?.status || "")
        ? 1200
        : false,
  });
  const run = runs.data?.[0];
  const generate = useMutation({
    mutationFn: async () => {
      if (request.current?.answer !== answer)
        request.current = { answer, id: crypto.randomUUID() };
      return (
        await api.post<Run>(`${base}/travel/expressions`, {
          request_id: request.current.id,
          allow_external: consent,
          scene,
          context,
          answer,
        })
      ).data;
    },
    onSuccess: (data) => {
      request.current = undefined;
      cache.setQueryData<Run[]>(
        ["travel-expression", workspaceId, scene],
        (old) => [data, ...(old || []).filter((r) => r.id !== data.id)],
      );
      setError("");
    },
    onError: (e) => setError(describeError(e)),
  });
  return (
    <div className="mission-expression-feedback">
      <h3>AI 文本表达校对</h3>
      <p>
        仅发送当前情景与文字回答，不发送录音。使用已配置模型并计入预算；语音转写和发音评分仍未接入。
      </p>
      <label className="mission-inline-checkbox">
        <input
          type="checkbox"
          checked={consent}
          onChange={(e) => setConsent(e.target.checked)}
        />
        同意将情景与文字回答发送给模型
      </label>
      <Button
        className="mt-4"
        disabled={
          !answer.trim() ||
          answer.length > 4000 ||
          !consent ||
          generate.isPending ||
          ["queued", "running"].includes(run?.status || "")
        }
        onClick={() => generate.mutate()}
      >
        <Sparkles />
        AI校对当前表达
      </Button>
      {answer.length > 4000 && (
        <p className="mission-error">文本校对最多4000字，请精简回答。</p>
      )}
      {run && (
        <p className="mission-muted mt-3">
          校对状态：{run.status}
          {run.error_message && ` · ${run.error_message}`}
        </p>
      )}
      {error && (
        <p role="alert" className="mission-error">
          {error}
        </p>
      )}
      {run?.result && (
        <div className="mission-note mt-4">
          <div>
            {run.answer !== answer && (
              <strong>当前回答已修改，以下为上次反馈。</strong>
            )}
            <h3>{run.result.corrected_text}</h3>
            <p>{run.result.explanation}</p>
            {run.result.alternatives.map((x, i) => (
              <p key={i}>{x}</p>
            ))}
            <p>{run.result.practice_tip}</p>
          </div>
        </div>
      )}
    </div>
  );
}
