import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Dialog, DialogBackdrop, DialogPanel, DialogTitle } from '@headlessui/react';
import { ChevronDown, ChevronLeft, ChevronRight, X } from 'lucide-react';
import type { UserMap } from '../../types/data';
import type { Replays, Storyline, StorylinePart, TopicInstance } from '../../types/topics';
import { cn } from '../../utils/cn';
import InstanceEntry from './InstanceEntry';
import { Member, PeopleText } from './People';
import { dateLabel, familyOf, plainText, total, weekdayLabel, type TopicIndex } from './topics';

const SMALL = 10; // conversations below this many messages are folded in the day view

interface PanelProps {
  id: string; // of what it shows; for another one it starts at the top again
  color?: string;
  onClose: () => void;
  head: React.ReactNode;
  under?: React.ReactNode; // stays in place under the bar
  /** Selector of the part to start at, in place of the top. */
  startAt?: string | null;
  children: React.ReactNode;
}

/**
 * Slides over from the right; the whole screen on a phone. It stays where it is while one panel
 * takes the place of another, and slides out with the last one still in it.
 */
export const SidePanel: React.FC<{ panel: React.ReactElement | null; onClose: () => void }> = ({ panel, onClose }) => {
  const [last, setLast] = useState(panel);
  if (panel && panel !== last) setLast(panel);

  // The link that led from one panel to another is gone with the first, and the focus with it
  const box = useRef<HTMLDivElement>(null);
  const before = useRef(panel);
  useEffect(() => {
    if (before.current && panel && document.activeElement === document.body) box.current?.focus();
    before.current = panel;
  }, [panel]);

  return (
    <Dialog open={!!panel} onClose={onClose} className="relative z-50">
      <DialogBackdrop transition className="fixed inset-0 bg-black/60 transition-opacity duration-200 data-closed:opacity-0" />
      <div className="fixed inset-0 flex justify-end">
        <DialogPanel
          ref={box} tabIndex={-1} transition
          className="flex h-full w-full flex-col border-[#26262A] bg-[#0F0F11] text-[#ECEAE4] transition-transform duration-200 ease-out data-closed:translate-x-full focus:outline-none sm:w-[560px] sm:border-l"
        >
          {panel ?? last}
        </DialogPanel>
      </div>
    </Dialog>
  );
};

const Panel: React.FC<PanelProps> = ({ id, color = '#ECEAE4', onClose, head, under, startAt, children }) => {
  const scroller = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const box = scroller.current;
    const target = startAt ? box?.querySelector(startAt) : null;
    if (!box || !target) return;
    // Below the month, which sticks to the top
    const sticky = target.closest('[data-month]')?.querySelector('h3');
    const room = sticky && !target.matches('[data-month]') ? sticky.offsetHeight + 8 : 0;
    box.scrollTop += target.getBoundingClientRect().top - box.getBoundingClientRect().top - room;
  }, [id, startAt]);

  return (
    <>
      <div className="h-1 shrink-0" style={{ background: color }} />
      <div className="flex h-14 shrink-0 items-center border-b border-[#26262A] pr-2 pl-5 text-[13px] text-[#9A978F] sm:pl-7">
        {head}
        <button onClick={onClose} aria-label="关闭" className={cn(ICON, 'ml-auto')}>
          <X size={20} aria-hidden="true" />
        </button>
      </div>
      {under}
      <div key={id} ref={scroller} className="relative flex-1 overflow-y-auto overscroll-contain px-5 pb-16 sm:px-7">{children}</div>
    </>
  );
};

const ICON = 'flex h-11 w-11 shrink-0 items-center justify-center text-[#C9C6BE] hover:text-white';

interface StorylinePanelProps {
  storyline: Storyline;
  index: TopicIndex;
  users: UserMap;
  replays: Replays;
  focus: string | null; // a conversation to start at
  month: string | null; // or a month, YYYY-MM
  onClose: () => void;
}

/**
 * A storyline from its first conversation to its last, month by month. The sub-storylines often
 * run side by side, so each is introduced where it begins and named at its conversations.
 */
export const StorylinePanel: React.FC<StorylinePanelProps> = ({ storyline: s, index, users, replays, focus, month, onClose }) => {
  const list = index.members.get(s.id) ?? [];
  const months = [...new Set(list.map(i => i.day.slice(0, 7)))].sort();
  const start = focus && list.some(i => i.id === focus)
    ? `[data-instance="${focus}"]`
    : month && month > months[0] ? `[data-month="${months.find(m => m >= month) ?? months[months.length - 1]}"]` : null;
  const [intro, setIntro] = useState(!start);

  const partOf = new Map<string, StorylinePart>(s.children.flatMap(c => c.instances.map(id => [id, c] as const)));
  const begins = new Map<string, StorylinePart>(); // the first conversation of each part
  list.forEach(i => {
    const part = partOf.get(i.id);
    if (part && ![...begins.values()].includes(part)) begins.set(i.id, part);
  });
  const roles: Array<[string, Array<[number, string]>]> = [
    ['主角', s.about.map(uid => [uid, ''])],
    ['常起头的', s.started.slice(0, 2).map(([uid, n]) => [uid, `${n}次`])],
    ['聊得最多', s.talked.slice(0, 2).map(([uid, n]) => [uid, `${n}条`])],
  ];

  return (
    <Panel
      id={s.id}
      color={familyOf(s.category).color}
      onClose={onClose}
      startAt={start}
      head={(
        <>
          <DialogTitle className="min-w-0 flex-1 truncate text-[17px] font-black text-[#ECEAE4] sm:text-lg">{plainText(s.title, users)}</DialogTitle>
          <button onClick={() => setIntro(!intro)} aria-expanded={intro} aria-controls="storyline-intro" aria-label="简介" title={intro ? '收起简介' : '展开简介'} className={ICON}>
            <ChevronDown size={20} aria-hidden="true" className={cn('transition-transform duration-200', intro && 'rotate-180')} />
          </button>
        </>
      )}
      under={(
        <div id="storyline-intro" inert={!intro} className={cn('grid shrink-0 transition-[grid-template-rows] duration-200 ease-out', intro ? 'grid-rows-[1fr]' : 'grid-rows-[0fr]')}>
          <div className="max-h-[50dvh] min-h-0 overflow-y-auto overscroll-contain">
            <div className="border-b border-[#26262A] bg-[#141417] px-5 pt-4 pb-5 sm:px-7">
              <div className="text-[13px] text-[#9A978F]">{s.kind}，{dateLabel(s.start)}至{dateLabel(s.end)}</div>
              <div className="mt-2 text-[15px] leading-[1.8] text-[#C9C6BE]"><PeopleText text={s.summary} users={users} /></div>
              <dl className="mt-4 grid grid-cols-[72px_minmax(0,1fr)] gap-y-2 text-[13px]">
                <dt className="text-[#9A978F]">聊过</dt>
                <dd>{s.count}次，共{s.messages.toLocaleString()}条消息</dd>
                {roles.filter(([, who]) => who.length).map(([label, who]) => (
                  <React.Fragment key={label}>
                    <dt className="leading-5 text-[#9A978F]">{label}</dt>
                    <dd className="flex min-w-0 flex-wrap gap-x-4 gap-y-1.5">{who.map(([uid, note]) => <Member key={uid} uid={uid} users={users} note={note} />)}</dd>
                  </React.Fragment>
                ))}
              </dl>
            </div>
          </div>
        </div>
      )}
    >
      {months.map(m => (
        <section key={m} data-month={m} className="pb-6">
          <h3 className="sticky top-0 z-10 -mx-5 border-b border-[#33333A] bg-[#0F0F11] px-5 pt-4 pb-2 text-xl leading-none font-black sm:-mx-7 sm:px-7">{+m.slice(5)}月</h3>
          <ol>
            {list.filter(i => i.day.startsWith(m)).map(i => {
              const part = partOf.get(i.id);
              const begun = begins.get(i.id);
              return (
                <React.Fragment key={i.id}>
                  {begun && (
                    <li data-instance={i.id} className="my-4 border-l-2 pl-4" style={{ borderColor: familyOf(s.category).color }}>
                      <div className="text-lg leading-snug font-bold">{plainText(begun.title, users)}</div>
                      <p className="mt-1 text-sm leading-relaxed text-[#C9C6BE]"><PeopleText text={begun.summary} users={users} faces={false} /></p>
                    </li>
                  )}
                  <InstanceEntry
                    instance={i} users={users} lead="date" focused={i.id === focus} replay={replays[i.id]}
                    part={part && !begun ? plainText(part.title, users) : undefined}
                  />
                </React.Fragment>
              );
            })}
          </ol>
        </section>
      ))}
    </Panel>
  );
};

interface DayPanelProps {
  day: string;
  index: TopicIndex;
  users: UserMap;
  replays: Replays;
  focus: string | null;
  onDay: (day: string) => void;
  onStoryline: (id: string, instance?: string) => void;
  onClose: () => void;
}

export const DayPanel: React.FC<DayPanelProps> = ({ onDay, onClose, ...props }) => {
  const { day, index, focus } = props;
  const days = Object.keys(index.data.days);
  const at = days.indexOf(day);
  const step = 'flex h-11 w-9 items-center justify-center text-[#C9C6BE] hover:text-white disabled:opacity-30';

  return (
    <Panel
      id={day}
      onClose={onClose}
      startAt={focus && `[data-instance="${focus}"]`}
      head={(
        <span className="-ml-2 flex items-center">
          <button className={step} disabled={at <= 0} onClick={() => onDay(days[at - 1])} aria-label="前一天"><ChevronLeft size={18} aria-hidden="true" /></button>
          <button className={step} disabled={at < 0 || at >= days.length - 1} onClick={() => onDay(days[at + 1])} aria-label="后一天"><ChevronRight size={18} aria-hidden="true" /></button>
          <span className="ml-1">{weekdayLabel(day)}</span>
        </span>
      )}
    >
      <Day {...props} />
    </Panel>
  );
};

const Day: React.FC<Omit<DayPanelProps, 'onDay' | 'onClose'>> = ({ day, index, users, replays, focus, onStoryline }) => {
  const list = index.byDay.get(day) ?? [];
  const isBig = (i: TopicInstance) => i.messages >= SMALL || index.highlights.has(i.id);
  const big = list.filter(isBig);
  const small = list.filter(i => !isBig(i));
  const [showSmall, setShowSmall] = useState(!big.length || small.some(i => i.id === focus));
  const row = (i: TopicInstance) => (
    <InstanceEntry key={i.id} instance={i} users={users} lead="time" focused={i.id === focus} replay={replays[i.id]} storyline={index.storylineOf.get(i.id)} onStoryline={onStoryline} />
  );

  return (
    <>
      <DialogTitle className="pt-6 text-[26px] leading-tight font-black sm:text-[30px]">{dateLabel(day)}</DialogTitle>
      <p className="mt-2 text-sm text-[#C9C6BE]">
        {list.length ? `${total(index.data.days[day]).toLocaleString()}条消息` : '没有消息'}
      </p>
      {big.length > 0 && <ol className="mt-5 border-t border-[#26262A]">{big.map(row)}</ol>}
      {small.length > 0 && (
        <section className="mt-7">
          <button onClick={() => setShowSmall(!showSmall)} aria-expanded={showSmall} className="h-11 text-sm text-[#C9C6BE] underline decoration-[#55534D] underline-offset-4 hover:text-white">
            {showSmall ? '收起闲聊' : `闲聊${small.length}段`}
          </button>
          {showSmall && <ol className="mt-1 border-t border-[#26262A]">{small.map(row)}</ol>}
        </section>
      )}
    </>
  );
};
