// Shared helpers for the time-of-day views (homepage section and the personal report).
import type { TimeAwardKey, TimeRhythm } from '../../../types/data';

export const hourText = (h: number) => `${String(h).padStart(2, '0')}:00`;
export const pct = (x: number) => `${Math.round(x * 100)}%`;

/** Five GitHub-style levels from the quartiles of the non-zero cells (0 = empty). */
export function levelScale(grid: number[][]): (v: number) => number {
  const values = grid.flat().filter(v => v > 0).sort((a, b) => a - b);
  if (values.length === 0) return () => 0;
  const q = (p: number) => values[Math.min(values.length - 1, Math.floor(p * values.length))];
  const cuts = [q(0.25), q(0.5), q(0.75), q(0.92)];
  return v => (v <= 0 ? 0 : 1 + cuts.filter(c => v > c).length);
}

/** One member on the rhythm map: mean time of day (minutes since the day start) and log2(weekend / weekday). */
export interface RhythmPoint {
  cx: number;
  cy: number;
}

/** Quadrants: above/below "weekend = weekday", earlier/later than the group's mean time. */
export const QUADRANTS = [
  { key: 'we-early', label: '周末早鸟派', weekend: true, late: false },
  { key: 'we-late', label: '周末夜猫派', weekend: true, late: true },
  { key: 'wd-early', label: '工作日早鸟派', weekend: false, late: false },
  { key: 'wd-late', label: '工作日夜猫派', weekend: false, late: true },
] as const;

export function quadrantOf(p: RhythmPoint, groupCenter: number) {
  return QUADRANTS.find(q => q.weekend === p.cy >= 0 && q.late === p.cx >= groupCenter)!;
}

/** Ranked members as anonymous points (top `limit` by messages). */
export function rhythmPoints(tr: TimeRhythm, limit = 60): Array<RhythmPoint & { uid: string }> {
  return Object.entries(tr.users)
    .filter(([, u]) => u.eligible && u.center_minute != null && u.weekend_ratio != null && u.weekend_ratio > 0)
    .sort((a, b) => b[1].message_count - a[1].message_count)
    .slice(0, limit)
    .map(([uid, u]) => ({ uid, cx: u.center_minute!, cy: Math.log2(u.weekend_ratio!) }));
}

export const TIME_AWARDS: Record<TimeAwardKey, { icon: string; title: string }> = {
  nightOwl: { icon: '🌙', title: '夜猫子' },
  earlyBird: { icon: '🌅', title: '早起鸟' },
  weekendWarrior: { icon: '🛋️', title: '周末限定' },
  weekdayWarrior: { icon: '🏢', title: '工作日限定' },
  steady: { icon: '⚖️', title: '雷打不动' },
  slacker: { icon: '🐟', title: '带薪摸鱼' },
  clockwork: { icon: '⏱️', title: '人形闹钟' },
  allDay: { icon: '🔋', title: '全天候在线' },
};
