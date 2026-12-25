import type { UserMap } from '../../types/data';
import type { Storyline, TopicInstance, TopicsData } from '../../types/topics';

// The 15 categories in seven groups: more hues than that cannot be told apart. The order is
// also the stacking order; neighbours were checked for colour-blind readers on #0F0F11.
export interface Family {
  key: string;
  label: string;
  color: string;
  categories: string[];
}

export const FAMILIES: Family[] = [
  { key: 'work', label: '学业与工作', color: '#3987e5', categories: ['学业科研', '工作求职', '留学出国'] },
  { key: 'life', label: '日常', color: '#008300', categories: ['生活琐事', '吃喝', '购物消费', '健康运动'] },
  { key: 'jokes', label: '玩笑', color: '#d55181', categories: ['群内玩笑'] },
  { key: 'travel', label: '出行', color: '#c98500', categories: ['出行旅行'] },
  { key: 'play', label: '影视与游戏', color: '#199e70', categories: ['影视书籍', '游戏'] },
  { key: 'news', label: '时事与科技', color: '#d95926', categories: ['时事', '科技'] },
  { key: 'love', label: '感情', color: '#9085e9', categories: ['感情婚恋'] },
  { key: 'other', label: '其他', color: '#77746C', categories: ['其他'] },
];

const familyByCategory = new Map(FAMILIES.flatMap(f => f.categories.map(c => [c, f] as const)));
export const familyOf = (category: string): Family => familyByCategory.get(category) ?? FAMILIES[FAMILIES.length - 1];

export const nameOf = (users: UserMap, uid: number | string) => users[String(uid)]?.nickname || String(uid);

export const MEMBER = /\{\{(\d+)\}\}/;
export const plainText = (text: string, users: UserMap) =>
  text.replace(new RegExp(MEMBER, 'g'), (_, uid: string) => nameOf(users, uid));

// Days are handled as numbers, so the reader's time zone cannot move them.
const DAY_MS = 86400000;
export const dayNumber = (day: string) => Date.UTC(+day.slice(0, 4), +day.slice(5, 7) - 1, +day.slice(8, 10)) / DAY_MS;
export const dayOf = (n: number) => new Date(n * DAY_MS).toISOString().slice(0, 10);
const WEEKDAYS = '日一二三四五六';
export const dateLabel = (day: string) => `${+day.slice(5, 7)}月${+day.slice(8, 10)}日`;
export const weekdayLabel = (day: string) => `周${WEEKDAYS[new Date(dayNumber(day) * DAY_MS).getUTCDay()]}`;

/** The element id of a month's section on the page. */
export const monthId = (month: string) => `m-${month}`;

export interface TimeScale {
  first: number;
  days: number;
  months: Array<{ key: string; label: string; at: number }>;
  /** Position of the middle of a day, in percent of the width. */
  x: (day: string) => number;
}

/** From the first day of the first month to the last day of the last month. */
export function timeScale(range: TopicsData['range']): TimeScale {
  const first = dayNumber(`${range.start.slice(0, 7)}-01`);
  const end = new Date(Date.UTC(+range.end.slice(0, 4), +range.end.slice(5, 7), 1)).getTime() / DAY_MS;
  const days = end - first;
  const months: TimeScale['months'] = [];
  for (let d = first; d < end; d += 1) {
    const day = dayOf(d);
    if (day.endsWith('-01')) months.push({ key: day.slice(0, 7), label: `${+day.slice(5, 7)}月`, at: ((d - first) / days) * 100 });
  }
  return { first, days, months, x: day => ((dayNumber(day) - first + 0.5) / days) * 100 };
}

export const allIds = (s: Storyline) => [...s.instances, ...s.children.flatMap(c => c.instances)];
export const byTime = (a: TopicInstance, b: TopicInstance) => a.start.localeCompare(b.start);
export const total = (counts: Record<string, number> | undefined) => Object.values(counts ?? {}).reduce((a, b) => a + b, 0);

export interface TopicIndex {
  data: TopicsData;
  scale: TimeScale;
  byId: Map<string, TopicInstance>;
  storylineOf: Map<string, Storyline>; // instance id -> its storyline
  members: Map<string, TopicInstance[]>; // storyline id -> its conversations by time
  byDay: Map<string, TopicInstance[]>;
  highlights: Set<string>;
}

export function indexTopics(data: TopicsData): TopicIndex {
  const byId = new Map(data.instances.map(i => [i.id, i]));
  const storylineOf = new Map<string, Storyline>();
  const members = new Map<string, TopicInstance[]>();
  data.storylines.forEach(s => {
    const list = allIds(s).map(id => byId.get(id)).filter((i): i is TopicInstance => !!i).sort(byTime);
    list.forEach(i => storylineOf.set(i.id, s));
    members.set(s.id, list);
  });
  const byDay = new Map<string, TopicInstance[]>();
  data.instances.forEach(i => {
    const list = byDay.get(i.day);
    if (list) list.push(i);
    else byDay.set(i.day, [i]);
  });
  return { data, scale: timeScale(data.range), byId, storylineOf, members, byDay, highlights: new Set(data.highlights) };
}
