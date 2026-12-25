import React, { useEffect, useRef, useState } from 'react';
import { motion, useInView, useReducedMotion } from 'framer-motion';
import type { UserMap } from '../../types/data';
import type { ReplayLine } from '../../types/topics';
import { cn } from '../../utils/cn';
import { messageText } from '../report/format';
import Face from './People';
import { dateLabel } from './topics';

const BUBBLE = 'relative w-fit max-w-full rounded-lg bg-[#26262C] px-3 py-2 text-[15px] leading-relaxed text-[#ECEAE4] [overflow-wrap:anywhere]';
const PAUSE = 10 * 60; // seconds of silence after which the time is shown again, as QQ does

const seconds = (time: string) => Date.parse(`${time.replace(' ', 'T')}Z`) / 1000;

// A pile, in ms: the first bubble stands alone for a while, then the others slip under it.
const ALONE = 600;
const EACH = 300; // for one of them on average, when there are few
const ALL = 1500; // for all of them at most
const SLIP = 160;

const played = new Set<string>(); // the piles that were seen since the site was loaded

/** When each of the others comes, in ms: as far apart as they were in the group, squeezed into a moment. */
const arrivals = (line: ReplayLine): number[] => {
  const times = [line, ...(line.echo ?? [])].map(l => seconds(l.time));
  const gaps = times.slice(1).map((t, i) => Math.sqrt(Math.max(t - times[i], 0) + 1));
  const sum = gaps.reduce((a, b) => a + b, 0);
  const room = Math.min(ALL, gaps.length * EACH);
  return gaps.map((_, i) => ALONE + (gaps.slice(0, i + 1).reduce((a, b) => a + b, 0) / sum) * room);
};

/** Plays a pile once, as soon as the element with `row` is in view. `there` is how many of the others have come. */
const usePile = (line: ReplayLine) => {
  const key = `${line.uid} ${line.time}`;
  const size = line.echo?.length ?? 0;
  const still = useReducedMotion();
  const [fresh] = useState(() => size > 0 && !still && !played.has(key));
  const [there, setThere] = useState(0);
  const [over, setOver] = useState(!fresh);
  const row = useRef<HTMLDivElement>(null);
  const seen = useInView(row, { once: true, amount: 'all' });

  useEffect(() => {
    if (!seen || !fresh) return;
    const at = arrivals(line);
    const timers = at.map((ms, i) => setTimeout(() => setThere(i + 1), ms));
    timers.push(setTimeout(() => {
      played.add(key);
      setOver(true);
    }, at[at.length - 1] + SLIP + 40));
    return () => timers.forEach(clearTimeout);
  }, [seen, fresh, line, key]);

  return { row, fresh, over, there: over ? size : there };
};

/** One message. When others repeated it, it is a pile with everybody's avatar. */
const Message: React.FC<{ line: ReplayLine; users: UserMap }> = ({ line, users }) => {
  const echo = line.echo ?? [];
  const { row, fresh, over, there } = usePile(line);
  const under = 'absolute inset-0 rounded-lg transition-[translate] duration-150';

  return (
    <li className="grid grid-cols-[36px_minmax(0,1fr)] gap-x-2.5">
      <Face uid={line.uid} users={users} className="h-9 w-9 text-sm" />
      <div className="min-w-0">
        <div className="mb-1 truncate text-xs text-[#9A978F]">{line.name}</div>
        {(line.text || line.quote) && (
          <motion.div
            initial={fresh ? { opacity: 0 } : false} whileInView={{ opacity: 1 }} viewport={{ once: true }} transition={{ duration: 0.2 }}
            className={cn('relative w-fit max-w-full', echo.length > 0 && 'mb-2.5')}
          >
            {/* The words of the first bubble stay as they are: the others come in from below, behind it */}
            {echo.length > 0 && (
              <>
                <span aria-hidden="true" className={cn(under, 'bg-[#19191D]', there >= Math.min(2, echo.length) && 'translate-x-2 translate-y-2')} />
                <span aria-hidden="true" className={cn(under, 'bg-[#202025]', there >= 1 && 'translate-x-1 translate-y-1')} />
              </>
            )}
            {there > 0 && !over && (
              <motion.span
                key={there} aria-hidden="true" className="absolute inset-0 rounded-lg bg-[#2E2E35] ring-1 ring-[#0F0F11]"
                initial={{ opacity: 0, x: 8, y: 14 }} animate={{ opacity: 1, x: 0, y: 0 }} transition={{ duration: SLIP / 1000, ease: 'easeOut' }}
              />
            )}
            <div className={BUBBLE}>
              {line.quote && (
                <div className="mb-1.5 rounded bg-[#1A1A1E] px-2 py-1.5 text-xs leading-relaxed text-[#9A978F]">
                  <div className="truncate">{line.quote.name}</div>
                  <div className="line-clamp-2 text-[#C9C6BE]">{messageText(line.quote.text, users)}</div>
                </div>
              )}
              {messageText(line.text, users)}
            </div>
          </motion.div>
        )}
        {line.image && (
          <div className={cn('w-fit max-w-full rounded-lg border border-dashed border-[#55534D] px-3 py-2 text-[13px] text-[#9A978F]', line.text && 'mt-1.5')}>
            图片：{line.image}
          </div>
        )}
        {echo.length > 0 && (
          <div ref={row} className="flex flex-wrap items-center gap-y-1 pt-1">
            {/* Those who are not there yet keep their room, behind the number */}
            {[line, ...echo].map((e, n) => (
              <span key={e.uid} title={e.name} className={cn('-mr-1 inline-flex transition-[scale,opacity] duration-200', n > there && 'order-2 scale-50 opacity-0')}>
                <Face uid={e.uid} users={users} className="h-5 w-5 text-[10px] ring-2 ring-[#0F0F11]" />
              </span>
            ))}
            <span className="order-1 ml-2.5 text-xs text-[#9A978F] tabular-nums">{there + 1}人</span>
          </div>
        )}
      </div>
    </li>
  );
};

/** What was said, the way it looked in QQ. */
const ChatReplay: React.FC<{ lines: ReplayLine[]; users: UserMap }> = ({ lines, users }) => (
  <ol className="flex flex-col gap-3">
    {lines.map((line, n) => {
      const before = lines[n - 1];
      const last = before && [before, ...(before.echo ?? [])].reduce((a, b) => (b.time > a ? b.time : a), '');
      const paused = !last || seconds(line.time) - seconds(last) > PAUSE;
      return (
        <React.Fragment key={`${line.time}-${n}`}>
          {paused && <li className="pt-1 text-center text-[11px] text-[#9A978F] tabular-nums">{last && last.slice(0, 10) !== line.time.slice(0, 10) && `${dateLabel(line.time)} `}{line.time.slice(11, 16)}</li>}
          <Message line={line} users={users} />
        </React.Fragment>
      );
    })}
  </ol>
);

export default ChatReplay;
