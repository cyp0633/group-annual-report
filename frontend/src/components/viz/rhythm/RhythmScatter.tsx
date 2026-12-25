import React from 'react';
import UserAvatar from '../../ui/UserAvatar';
import type { RhythmPoint } from '../../../types/data';
import { QUADRANTS, quadrantOf } from './rhythm';

export interface RhythmScatterTheme {
  dot: string; // fill of the anonymous dots
  line: string; // reference lines and frame
  label: string; // tailwind text colour for axis labels
  weekendText: string; // tailwind text colour for the upper quadrants
  weekdayText: string; // tailwind text colour for the lower quadrants
  highlight: string; // ring colour around "me"
}

interface RhythmScatterProps {
  points: RhythmPoint[]; // everyone, anonymous
  groupCenter: number; // minutes since the day start
  dayStart: number; // hour the day starts at (4)
  theme: RhythmScatterTheme;
  me?: RhythmPoint & { uid: string; nickname: string; avatar?: string };
}

/**
 * Members placed by when they talk (x: mean time of day) and which days
 * (y: weekend / weekday, log scale). Nobody is named: each corner only says
 * how many people fall in it. Pass `me` to show one person's own avatar.
 */
const RhythmScatter: React.FC<RhythmScatterProps> = ({ points, groupCenter, dayStart, theme, me }) => {
  const all = me ? [...points, me] : points;
  const xs = all.map(p => p.cx).concat(groupCenter);
  const x0 = Math.max(0, Math.min(...xs) - 60);
  const x1 = Math.min(1440, Math.max(...xs) + 60);
  const yMax = Math.max(1, ...all.map(p => Math.abs(p.cy))) + 0.3;
  const px = (m: number) => ((m - x0) / (x1 - x0)) * 100;
  const py = (v: number) => (1 - (v + yMax) / (2 * yMax)) * 100;

  const counts = Object.fromEntries(QUADRANTS.map(q => [q.key, 0])) as Record<string, number>;
  all.forEach(p => { counts[quadrantOf(p, groupCenter).key] += 1; }); // "me" counts too
  const mine = me ? quadrantOf(me, groupCenter).key : null;

  const ticks: number[] = [];
  for (let m = Math.ceil(x0 / 180) * 180; m <= x1; m += 180) ticks.push(m);
  const clock = (m: number) => `${(Math.floor(m / 60) + dayStart) % 24}点`;
  const yTicks = [-3, -2, -1, 0, 1, 2, 3].filter(k => Math.abs(k) < yMax);

  const corner = (key: string, pos: string) => {
    const q = QUADRANTS.find(x => x.key === key)!;
    const isMine = mine === key;
    return (
      <div className={`absolute ${pos} text-[11px] leading-tight ${q.weekend ? theme.weekendText : theme.weekdayText} ${isMine ? 'font-bold' : 'opacity-80'}`}>
        {q.label}
        <span className="font-mono"> {counts[key]}人</span>
        {isMine && <span>（你在这）</span>}
      </div>
    );
  };

  return (
    <div className="relative w-full aspect-4/3 sm:aspect-16/10">
      <div className="absolute top-0 right-0 bottom-5 left-7 border-l border-b" style={{ borderColor: theme.line }}>
        <div className="absolute left-0 right-0 border-t border-dashed" style={{ top: `${py(0)}%`, borderColor: theme.line }} />
        <div className="absolute top-0 bottom-0 border-l border-dashed" style={{ left: `${px(groupCenter)}%`, borderColor: theme.line }} />
        {corner('we-early', 'top-1.5 left-2')}
        {corner('we-late', 'top-1.5 right-2 text-right')}
        {corner('wd-early', 'bottom-1.5 left-2')}
        {corner('wd-late', 'bottom-1.5 right-2 text-right')}
        {points.map((p, i) => (
          <span
            key={i}
            className="absolute w-2.5 h-2.5 rounded-full -translate-x-1/2 -translate-y-1/2"
            style={{ left: `${px(p.cx)}%`, top: `${py(p.cy)}%`, background: theme.dot }}
          />
        ))}
        {me && (
          <div className="absolute -translate-x-1/2 -translate-y-1/2 z-10 flex flex-col items-center" style={{ left: `${px(me.cx)}%`, top: `${py(me.cy)}%` }}>
            <span className="rounded-full" style={{ boxShadow: `0 0 0 2px ${theme.highlight}` }}>
              <UserAvatar userId={Number(me.uid)} nickname={me.nickname} size={40} avatarDataUrl={me.avatar} className="w-8 h-8 text-xs" />
            </span>
            <span className="absolute top-full mt-0.5 text-[11px] font-bold whitespace-nowrap" style={{ color: theme.highlight }}>你</span>
          </div>
        )}
        {yTicks.map(k => (
          <span key={k} className={`absolute -left-7 w-6 text-right text-[10px] font-mono -translate-y-1/2 ${theme.label}`} style={{ top: `${py(k)}%` }}>
            {k >= 0 ? `${2 ** k}×` : `${['½', '¼', '⅛'][-k - 1]}×`}
          </span>
        ))}
      </div>
      <div className="absolute left-7 right-0 bottom-0 h-5">
        {ticks.filter(m => Math.abs(px(m) - px(groupCenter)) > 9).map(m => (
          <span key={m} className={`absolute text-[10px] -translate-x-1/2 ${theme.label}`} style={{ left: `${px(m)}%` }}>{clock(m)}</span>
        ))}
        <span className="absolute text-[10px] -translate-x-1/2 whitespace-nowrap" style={{ left: `${px(groupCenter)}%`, color: theme.highlight }}>
          群平均
        </span>
      </div>
    </div>
  );
};

export default RhythmScatter;
