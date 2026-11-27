export type ReviewGrade = "again" | "hard" | "good" | "easy";

export type CardState = {
  due: string;
  interval: number;
  ease: number;
  lapses: number;
  seen: number;
  last: string;
};

const DAY = 86_400_000;
const BASE: Record<ReviewGrade, number> = {
  again: 1,
  hard: 2,
  good: 4,
  easy: 7,
};
const EASE_DELTA: Record<ReviewGrade, number> = {
  again: -0.2,
  hard: -0.05,
  good: 0.05,
  easy: 0.15,
};

function day(value: Date) {
  return value.toISOString().slice(0, 10);
}

export function loadSchedule(raw?: string): Record<string, CardState> {
  if (!raw) return {};
  try {
    const value = JSON.parse(raw);
    if (!value || typeof value !== "object" || Array.isArray(value)) return {};
    const result: Record<string, CardState> = {};
    for (const [key, item] of Object.entries(value as Record<string, unknown>)) {
      if (!item || typeof item !== "object") continue;
      const card = item as Partial<CardState>;
      if (typeof card.due !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(card.due)) continue;
      result[key] = {
        due: card.due,
        interval: Number.isFinite(card.interval) ? Number(card.interval) : 1,
        ease: Number.isFinite(card.ease) ? Number(card.ease) : 2.5,
        lapses: Number.isFinite(card.lapses) ? Number(card.lapses) : 0,
        seen: Number.isFinite(card.seen) ? Number(card.seen) : 1,
        last: typeof card.last === "string" ? card.last : card.due,
      };
    }
    return result;
  } catch {
    return {};
  }
}

export function scheduleCard(
  previous: CardState | undefined,
  grade: ReviewGrade,
  now = new Date(),
): CardState {
  const ease = Math.max(1.3, Math.min(3.2, (previous?.ease ?? 2.5) + EASE_DELTA[grade]));
  const interval = grade === "again"
    ? 1
    : Math.max(1, Math.min(120, Math.round(BASE[grade] * ease)));
  return {
    due: day(new Date(now.getTime() + interval * DAY)),
    interval,
    ease,
    lapses: (previous?.lapses ?? 0) + (grade === "again" ? 1 : 0),
    seen: (previous?.seen ?? 0) + 1,
    last: day(now),
  };
}

export function isDue(state: CardState | undefined, now = new Date()) {
  return !state || state.due <= day(now);
}

export function dueLabel(state: CardState | undefined) {
  if (!state) return "新卡";
  if (isDue(state)) return "今日到期";
  return `下次 ${state.due.slice(5)}`;
}

export function scheduleSummary(schedule: Record<string, CardState>, total: number) {
  const learned = Object.keys(schedule).length;
  const due = Object.values(schedule).filter((item) => isDue(item)).length;
  return { learned, due, total, fresh: Math.max(0, total - learned) };
}
