import React from 'react';
import { Link } from 'react-router-dom';
import type { PersonalTopics } from '../../hooks/personalTopics';
import type { TopicInstance } from '../../types/topics';
import type { UserMap, WordCloudItem } from '../../types/data';
import WordCloudCanvas from '../viz/WordCloudCanvas';
import Face, { PeopleText } from '../timeline/People';
import { dateLabel, familyOf, plainText } from '../timeline/topics';

const OTHERS = 4; // storylines besides the main one

/** The person's storylines, then the year month by month. */
export const StorylinesBody: React.FC<{ topics: PersonalTopics; users: UserMap; color: string }> = ({ topics, users, color }) => {
  const [main, ...others] = topics.storylines;
  return (
    <div>
      <div className="max-w-[780px] text-[15px] leading-[1.9] text-[#C9C6BE] lg:text-base">
        <PeopleText text={main.summary} users={users} />
      </div>
      <Link to={`/timeline?s=${main.id}`} data-html2canvas-ignore className="mt-3 inline-block py-1.5 text-sm underline decoration-[#55534D] underline-offset-4 hover:decoration-[#ECEAE4]">
        从头翻一遍
      </Link>

      {others.length > 0 && (
        <div className="mt-6 grid gap-x-8 md:grid-cols-2">
          {others.slice(0, OTHERS).map(s => (
            <Link key={s.id} to={`/timeline?s=${s.id}`} className="group border-t border-[#55534D] py-4">
              <div className="text-lg leading-snug font-bold group-hover:underline">{plainText(s.title, users)}</div>
              <div className="mt-1.5 text-sm leading-relaxed text-[#C9C6BE]"><PeopleText text={s.summary} users={users} faces={false} /></div>
            </Link>
          ))}
        </div>
      )}

      {topics.chronicle.length > 0 && (
        <ol className="mt-8 gap-x-8 border-t border-[#26262A] pt-6 md:columns-2">
          {topics.chronicle.map(m => (
            <li key={m.month} className="grid break-inside-avoid grid-cols-[52px_minmax(0,1fr)] pb-6">
              <span className="text-lg leading-snug font-black tabular-nums" style={{ color }}>{+m.month.slice(5)}月</span>
              <div className="flex flex-col gap-4">
                {m.entries.map(e => (
                  <div key={e.id}>
                    <div className="text-[17px] leading-snug font-bold">{plainText(e.title, users)}</div>
                    <div className="mt-1 text-sm leading-relaxed text-[#C9C6BE]"><PeopleText text={e.summary} users={users} faces={false} /></div>
                  </div>
                ))}
              </div>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
};

const Rows: React.FC<{ title: string; rows: Array<{ instance: TopicInstance; note: string }>; users: UserMap }> = ({ title, rows, users }) => (
  <div className="min-w-0">
    <h3 className="mb-1 text-xs text-[#9A978F]">{title}</h3>
    {rows.map(({ instance: i, note }) => (
      <Link key={i.id} to={`/timeline?i=${i.id}`} className="group flex min-h-11 items-center gap-3 border-b border-[#26262A] py-2">
        <span className="w-[58px] shrink-0 text-xs text-[#9A978F] tabular-nums">{dateLabel(i.day)}</span>
        <span aria-hidden="true" className="h-2 w-2 shrink-0 rounded-full" style={{ background: familyOf(i.category).color }} />
        <span className="min-w-0 flex-1 truncate text-[15px] group-hover:underline">{plainText(i.title, users)}</span>
        <span className="shrink-0 text-xs text-[#9A978F] tabular-nums">{note}</span>
      </Link>
    ))}
  </div>
);

/** The moments of the whole group, what the person set off, and what they talk about. */
export const ScenesBody: React.FC<{ topics: PersonalTopics | null; words: WordCloudItem[]; uid: string; users: UserMap; still?: boolean }> = ({ topics, words, uid, users, still }) => (
  <div className="flex flex-col gap-9">
    {topics && (topics.scenes.list.length > 0 || topics.startedTop.length > 0) && (
      <div className="grid gap-x-10 gap-y-7 lg:grid-cols-2">
        {topics.scenes.list.length > 0 && <Rows title="你在场" users={users} rows={topics.scenes.list.map(s => ({ instance: s.instance, note: `你${s.mine}条` }))} />}
        {topics.startedTop.length > 0 && <Rows title="你起的头" users={users} rows={topics.startedTop.map(i => ({ instance: i, note: `${i.people.length}人` }))} />}
      </div>
    )}
    {topics && topics.families.length > 0 && (
      <div>
        <div className="flex h-3 gap-0.5">
          {topics.families.map(({ family, share }) => <span key={family.key} style={{ flex: share, background: family.color }} />)}
        </div>
        <div className="mt-2.5 flex flex-wrap gap-x-5 gap-y-1.5 text-[13px] text-[#C9C6BE]">
          {topics.families.map(({ family, share }) => (
            <span key={family.key} className="flex items-center gap-1.5">
              <span aria-hidden="true" className="h-2.5 w-2.5" style={{ background: family.color }} />
              {family.label}
              <span className="text-[#9A978F]">{share < 0.01 ? '<1' : Math.round(share * 100)}%</span>
            </span>
          ))}
        </div>
      </div>
    )}
    {words.length > 0 && <WordCloudCanvas items={words} seed={`user:${uid}`} still={still} />}
  </div>
);

/** Other people's storylines this person spoke in most. */
export const Visits: React.FC<{ visits: PersonalTopics['visits']; users: UserMap }> = ({ visits, users }) => (
  <div>
    <h3 className="mb-1 text-xs text-[#9A978F]">常去串门的主线</h3>
    {visits.map(({ storyline: s, mine }) => (
      <Link key={s.id} to={`/timeline?s=${s.id}`} className="group flex min-h-11 items-center gap-2.5 border-b border-[#26262A] py-2">
        <Face uid={s.about[0]} users={users} className="h-6 w-6 text-[11px]" />
        <span className="min-w-0 flex-1 truncate text-[15px] group-hover:underline">{plainText(s.title, users)}</span>
        <span className="shrink-0 text-xs text-[#9A978F] tabular-nums">你{mine}条</span>
      </Link>
    ))}
  </div>
);
