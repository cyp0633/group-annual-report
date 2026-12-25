// Shared helpers for the time-of-day views (homepage section and the personal report).
import type { RhythmPoint, TimeAwardKey } from '../../../types/data';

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
