import React, { useState } from 'react';
import { flushSync } from 'react-dom';
import type { MonthCovers, UserMap, WordCloudItem } from '../../types/data';
import type { MonthItem, Storyline, TopicInstance } from '../../types/topics';
import { monthPicture } from '../../hooks/useLogin';
import { usePrivateImage } from '../../hooks/usePrivateImage';
import { cn } from '../../utils/cn';
import WordCloudCanvas from '../viz/WordCloudCanvas';
import Face, { Faces, PeopleText } from './People';
import { dateLabel, familyOf, monthId, plainText, total, weekdayLabel, type TopicIndex } from './topics';

const ON_PHONE = 4; // entries told at length on a phone, where the others join the list

/** Whose storyline it is, or the colour of its kind when it is the group's or no storyline. */
const Mark: React.FC<{ item: Item; users: UserMap }> = ({ item: { storyline: s, instance }, users }) => (s?.about.length === 1
  ? <Face uid={s.about[0]} users={users} />
  : <span aria-hidden="true" className={cn('shrink-0', s ? 'h-2.5 w-2.5' : 'h-2 w-2 rounded-full')} style={{ background: familyOf((s ?? instance).category).color }} />);

const peopleOf = (list: TopicInstance[]): Array<[number, number]> => {
  const counts = new Map<number, number>();
  list.forEach(i => i.people.forEach(([uid, n]) => counts.set(uid, (counts.get(uid) ?? 0) + n)));
  return [...counts].sort((a, b) => b[1] - a[1]);
};

/** A storyline in this month, or a conversation outside them. */
interface Item extends MonthItem {
  instance: TopicInstance;
  storyline?: Storyline;
  big: boolean; // most of the group took part
}

interface MonthSectionProps {
  month: string; // YYYY-MM
  index: TopicIndex;
  users: UserMap;
  words: WordCloudItem[];
  cover?: MonthCovers[string];
  maxDay: number; // busiest day of the year, so the months can be compared
  onDay: (day: string, instance?: string) => void;
  onStoryline: (id: string, month: string) => void;
}

const MonthSection: React.FC<MonthSectionProps> = ({ month, index, users, words, cover, maxDay, onDay, onStoryline }) => {
  const { data } = index;
  const [open, setOpen] = useState(false);
  const picture = usePrivateImage(cover?.image ? monthPicture(cover.image) : null);
  const length = new Date(Date.UTC(+month.slice(0, 4), +month.slice(5, 7), 0)).getUTCDate();
  const days = Array.from({ length }, (_, i) => `${month}-${String(i + 1).padStart(2, '0')}`);
  const inMonth = (ids: string[]) => ids.map(id => index.byId.get(id)).filter((i): i is TopicInstance => !!i && i.day.startsWith(month));
  const highlights = inMonth(data.highlights);
  const plan = data.months[month];
  const overview = plan?.text;
  const messages = days.reduce((a, d) => a + total(data.days[d]), 0);

  // In the order of the plan, the most important first
  const items = (plan?.items ?? []).flatMap((i): Item[] => {
    const instance = index.byId.get(i.id);
    if (!instance) return [];
    const storyline = index.storylineOf.get(i.id);
    return [{ ...i, instance, storyline, big: highlights.some(h => h.id === i.id || (storyline && index.storylineOf.get(h.id) === storyline)) }];
  });
  const told = items.filter(i => i.tier === 'key');
  const rows = [...told.slice(ON_PHONE), ...items.filter(i => i.tier === 'shown' || (open && i.tier === 'folded'))];
  const openItem = ({ id, instance, storyline }: Item) => (storyline ? onStoryline(storyline.id, month) : onDay(instance.day, id));

  const hidden = items.filter(i => i.tier === 'folded').length;
  // Closing takes away the lines above the button, which has to stay under the pointer.
  const toggle = (e: React.MouseEvent<HTMLElement>) => {
    const button = e.currentTarget;
    const { top } = button.getBoundingClientRect();
    flushSync(() => setOpen(!open));
    if (open) window.scrollBy(0, button.getBoundingClientRect().top - top);
  };

  if (!messages) return null;
  return (
    <section id={monthId(month)} className="relative scroll-mt-14 border-t border-[#33333A] pt-6 pb-12">
      {/* Drawn on the colour of the page with its left third empty. It hangs from the top at its own
          size and fades out before the texts, so neither the length of the month nor the screen crops it. */}
      {picture && (
        <img
          src={picture} alt="" width={1200} height={800} decoding="async"
          className="pointer-events-none absolute top-0 -right-4 h-auto w-[min(112%,520px)] max-w-none mix-blend-lighten [mask-image:linear-gradient(#000_52%,transparent_90%)] lg:right-0 lg:w-[600px]"
        />
      )}
      <div className={cn('relative', cover?.image && 'min-h-[140px] md:min-h-[188px] lg:min-h-[222px]')}>
        <h2 className="text-[34px] leading-none font-black">{+month.slice(5, 7)}月</h2>
        {cover?.name && <p className="mt-2 text-[17px] leading-none font-bold text-[#C9C6BE] lg:text-[20px]">{cover.name}</p>}
        {/* Beside the picture on a wide screen; a phone has no room there, so it goes over its faded end */}
        {overview && (
          <p className={cn('text-[15px] leading-relaxed text-pretty text-[#ECEAE4] lg:text-[17px]', cover?.image
            // A month without a name leaves its line empty, or the text would move up onto the picture
            ? cn(cover.name ? 'mt-32' : 'mt-[153px]', 'md:mt-6 md:max-w-[300px] lg:max-w-[260px] xl:max-w-[380px]') : 'mt-5 max-w-[560px]')}>
            <PeopleText text={overview} users={users} faces={false} />
          </p>
        )}
      </div>
      <div className="relative mt-4">
        <div className="flex h-14 items-end lg:h-[72px] border-b border-[#33333A]">
          {days.map(d => {
            const n = total(data.days[d]);
            const marked = highlights.some(i => i.day === d);
            return (
              <button
                key={d} disabled={!n} onClick={() => onDay(d)} title={n ? `${dateLabel(d)}${weekdayLabel(d)}，${n}条` : undefined}
                aria-label={`${dateLabel(d)}，${n}条消息`}
                className="group flex h-full flex-1 flex-col items-center justify-end px-px"
              >
                {marked && <span aria-hidden="true" className="mb-1.5 h-1.5 w-1.5 rotate-45 bg-[#ECEAE4]" />}
                <span
                  className={cn('block w-full max-w-6', marked ? 'bg-[#ECEAE4]' : 'bg-[#55534D] group-hover:bg-[#9A978F]')}
                  style={{ height: n ? `${Math.max(3, (n / maxDay) * 80)}%` : 0 }}
                />
              </button>
            );
          })}
        </div>
        <div className="flex text-center text-[11px] text-[#9A978F]" aria-hidden="true">
          {days.map((d, i) => <span key={d} className="flex-1 pt-1">{i === 0 || (i + 1) % 5 === 0 ? i + 1 : ''}</span>)}
        </div>

        {told.length > 0 && (
          <div className="mt-6 grid gap-x-8 md:grid-cols-2">
            {told.map((i, n) => {
              const list = i.storyline ? (index.members.get(i.storyline.id) ?? []).filter(x => x.day.startsWith(month)) : [i.instance];
              return (
                <button key={i.id} onClick={() => openItem(i)} className={cn('group flex flex-col items-start border-t border-[#55534D] py-4 text-left', n >= ON_PHONE && 'max-md:hidden')}>
                  <span className="flex w-full items-center gap-2 text-[13px] text-[#9A978F]">
                    <Mark item={i} users={users} />
                    <span className="truncate">{i.storyline ? plainText(i.storyline.title, users) : dateLabel(i.instance.day)}</span>
                  </span>
                  <span className="mt-1.5 text-[21px] leading-snug font-bold group-hover:underline">{plainText(i.title, users)}</span>
                  <span className="mt-1.5 mb-3 text-sm leading-relaxed text-[#C9C6BE]"><PeopleText text={i.summary} users={users} faces={false} /></span>
                  <span className="mt-auto flex items-center gap-3">
                    <Faces people={peopleOf(list)} users={users} max={8} />
                    <span className="text-xs text-[#9A978F]">{list.reduce((a, x) => a + x.messages, 0)}条</span>
                  </span>
                </button>
              );
            })}
          </div>
        )}
        {rows.length > 0 && (
          <ol id={`${monthId(month)}-rest`} className={cn('mt-3 border-t border-[#33333A]', rows.every(i => i.tier === 'key') && 'md:hidden')}>
            {rows.map(i => (
              <li key={i.id} className={cn(i.tier === 'key' && 'md:hidden')}>
                <button
                  onClick={() => openItem(i)}
                  title={i.storyline && plainText(i.storyline.title, users)}
                  className="group grid w-full grid-cols-[20px_minmax(0,1fr)_auto] items-start gap-x-2.5 border-b border-[#1E1E22] py-2.5 text-left text-sm leading-5 lg:grid-cols-[20px_minmax(0,220px)_minmax(0,1fr)_auto] lg:py-2"
                >
                  <span className="flex h-5 items-center justify-center">
                    {i.big ? <span aria-hidden="true" className="h-2 w-2 rotate-45 bg-[#ECEAE4]" /> : <Mark item={i} users={users} />}
                  </span>
                  <span className={cn('group-hover:underline', i.big && 'font-bold')}>{plainText(i.title, users)}</span>
                  <span className="line-clamp-3 text-[13px] text-[#9A978F] max-lg:order-1 max-lg:col-start-2 max-lg:mt-0.5 lg:line-clamp-2">{plainText(i.summary, users)}</span>
                  <span className="text-xs leading-5 text-[#9A978F] tabular-nums">{+i.instance.day.slice(8)}日</span>
                </button>
              </li>
            ))}
          </ol>
        )}
        {hidden > 0 && (
          <button
            onClick={toggle} aria-expanded={open} aria-controls={`${monthId(month)}-rest`}
            className="h-11 text-sm text-[#C9C6BE] underline decoration-[#55534D] underline-offset-4 hover:text-white"
          >
            {open ? '收起' : `展开其余${hidden}条`}
          </button>
        )}

        {words.length > 0 && <div className="mt-7"><WordCloudCanvas items={words} seed={`month:${month}`} /></div>}
      </div>
    </section>
  );
};

export default MonthSection;
