import { useState } from "react";
import { Button } from "@/components/ui/button";

export function readArchive<T>(key: string, fallback: T): T {
  try {
    return JSON.parse(localStorage.getItem(key) ?? "null") ?? fallback;
  } catch {
    return fallback;
  }
}

export function writeArchive<T>(key: string, value: T) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
    return true;
  } catch {
    return false;
  }
}

export function useArchiveValue<T>(key: string, fallback: T) {
  const [state, setState] = useState(() => ({ key, value: readArchive(key, fallback) }));
  const value = state.key === key ? state.value : readArchive(key, fallback);
  function save(next: T) {
    const persisted = writeArchive(key, next);
    setState({ key, value: next });
    return persisted;
  }
  return [value, save] as const;
}

export type ArchiveRange = "all" | "week" | "month" | "unknown";
export function inArchiveRange(value: string | null | undefined, range: ArchiveRange) {
  if (range === "all") return true;
  const timestamp = value ? Date.parse(value) : NaN;
  if (range === "unknown") return !Number.isFinite(timestamp);
  const now = Date.now();
  const days = range === "week" ? 7 : 30;
  return timestamp <= now && timestamp >= now - days * 86400000;
}

export function ArchiveDateFilter({ value, onChange, label = "时间范围" }: {
  value: ArchiveRange;
  onChange: (range: ArchiveRange) => void;
  label?: string;
}) {
  return <label>{label}<select value={value} onChange={event => onChange(event.target.value as ArchiveRange)}>
    <option value="all">全部时间</option>
    <option value="week">最近 7 天</option>
    <option value="month">最近 30 天</option>
    <option value="unknown">日期未知</option>
  </select></label>;
}

export function useArchivePage<T>(items: T[], scope: string, size = 10) {
  const [position, setPosition] = useState({ scope, index: 0 });
  const last = Math.max(0, Math.ceil(items.length / size) - 1);
  const index = position.scope === scope ? Math.min(position.index, last) : 0;
  return {
    entries: items.slice(index * size, (index + 1) * size),
    controls: last > 0 && <nav className="mission-action-row" aria-label="档案分页">
      <Button variant="outline" disabled={!index} onClick={() => setPosition({ scope, index: index - 1 })}>上一页</Button>
      <span>第 {index + 1} / {last + 1} 页 · {items.length} 条</span>
      <Button variant="outline" disabled={index === last} onClick={() => setPosition({ scope, index: index + 1 })}>下一页</Button>
    </nav>,
  };
}
