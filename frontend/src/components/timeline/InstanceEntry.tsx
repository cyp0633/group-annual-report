import React from 'react';
import type { UserMap } from '../../types/data';
import type { ReplayLine, Storyline, TopicInstance } from '../../types/topics';
import { cn } from '../../utils/cn';
import ChatReplay from './ChatReplay';
import { Faces, Member, PeopleText } from './People';
import { dateLabel, familyOf, plainText } from './topics';

interface InstanceEntryProps {
  instance: TopicInstance;
  users: UserMap;
  /** What stands in front: the date inside a storyline, the time inside a day. */
  lead: 'date' | 'time';
  focused?: boolean; // the one a link points at
  part?: string; // the sub-storyline it belongs to
  replay?: ReplayLine[];
  storyline?: Storyline; // shown as a link to it
  onStoryline?: (id: string, instance?: string) => void;
}

/** One conversation: its summary, and the words of the members where there are some. */
const InstanceEntry: React.FC<InstanceEntryProps> = ({ instance: i, users, lead, focused = false, part, replay, storyline, onStoryline }) => (
  <li data-instance={i.id} className={cn('relative grid grid-cols-[58px_minmax(0,1fr)] gap-x-3 border-b border-[#26262A] py-4', focused && 'before:absolute before:top-4 before:bottom-4 before:-left-3 before:w-[3px] before:bg-[#ECEAE4]')}>
    <span className="pt-[3px] text-xs text-[#9A978F] tabular-nums">{lead === 'date' ? dateLabel(i.day) : i.start.slice(11, 16)}</span>
    <div className="min-w-0">
      {part && <div className="mb-0.5 truncate text-xs text-[#9A978F]">{part}</div>}
      <h4 className="flex items-baseline gap-2 text-base leading-snug font-bold">
        {lead === 'time' && <span aria-hidden="true" className="h-2 w-2 shrink-0 self-center rounded-full" style={{ background: familyOf(i.category).color }} />}
        <span className="min-w-0">{plainText(i.title, users)}</span>
      </h4>
      <p className="mt-1 text-sm leading-relaxed text-[#C9C6BE]"><PeopleText text={i.summary} users={users} faces={false} /></p>
      {/* On a phone the bubbles take the room under the date as well. */}
      {replay && <div className="mt-3 mb-4 max-sm:-ml-[70px]"><ChatReplay lines={replay} users={users} /></div>}
      <div className="mt-2.5 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-[#C9C6BE]">
        <Faces people={i.people} users={users} />
        {i.starter && <span className="inline-flex min-w-0 items-center gap-1.5"><Member uid={i.starter} users={users} />起的头</span>}
        <span className="text-[#9A978F] tabular-nums">{i.messages}条</span>
      </div>
      {storyline && onStoryline && (
        <button onClick={() => onStoryline(storyline.id, i.id)} className="mt-1.5 py-1 text-left text-[13px] text-[#ECEAE4] underline decoration-[#55534D] underline-offset-4 hover:decoration-[#ECEAE4]">
          属于主线：{plainText(storyline.title, users)}
        </button>
      )}
    </div>
  </li>
);

export default InstanceEntry;
