import React, { useEffect, useMemo, useRef, useState } from 'react';
import type { UserMap } from '../../types/data';
import type { Storyline, TopicInstance } from '../../types/topics';
import { cn } from '../../utils/cn';
import Face from './People';
import { FAMILIES, dateLabel, dayNumber, dayOf, familyOf, plainText, type TopicIndex } from './topics';

const FLAG_ROWS = 4;
const ROW = 'lg:grid lg:grid-cols-[248px_minmax(0,1fr)] lg:gap-4';

interface Tip {
  x: number;
  y: number;
  title: string;
  lines: Array<{ text: string; color?: string }>;
}

interface YearLanesProps {
  index: TopicIndex;
  users: UserMap;
  covered: boolean; // by a panel the page was opened with
  onStoryline: (id: string, instance?: string) => void;
  onDay: (day: string, instance?: string) => void;
}

const radius = (messages: number) => Math.min(10, Math.max(3, Math.sqrt(messages) * 0.75));

let drawn = false; // the year has been drawn since the site was loaded

/** The first time it is seen, the year is drawn from January on; the names are there from the start. */
const YearLanes: React.FC<YearLanesProps> = ({ index, users, covered, onStoryline, onDay }) => {
  const { data, scale, members } = index;
  const [tip, setTip] = useState<Tip | null>(null);
  const [draw] = useState(() => !drawn && !covered);
  useEffect(() => {
    if (draw) drawn = true;
  }, [draw]);

  const groups = useMemo(() => {
    const shown = data.storylines.filter(s => s.lane);
    return FAMILIES.map(f => ({ ...f, list: shown.filter(s => familyOf(s.category) === f) })).filter(g => g.list.length);
  }, [data]);

  const showTip = (e: React.MouseEvent, title: string, lines: Tip['lines']) => setTip({ x: e.clientX, y: e.clientY, title, lines });

  return (
    <section aria-label="全年主线" onMouseLeave={() => setTip(null)}>
      <Weeks index={index} draw={draw} showTip={showTip} hideTip={() => setTip(null)} onDay={onDay} />
      <Flags index={index} users={users} onDay={onDay} showTip={showTip} hideTip={() => setTip(null)} />

      <div className={cn('sticky top-14 z-10 border-b border-[#33333A] bg-[#0F0F11]', ROW)}>
        <div className="hidden items-end pb-1.5 text-xs text-[#9A978F] lg:flex">主线</div>
        <div className="relative h-7">
          {scale.months.map(m => (
            <span key={m.key} className="absolute bottom-1.5 text-xs text-[#9A978F]" style={{ left: `${m.at}%` }}>{m.label.replace('月', '')}<span className="max-sm:hidden">月</span></span>
          ))}
        </div>
      </div>

      {groups.map(g => (
        <div key={g.key} className="pt-4">
          <h3 className="mb-1 flex items-center gap-2 text-[13px] font-bold text-[#ECEAE4]">
            <span aria-hidden="true" className="h-2.5 w-2.5" style={{ background: g.color }} />
            {g.label}
          </h3>
          {g.list.map(s => (
            <Lane
              key={s.id} storyline={s} list={members.get(s.id) ?? []} index={index} users={users} draw={draw}
              onOpen={onStoryline} showTip={showTip} hideTip={() => setTip(null)}
            />
          ))}
        </div>
      ))}
      {tip && (
        <div
          role="presentation"
          className="pointer-events-none fixed z-50 max-w-[280px] border border-[#3A3A40] bg-[#1A1A1E] px-3 py-2 text-[13px] leading-snug max-lg:hidden"
          style={{ top: tip.y + 16, ...(tip.x > window.innerWidth - 310 ? { right: window.innerWidth - tip.x + 12 } : { left: tip.x + 14 }) }}
        >
          <div className="font-bold text-[#ECEAE4]">{tip.title}</div>
          {tip.lines.map(l => (
            <div key={l.text} className="mt-0.5 flex items-center gap-1.5 text-[#C9C6BE]">
              {l.color && <span className="h-2 w-2 shrink-0" style={{ background: l.color }} />}
              {l.text}
            </div>
          ))}
        </div>
      )}
    </section>
  );
};

interface PartProps {
  index: TopicIndex;
  showTip: (e: React.MouseEvent, title: string, lines: Tip['lines']) => void;
  hideTip: () => void;
}

/** Messages per week, stacked by kind of topic. */
const Weeks: React.FC<PartProps & { draw: boolean; onDay: (day: string) => void }> = ({ index, draw, onDay, showTip, hideTip }) => {
  const { data, scale } = index;
  const { weeks, max, sums } = useMemo(() => {
    const list = Array.from({ length: Math.ceil(scale.days / 7) }, (_, w) => ({ w, counts: {} as Record<string, number>, sum: 0, top: '', topCount: 0 }));
    const all: Record<string, number> = {};
    Object.entries(data.days).forEach(([day, counts]) => {
      const week = list[Math.floor((dayNumber(day) - scale.first) / 7)];
      if (!week) return;
      let sum = 0;
      Object.entries(counts).forEach(([category, n]) => {
        const { key } = familyOf(category);
        week.counts[key] = (week.counts[key] ?? 0) + n;
        all[key] = (all[key] ?? 0) + n;
        sum += n;
      });
      week.sum += sum;
      if (sum > week.topCount) Object.assign(week, { top: day, topCount: sum });
    });
    return { weeks: list, max: Math.max(...list.map(w => w.sum), 1), sums: all };
  }, [data, scale]);
  const whole = Object.values(sums).reduce((a, b) => a + b, 0) || 1;

  return (
    <div className={ROW}>
      <div className="mb-3 lg:mb-0">
        <div className="mb-1.5 text-xs text-[#9A978F]">每周聊了什么</div>
        <div className="flex flex-wrap gap-x-3 lg:grid lg:grid-cols-2 lg:gap-x-2">
          {FAMILIES.filter(f => sums[f.key]).map(f => (
            <span key={f.key} className="flex h-7 items-center gap-1.5 text-xs text-[#C9C6BE]">
              <span aria-hidden="true" className="h-2.5 w-2.5 shrink-0" style={{ background: f.color }} />
              {f.label}
              <span className="text-[#9A978F]">{Math.round((sums[f.key] / whole) * 100)}%</span>
            </span>
          ))}
        </div>
      </div>
      <div className="relative h-[124px] border-b border-[#33333A]">
        <div className={cn('absolute inset-0', draw && 'animate-draw-year')}>
          {weeks.map(w => {
            const from = dayOf(scale.first + w.w * 7);
            const to = dayOf(Math.min(scale.first + w.w * 7 + 6, scale.first + scale.days - 1));
            const parts = FAMILIES.filter(f => w.counts[f.key]);
            return (
              <button
                key={w.w}
                disabled={!w.sum}
                onClick={() => onDay(w.top)}
                onMouseMove={e => showTip(e, `${dateLabel(from)}–${dateLabel(to)}，${w.sum.toLocaleString()}条`,
                  [...parts].sort((a, b) => w.counts[b.key] - w.counts[a.key]).slice(0, 4).map(f => ({ text: `${f.label} ${w.counts[f.key].toLocaleString()}`, color: f.color })))}
                onMouseLeave={hideTip}
                aria-label={`${dateLabel(from)}到${dateLabel(to)}，${w.sum}条消息，看其中最热闹的一天`}
                className="group absolute bottom-0 flex h-full flex-col-reverse justify-start gap-px px-px"
                style={{ left: `${((w.w * 7) / scale.days) * 100}%`, width: `${(Math.min(7, scale.days - w.w * 7) / scale.days) * 100}%` }}
              >
                {parts.map(f => (
                  <span
                    key={f.key}
                    className="block w-full shrink-0 group-hover:brightness-125"
                    style={{ height: `${(w.counts[f.key] / max) * 92}%`, background: f.color }}
                  />
                ))}
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
};

/** The moments most of the group took part in. Names are placed where they fit, best attended first. */
const Flags: React.FC<PartProps & { users: UserMap; onDay: (day: string, instance?: string) => void }> = ({ index, users, onDay, showTip, hideTip }) => {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    if (!box.current) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(box.current);
    return () => observer.disconnect();
  }, []);

  const flags = useMemo(() => {
    const days = new Map<string, TopicInstance[]>();
    index.data.highlights.forEach(id => {
      const i = index.byId.get(id);
      if (i) days.set(i.day, [...(days.get(i.day) ?? []), i]);
    });
    const taken: Array<Array<[number, number]>> = Array.from({ length: FLAG_ROWS }, () => []);
    const free = (row: number, a: number, b: number) => a >= -6 && b <= width + 6 && taken[row].every(([x, y]) => b + 6 < x || a - 6 > y);
    const placed = [...days].map(([day, list]) => {
      const sorted = [...list].sort((a, b) => b.people.length - a.people.length || b.messages - a.messages);
      const text = plainText(sorted[0].title, users);
      return { day, list: sorted, text: text.length > 14 ? `${text.slice(0, 13)}…` : text, x: (index.scale.x(day) / 100) * width, row: -1, label: false, left: false };
    }).sort((a, b) => b.list[0].people.length - a.list[0].people.length);
    placed.forEach(f => {
      const wide = [...f.text].reduce((a, ch) => a + (ch.charCodeAt(0) > 255 ? 12.5 : 7), 0) + 4;
      const right: [number, number] = [f.x - 5, f.x + 8 + wide];
      const left: [number, number] = [f.x - 8 - wide, f.x + 5];
      const spot = taken.flatMap((_, row) => [{ row, span: right, left: false }, { row, span: left, left: true }]).find(o => free(o.row, ...o.span));
      if (spot) Object.assign(f, { row: spot.row, label: true, left: spot.left });
      else {
        // The marker alone, in an extra row when the others are full there.
        const row = taken.findIndex((_, r) => free(r, f.x - 5, f.x + 5));
        f.row = row < 0 ? FLAG_ROWS : row;
      }
      taken[f.row]?.push(spot ? spot.span : [f.x - 5, f.x + 5]);
    });
    return placed.sort((a, b) => a.day.localeCompare(b.day));
  }, [index, users, width]);

  if (!index.data.highlights.length) return null;
  return (
    <div className={cn('py-3', ROW)}>
      <div className="mb-1 text-xs leading-6 text-[#9A978F] lg:mb-0">名场面</div>
      <div ref={box} className="relative" style={{ height: Math.max(1, ...flags.map(f => f.row + 1)) * 24 }}>
        {width > 0 && flags.map(f => (
          <button
            key={f.day}
            onClick={() => onDay(f.day, f.list[0].id)}
            onMouseMove={e => showTip(e, dateLabel(f.day), f.list.map(i => ({ text: `${plainText(i.title, users)}，${i.people.length}人`, color: familyOf(i.category).color })))}
            onMouseLeave={hideTip}
            aria-label={`${dateLabel(f.day)}，${f.list.map(i => plainText(i.title, users)).join('、')}`}
            className={cn('absolute flex h-6 items-center gap-1.5 text-xs whitespace-nowrap text-[#ECEAE4] hover:underline', f.left && f.label && 'flex-row-reverse')}
            style={{ top: f.row * 24, ...(f.left && f.label ? { right: width - f.x - 5 } : { left: f.x - 5 }) }}
          >
            <span aria-hidden="true" className="h-2 w-2 shrink-0 rotate-45 bg-[#ECEAE4]" style={{ margin: 1 }} />
            {f.label && f.text}
          </button>
        ))}
      </div>
    </div>
  );
};

const Lane: React.FC<PartProps & {
  storyline: Storyline; list: TopicInstance[]; users: UserMap; draw: boolean; onOpen: YearLanesProps['onStoryline'];
}> = ({ storyline: s, list, index, users, draw, onOpen, showTip, hideTip }) => {
  const { x, months } = index.scale;
  const [near, setNear] = useState<string | null>(null);
  const { color } = familyOf(s.category);
  const title = plainText(s.title, users);

  // The whole lane is the target: the closest dot answers, so small ones are as easy to hit.
  const closest = (e: React.MouseEvent<HTMLElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const near = list
      .map(i => ({ i, d: Math.abs((x(i.day) / 100) * rect.width - (e.clientX - rect.left)) }))
      .filter(({ d }) => d < 14);
    const under = near.filter(({ i, d }) => d <= radius(i.messages)); // the largest of these is the one on top
    if (under.length) return under.reduce((a, b) => (b.i.messages > a.i.messages ? b : a)).i;
    return near.length ? near.reduce((a, b) => (b.d < a.d ? b : a)).i : null;
  };

  return (
    <div className={cn('group border-b border-[#1E1E22] hover:bg-[#17171A] max-lg:pt-1.5', ROW)}>
      <button onClick={() => onOpen(s.id)} className="flex h-7 w-full min-w-0 items-center gap-2 text-left text-sm lg:h-[30px]">
        {s.about.length === 1 && <Face uid={s.about[0]} users={users} />}
        <span className="min-w-0 flex-1 truncate group-hover:underline" title={title}>{title}</span>
        <span className="shrink-0 text-xs text-[#9A978F] tabular-nums">{s.count}次</span>
      </button>
      <div
        className="relative h-[26px] cursor-pointer lg:h-[30px]"
        onMouseMove={e => {
          const i = closest(e);
          setNear(i?.id ?? null);
          if (i) showTip(e, plainText(i.title, users), [{ text: `${dateLabel(i.day)}，${i.messages}条，${i.people.length}人` }]);
          else hideTip();
        }}
        onMouseLeave={() => { setNear(null); hideTip(); }}
        onClick={e => onOpen(s.id, closest(e)?.id)}
      >
        <svg width="100%" height="100%" aria-hidden="true" className={cn('block overflow-visible', draw && 'animate-draw-year')}>
          {months.map(m => <line key={m.key} x1={`${m.at}%`} x2={`${m.at}%`} y1="0" y2="100%" stroke="#1E1E22" />)}
          <line x1={`${x(s.start)}%`} x2={`${x(s.end)}%`} y1="50%" y2="50%" stroke={color} strokeOpacity="0.45" strokeWidth="2" />
          {/* Long conversations cover short ones, and the one under the pointer covers all. */}
          {[...list].sort((a, b) => Number(a.id === near) - Number(b.id === near) || a.messages - b.messages).map(i => (
            <circle
              key={i.id} cx={`${x(i.day)}%`} cy="50%" r={radius(i.messages)} fill={color}
              stroke={near === i.id ? '#ECEAE4' : '#0F0F11'} strokeWidth={near === i.id ? 2 : 1.25}
            />
          ))}
        </svg>
      </div>
    </div>
  );
};

export default YearLanes;
