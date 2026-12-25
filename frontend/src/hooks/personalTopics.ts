import type { Storyline, TopicInstance } from '../types/topics';
import { FAMILIES, familyOf, type Family, type TopicIndex } from '../components/timeline/topics';

const PER_MONTH = 2; // chronicle entries
const SCENES = 8;
const STARTED = 6;
const VISITS = 4;

export interface PersonalTopics {
  count: number; // conversations taken part in
  started: number;
  storylines: Storyline[]; // about this person, longest first
  /** What happened in each month, over all of the storylines. */
  chronicle: Array<{ month: string; entries: Array<{ id: string; storyline: string; title: string; summary: string }> }>;
  scenes: { total: number; attended: number; list: Array<{ instance: TopicInstance; mine: number }> };
  startedTop: TopicInstance[];
  families: Array<{ family: Family; share: number }>; // of the person's own messages
  visits: Array<{ storyline: Storyline; mine: number }>; // other people's storylines
  shared: Array<{ uid: string; count: number; overlap: number }>; // overlap: Jaccard index, 0-1
  /** For the badges: figures of every member, to compare with. */
  group: { count: number[]; started: number[] };
}

/** One person's side of topics.json, with their own name turned into 你. */
export function personalTopics(index: TopicIndex, uid: string): PersonalTopics {
  const me = Number(uid);
  const { data } = index;
  const you = (text: string) => text.replaceAll(`{{${uid}}}`, '你');
  const asYou = (i: TopicInstance): TopicInstance => ({ ...i, title: you(i.title), summary: you(i.summary) });
  const size = (i: TopicInstance) => i.people.length * Math.log2(1 + i.messages);

  const counts = new Map<number, number>();
  const starts = new Map<number, number>();
  const together = new Map<number, number>();
  const add = (map: Map<number, number>, key: number, n = 1) => map.set(key, (map.get(key) ?? 0) + n);
  const byFamily = new Map<string, number>();
  const byStoryline = new Map<string, number>();
  const mineIn = new Map<string, number>();

  data.instances.forEach(i => {
    if (i.starter) add(starts, i.starter);
    i.people.forEach(([who]) => add(counts, who));
    const mine = i.people.find(([who]) => who === me)?.[1];
    if (!mine) return;
    mineIn.set(i.id, mine);
    i.people.forEach(([who]) => who !== me && add(together, who));
    const family = familyOf(i.category).key;
    byFamily.set(family, (byFamily.get(family) ?? 0) + mine);
    const s = index.storylineOf.get(i.id);
    if (s) byStoryline.set(s.id, (byStoryline.get(s.id) ?? 0) + mine);
  });

  const storylines = data.storylines.filter(s => s.about.includes(me)).map(s => ({
    ...s, title: you(s.title), summary: you(s.summary),
    months: s.months.map(m => ({ ...m, title: you(m.title), summary: you(m.summary) })),
  }));
  const inMonth = (s: Storyline, month: string) => (index.members.get(s.id) ?? []).filter(i => i.day.startsWith(month)).length;
  const chronicle = index.scale.months.map(({ key: month }) => ({
    month,
    entries: storylines
      .flatMap(s => s.months.filter(m => m.month === month).map(m => ({ id: s.id, storyline: s.title, title: m.title, summary: m.summary, n: inMonth(s, month) })))
      .sort((a, b) => b.n - a.n)
      .slice(0, PER_MONTH),
  })).filter(m => m.entries.length);

  const attended = data.highlights.flatMap(id => {
    const instance = index.byId.get(id);
    const mine = mineIn.get(id);
    return instance && mine ? [{ instance: asYou(instance), mine }] : [];
  });
  const own = [...mineIn.values()].reduce((a, b) => a + b, 0) || 1;
  const count = counts.get(me) ?? 0;

  return {
    count,
    started: starts.get(me) ?? 0,
    storylines,
    chronicle,
    scenes: {
      total: data.highlights.length,
      attended: attended.length,
      list: [...attended].sort((a, b) => b.mine - a.mine).slice(0, SCENES).sort((a, b) => a.instance.day.localeCompare(b.instance.day)),
    },
    startedTop: data.instances.filter(i => i.starter === me && !index.highlights.has(i.id)).sort((a, b) => size(b) - size(a)).slice(0, STARTED).map(asYou),
    families: FAMILIES.map(family => ({ family, share: (byFamily.get(family.key) ?? 0) / own })).filter(f => f.share > 0).sort((a, b) => b.share - a.share),
    visits: data.storylines
      .filter(s => s.about.length > 0 && !s.about.includes(me) && byStoryline.has(s.id))
      .map(s => ({ storyline: { ...s, title: you(s.title) }, mine: byStoryline.get(s.id) ?? 0 }))
      .sort((a, b) => b.mine - a.mine)
      .slice(0, VISITS),
    shared: [...together].map(([who, n]) => ({ uid: String(who), count: n, overlap: n / (count + (counts.get(who) ?? 0) - n) })),
    group: { count: [...counts.values()], started: [...counts.keys()].map(who => starts.get(who) ?? 0) },
  };
}
