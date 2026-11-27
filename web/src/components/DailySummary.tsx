import { useState } from "react";
import { Modal } from "antd";
import { CalendarDays } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { useSpace } from "@/services/v0";
import { describeError } from "@/services/workbench";

type Draft = {
  career: string; exam: string; english: string; remarks: string;
  study_minutes: number | null; exercise_minutes: number | null; mood: string | null;
};
type Entry = Draft & { day: string; created_at: string; updated_at: string };
const empty: Draft = { career: "", exam: "", english: "", remarks: "", study_minutes: null, exercise_minutes: null, mood: null };
const moods = { great: "很棒", good: "不错", neutral: "平常", low: "低落", hard: "很累" };
const topics = [["career", "岗位学习"], ["exam", "考试学习"], ["english", "英语学习"]] as const;
const durations = [["study_minutes", "学习总时长"], ["exercise_minutes", "锻炼时长"]] as const;

export default function DailySummary({ timezone }: { timezone: string }) {
  const { api, base, workspaceId, userId } = useSpace();
  const cache = useQueryClient();
  const today = new Intl.DateTimeFormat("sv-SE", { timeZone: timezone, dateStyle: "short" }).format();
  const [selected, setSelected] = useState("");
  const day = selected || today;
  const [open, setOpen] = useState(false);
  const queryKey = ["daily-summary", workspaceId, userId, day];
  const url = `${base}/daily-summaries/${day}`;
  const entry = useQuery({
    queryKey,
    queryFn: async () => (await api.get<Entry | null>(url)).data,
  });
  const record = entry.data;
  const mood = record?.mood && moods[record.mood as keyof typeof moods];

  return <section className="praxis-panel daily-summary-card" aria-labelledby="daily-summary-title">
    <div>
      <h2 id="daily-summary-title"><CalendarDays size={20} aria-hidden="true" />每日总结</h2>
      <p className="mission-muted">{entry.isPending ? "正在读取记录…" : entry.isError ? "读取记录失败" : record
        ? [record.study_minutes != null && `学习 ${record.study_minutes} 分钟`, record.exercise_minutes != null && `锻炼 ${record.exercise_minutes} 分钟`, mood].filter(Boolean).join(" · ") || "已记录"
        : "这一天还没有总结"}</p>
    </div>
    <div className="daily-summary-actions">
      <label>查找日期 <input type="date" value={day} onChange={event => {
        if (event.target.value) setSelected(event.target.value);
      }} /></label>
      {day !== today && <Button variant="ghost" onClick={() => setSelected("")}>回到今天</Button>}
      {entry.isError ? <Button variant="outline" onClick={() => void entry.refetch()}>重试</Button> :
        <Button variant="outline" disabled={entry.isPending} onClick={() => setOpen(true)}>{record ? "查看或编辑" : "填写总结"}</Button>}
    </div>
    {open && <SummaryEditor key={`${workspaceId}:${userId}:${day}`} entry={record} day={day} timezone={timezone}
      close={() => setOpen(false)}
      save={async draft => {
        const { data } = await api.put<Entry>(url, draft);
        cache.setQueryData(queryKey, data);
      }} />}
  </section>;
}

function SummaryEditor({ entry, day, timezone, save, close }: {
  entry?: Entry | null; day: string; timezone: string; save: (draft: Draft) => Promise<void>; close: () => void;
}) {
  const [draft, setDraft] = useState<Draft>(() => {
    if (!entry) return empty;
    const { career, exam, english, remarks, study_minutes, exercise_minutes, mood } = entry;
    return { career, exam, english, remarks, study_minutes, exercise_minutes, mood };
  });
  const mutation = useMutation({ mutationFn: save, onSuccess: close });
  const hasContent = Object.values(draft).some(value => typeof value === "string" ? !!value.trim() : value !== null);
  const invalidDuration = (draft.study_minutes ?? 0) + (draft.exercise_minutes ?? 0) > 1440;
  const formatTime = (time: string) => new Date(time).toLocaleString("zh-CN", { timeZone: timezone, dateStyle: "short", timeStyle: "short" });
  return <Modal open title={`每日总结 · ${day}`} onCancel={close} footer={null}
    keyboard={!mutation.isPending} maskClosable={false} closable={!mutation.isPending} width={680}>
    <form className="daily-summary-form" onSubmit={event => {
      event.preventDefault();
      if (hasContent && !invalidDuration && !mutation.isPending) mutation.mutate(draft);
    }}>
      <fieldset disabled={mutation.isPending}>
        <div className="daily-summary-topics">
          {topics.map(([key, label]) => <label key={key}>{label}<textarea rows={2} maxLength={2000} value={draft[key]}
            onChange={event => setDraft(previous => ({ ...previous, [key]: event.target.value }))} /></label>)}
        </div>
        <div className="daily-summary-metrics">
          {durations.map(([key, label]) => <label key={key}>{label}（分钟）<input type="number" min={0} max={1440} step={1}
            value={draft[key] ?? ""} onChange={event => setDraft(previous => ({
              ...previous, [key]: event.target.value === "" ? null : event.target.valueAsNumber,
            }))} /></label>)}
          <label>情绪<select value={draft.mood ?? ""} onChange={event => setDraft(previous => ({ ...previous, mood: event.target.value || null }))}>
            <option value="">未选择</option>
            {Object.entries(moods).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select></label>
        </div>
        <label>备注<textarea rows={2} maxLength={2000} value={draft.remarks}
          onChange={event => setDraft(previous => ({ ...previous, remarks: event.target.value }))} /></label>
      </fieldset>
      {entry && <p className="mission-muted">创建于 <time dateTime={entry.created_at}>{formatTime(entry.created_at)}</time>
        {" · 更新于 "}<time dateTime={entry.updated_at}>{formatTime(entry.updated_at)}</time></p>}
      {invalidDuration && <p role="alert">学习与锻炼合计不能超过 24 小时。</p>}
      {mutation.error && <p role="alert">{describeError(mutation.error)}</p>}
      <div className="daily-summary-actions">
        <Button type="button" variant="outline" disabled={mutation.isPending} onClick={close}>取消</Button>
        <Button type="submit" disabled={!hasContent || invalidDuration || mutation.isPending}>{mutation.isPending ? "保存中…" : "保存总结"}</Button>
      </div>
    </form>
  </Modal>;
}
