import React, { useMemo, useState } from 'react';
import { hourText, levelScale } from './rhythm';

export interface WeekHourTheme {
  cell: (level: number) => string; // level 0 (empty) .. 5
  bar: string; // daily-average and hourly-total bars
  radius: number; // cell corner radius, px
  label: string; // tailwind text colour for axis labels
  weekendLabel: string; // tailwind text colour for周六/周日
  ring: string; // tailwind ring colour for the focused cell
}

interface WeekHourGridProps {
  grid: number[][]; // 7 x 24, weekday 0 = Monday
  weekdayNames: string[];
  weekdayDays: number[]; // how many of each weekday the period holds
  theme: WeekHourTheme;
}

/**
 * A weekday x hour activity grid. From `sm` up it is GitHub-style (weekdays as
 * rows, 24 hour columns); on phones it turns into a week view (weekdays as
 * columns, hours running down) so the cells stay big enough to tap.
 */
const WeekHourGrid: React.FC<WeekHourGridProps> = ({ grid, weekdayNames, weekdayDays, theme }) => {
  const level = useMemo(() => levelScale(grid), [grid]);
  const perDay = grid.map((row, d) => row.reduce((s, v) => s + v, 0) / Math.max(weekdayDays[d], 1));
  const byHour = Array.from({ length: 24 }, (_, h) => grid.reduce((s, row) => s + row[h], 0));
  const maxPerDay = Math.max(...perDay, 1e-9);
  const maxByHour = Math.max(...byHour, 1);
  const total = byHour.reduce((s, v) => s + v, 0);

  const peak = useMemo(() => {
    let best = { d: 0, h: 0, v: -1 };
    grid.forEach((row, d) => row.forEach((v, h) => { if (v > best.v) best = { d, h, v }; }));
    return best;
  }, [grid]);
  const [hover, setHover] = useState<{ d: number; h: number } | null>(null);
  const focus = hover ?? { d: peak.d, h: peak.h };
  const focusValue = grid[focus.d][focus.h];
  const fmtAvg = (v: number) => (v >= 10 ? v.toFixed(0) : v.toFixed(1));

  const cell = (d: number, h: number, className: string) => {
    const v = grid[d][h];
    const isFocus = focus.d === d && focus.h === h;
    return (
      <div
        key={`${d}-${h}`}
        onMouseEnter={() => setHover({ d, h })}
        onClick={() => setHover({ d, h })}
        title={`${weekdayNames[d]}${hourText(h)}，${v}条`}
        className={`${className} ${isFocus ? `ring-2 ${theme.ring}` : ''}`}
        style={{ backgroundColor: theme.cell(level(v)), borderRadius: theme.radius }}
      />
    );
  };
  const dayLabel = (d: number) => (d >= 5 ? theme.weekendLabel : theme.label);

  return (
    <div onMouseLeave={() => setHover(null)}>
      {/* sm and up: weekdays as rows */}
      <div className="hidden sm:grid gap-[3px]" style={{ gridTemplateColumns: '2.25rem repeat(24, minmax(0, 1fr)) 4rem' }}>
        <div />
        {Array.from({ length: 24 }, (_, h) => (
          <div key={h} className={`text-[10px] text-center font-mono leading-4 ${theme.label}`}>{h % 3 === 0 ? h : ''}</div>
        ))}
        <div className={`text-[10px] text-right leading-4 ${theme.label}`}>日均</div>
        {grid.map((row, d) => (
          <React.Fragment key={d}>
            <div className={`text-xs leading-none self-center ${dayLabel(d)}`}>{weekdayNames[d]}</div>
            {row.map((_, h) => cell(d, h, 'aspect-square'))}
            <div className="flex items-center gap-1.5 pl-2">
              <div className="w-7 shrink-0">
                <div className="h-1.5" style={{ width: `${(perDay[d] / maxPerDay) * 100}%`, minWidth: 2, background: theme.bar, borderRadius: theme.radius }} />
              </div>
              <span className={`text-[10px] font-mono ${theme.label}`}>{fmtAvg(perDay[d])}</span>
            </div>
          </React.Fragment>
        ))}
        <div className={`text-[10px] self-end leading-none ${theme.label}`}>合计</div>
        {byHour.map((v, h) => (
          <div key={h} className="h-8 flex items-end" title={`${hourText(h)}，全年${v}条`}>
            <div className="w-full opacity-70" style={{ height: `${v > 0 ? Math.max((v / maxByHour) * 100, 4) : 0}%`, background: theme.bar }} />
          </div>
        ))}
        <div />
      </div>

      {/* phones: weekdays as columns, hours running down */}
      <div className="grid sm:hidden gap-[3px]" style={{ gridTemplateColumns: '1.75rem repeat(7, minmax(0, 1fr)) 2.5rem' }}>
        <div />
        {weekdayNames.map((name, d) => (
          <div key={d} className={`text-[11px] text-center leading-5 ${dayLabel(d)}`}>{name.replace('周', '')}</div>
        ))}
        <div className={`text-[10px] text-right leading-5 ${theme.label}`}>合计</div>
        {Array.from({ length: 24 }, (_, h) => (
          <React.Fragment key={h}>
            <div className={`text-[10px] font-mono leading-none self-center ${theme.label}`}>{h % 3 === 0 ? `${h}点` : ''}</div>
            {weekdayNames.map((_, d) => cell(d, h, 'h-3.5'))}
            <div className="flex items-center pl-1.5">
              <div className="h-2 opacity-70" style={{ width: `${v2w(byHour[h], maxByHour)}%`, background: theme.bar }} />
            </div>
          </React.Fragment>
        ))}
        <div className={`text-[10px] leading-4 pt-1 ${theme.label}`}>日均</div>
        {perDay.map((v, d) => (
          <div key={d} className={`text-[10px] font-mono text-center pt-1 ${theme.label}`}>{fmtAvg(v)}</div>
        ))}
        <div />
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-x-3 gap-y-2 text-xs">
        <div className={`font-mono ${theme.label}`}>
          <span className="text-white font-bold">{weekdayNames[focus.d]} {hourText(focus.h)}</span>
          {'，'}{focusValue.toLocaleString()}条
          {total > 0 && <span>（占全年{((focusValue / total) * 100).toFixed(1)}%）</span>}
          {!hover && <span> ← 最热的一格</span>}
        </div>
        <div className={`flex items-center gap-1 ${theme.label}`}>
          少
          {[0, 1, 2, 3, 4, 5].map(l => (
            <span key={l} className="inline-block w-3 h-3" style={{ backgroundColor: theme.cell(l), borderRadius: theme.radius }} />
          ))}
          多
        </div>
      </div>
    </div>
  );
};

const v2w = (v: number, max: number) => (v > 0 ? Math.max((v / max) * 100, 4) : 0);

export default WeekHourGrid;
