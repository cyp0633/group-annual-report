import React from 'react';
import type { UserMap } from '../../types/data';
import UserAvatar from '../ui/UserAvatar';
import { MEMBER, nameOf } from './topics';

const Face: React.FC<{ uid: number | string; users: UserMap; className?: string }> = ({ uid, users, className = 'h-5 w-5 text-[10px]' }) => (
  <UserAvatar userId={uid} nickname={nameOf(users, uid)} size={40} avatarDataUrl={users[String(uid)]?.avatar_data_url} className={`shrink-0 ${className}`} />
);

/** Avatar and nickname, kept on one line. */
export const Member: React.FC<{ uid: number | string; users: UserMap; note?: string }> = ({ uid, users, note }) => (
  <span className="inline-flex max-w-full items-center gap-1.5">
    <Face uid={uid} users={users} />
    <span className="truncate">{nameOf(users, uid)}</span>
    {note && <span className="shrink-0 text-[#9A978F]">{note}</span>}
  </span>
);

/** Text in which {{QQ number}} stands for a member: their avatar at the first mention, then the name only. */
export const PeopleText: React.FC<{ text: string; users: UserMap; faces?: boolean; className?: string }> = ({
  text, users, faces = true, className = 'font-semibold text-[#ECEAE4]',
}) => {
  const parts = text.split(new RegExp(MEMBER.source, 'g')); // odd places hold the numbers
  return (
    <>
      {parts.map((part, i) => {
        if (i % 2 === 0) return <React.Fragment key={i}>{part}</React.Fragment>;
        const first = faces && !parts.slice(0, i).some((p, k) => k % 2 === 1 && p === part);
        return (
          <span key={i} className={className}>
            {first && <span className="mr-1 inline-block align-[-0.25em]"><Face uid={part} users={users} className="h-[2.1em] w-[2.1em] text-[0.6em]" /></span>}
            {nameOf(users, part)}
          </span>
        );
      })}
    </>
  );
};

/** Overlapping avatars with the number of people behind them. */
export const Faces: React.FC<{ people: Array<[number, number]>; users: UserMap; max?: number }> = ({ people, users, max = 6 }) => (
  <span className="inline-flex items-center" title={people.map(([uid, n]) => `${nameOf(users, uid)} ${n}条`).join('、')}>
    {people.slice(0, max).map(([uid]) => (
      <Face key={uid} uid={uid} users={users} className="-mr-1 h-5 w-5 text-[10px] ring-2 ring-[#0F0F11]" />
    ))}
    <span className="ml-2.5 text-xs text-[#9A978F]">{people.length}人</span>
  </span>
);

export default Face;
