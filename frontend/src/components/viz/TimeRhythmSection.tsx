import React, { useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import type { TimeAwardEntry, TimeAwardKey, TimeRhythm } from '../../types/data';
import UserAvatar from '../ui/UserAvatar';
import WeekHourGrid, { type WeekHourTheme } from './rhythm/WeekHourGrid';
import RhythmScatter, { type RhythmScatterTheme } from './rhythm/RhythmScatter';
import { TIME_AWARDS, hourText, pct, rhythmPoints } from './rhythm/rhythm';

interface TimeRhythmSectionProps {
  timeRhythm: TimeRhythm;
}

const WEEKDAY_LINE = '#0aaec8';
const WEEKEND_LINE = '#ec4899';

const reveal = {
  initial: { opacity: 0, y: 20 },
  whileInView: { opacity: 1, y: 0 },
  viewport: { once: true, margin: '-80px' },
};

// ---------------------------------------------------------------- heatmap

const LANDING_GRID: WeekHourTheme = {
  cell: (level) => (level === 0 ? 'rgba(255,255,255,0.05)' : `rgba(34,211,238,${[0, 0.18, 0.36, 0.58, 0.8, 1][level]})`),
  bar: 'rgba(34,211,238,0.7)',
  radius: 3,
  label: 'text-gray-500',
  weekendLabel: 'text-pink-300/80',
  ring: 'ring-white/80',
};

const RhythmHeatmap: React.FC<{ timeRhythm: TimeRhythm }> = ({ timeRhythm }) => {
  const group = timeRhythm.group!;
  return (
    <motion.div {...reveal} className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-4 md:p-6 text-left">
      <div className="mb-4 text-lg font-bold text-white">一周 × 24小时</div>
      <WeekHourGrid grid={group.heatmap} weekdayNames={timeRhythm.weekday_names} weekdayDays={group.weekday_days} theme={LANDING_GRID} />
    </motion.div>
  );
};

// ---------------------------------------------------------------- group traits

const GroupTraits: React.FC<{ timeRhythm: TimeRhythm }> = ({ timeRhythm }) => {
  const g = timeRhythm.group!;
  const names = timeRhythm.weekday_names;
  const wildest = g.wildest_night
    ? (() => {
      const [, m, d] = g.wildest_night.date.split('-').map(Number);
      return `${m}月${d}日`;
    })()
    : '--';
  const ratio = g.weekend_ratio;

  const cards: Array<{ icon: string; value: string; label: string; sub: string }> = [
    { icon: '🔥', value: `${names[g.peak_cell.weekday]} ${g.peak_cell.hour}点`, label: '最热闹的一小时', sub: `全年${g.peak_cell.count.toLocaleString()}条` },
    { icon: '🤫', value: hourText(g.quietest_hour.hour), label: '最安静的时刻', sub: `平均每天${g.quietest_hour.per_day}条` },
    { icon: '☀️', value: g.median_first, label: '群醒来', sub: '一天的第一句' },
    { icon: '🌃', value: g.median_last, label: '群睡去', sub: '一天的最后一句' },
    {
      icon: '🛋️',
      value: ratio != null ? `${ratio.toFixed(2)}×` : '--',
      label: '周末效应',
      sub: ratio == null ? '' : ratio >= 1 ? `周末比工作日热闹${pct(ratio - 1)}` : `工作日比周末热闹${pct(1 / ratio - 1)}`,
    },
    { icon: '🐟', value: pct(g.work_share), label: '摸鱼指数', sub: '发在工作日9–18点' },
    { icon: '🌙', value: pct(g.night_share), label: '深夜浓度', sub: `发在0–5点，${g.busy_nights}晚零点后聊了20多条` },
    { icon: '🎆', value: wildest, label: '最疯狂的一夜', sub: g.wildest_night ? `零点后又聊了${g.wildest_night.count}条` : '' },
  ];

  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
      {cards.map((c, i) => (
        <motion.div
          key={c.label}
          {...reveal}
          transition={{ delay: i * 0.04 }}
          className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-4 text-center"
        >
          <div className="text-2xl mb-1">{c.icon}</div>
          <div className="text-xl md:text-2xl font-bold text-white font-mono whitespace-nowrap">{c.value}</div>
          <div className="text-xs text-gray-400 mt-1">{c.label}</div>
          {c.sub && <div className="text-[11px] text-gray-500 mt-0.5 leading-snug">{c.sub}</div>}
        </motion.div>
      ))}
    </div>
  );
};

// ---------------------------------------------------------------- weekday vs weekend

const DayProfileChart: React.FC<{ timeRhythm: TimeRhythm }> = ({ timeRhythm }) => {
  const { weekday, weekend } = timeRhythm.group!.hour_profile;
  const W = 400, H = 220, L = 30, R = 12, T = 34, B = 26;
  const max = Math.max(...weekday, ...weekend, 1);
  const x = (h: number) => L + (h / 23) * (W - L - R);
  const y = (v: number) => T + (1 - v / max) * (H - T - B);
  const path = (s: number[]) => s.map((v, h) => `${h ? 'L' : 'M'}${x(h).toFixed(1)},${y(v).toFixed(1)}`).join('');
  const peakOf = (s: number[]) => s.reduce((b, v, h) => (v > s[b] ? h : b), 0);
  const [hover, setHover] = useState<number | null>(null);
  const ticks = [0, max / 2, max].map((v) => Math.round(v * 10) / 10);

  const series = [
    { key: 'weekday', name: '工作日', data: weekday, color: WEEKDAY_LINE, dash: undefined },
    { key: 'weekend', name: '周末', data: weekend, color: WEEKEND_LINE, dash: '6 4' },
  ];

  return (
    <motion.div {...reveal} className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-4 md:p-5 text-left">
      <div className="text-lg font-bold text-white mb-2">工作日vs周末的一天</div>
      <div className="flex gap-4 text-xs text-gray-300 mb-1">
        {series.map((s) => (
          <span key={s.key} className="flex items-center gap-1.5">
            <svg width="20" height="6"><line x1="0" y1="3" x2="20" y2="3" stroke={s.color} strokeWidth="2" strokeDasharray={s.dash} /></svg>
            {s.name}
          </span>
        ))}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto" onMouseLeave={() => setHover(null)}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke="rgba(255,255,255,0.08)" />
            <text x={L - 6} y={y(t) + 3} textAnchor="end" fontSize="11" fill="#6b7280">{t}</text>
          </g>
        ))}
        {[0, 6, 12, 18, 23].map((h) => (
          <text key={h} x={x(h)} y={H - 8} textAnchor="middle" fontSize="11" fill="#6b7280">{h}点</text>
        ))}
        {series.map((s) => (
          <path key={s.key} d={path(s.data)} fill="none" stroke={s.color} strokeWidth="2" strokeDasharray={s.dash} strokeLinejoin="round" />
        ))}
        {/* direct labels at each series' peak */}
        {hover === null && series.map((s) => {
          const h = peakOf(s.data);
          return (
            <g key={s.key}>
              <circle cx={x(h)} cy={y(s.data[h])} r="4" fill={s.color} stroke="#000" strokeWidth="2" />
              <text x={Math.min(Math.max(x(h), L + 50), W - R - 50)} y={y(s.data[h]) - 9} textAnchor="middle" fontSize="11" fill="#d1d5db">
                {s.name}峰值{h}点，{s.data[h]}
              </text>
            </g>
          );
        })}
        {hover !== null && (
          <g>
            <line x1={x(hover)} x2={x(hover)} y1={T - 6} y2={H - B} stroke="rgba(255,255,255,0.35)" />
            {series.map((s) => (
              <circle key={s.key} cx={x(hover)} cy={y(s.data[hover])} r="4" fill={s.color} stroke="#000" strokeWidth="2" />
            ))}
            <text x={Math.min(Math.max(x(hover), L + 70), W - R - 70)} y={14} textAnchor="middle" fontSize="12" fill="#e5e7eb">
              {hourText(hover)}，工作日{weekday[hover]}，周末{weekend[hover]}
            </text>
          </g>
        )}
        {Array.from({ length: 24 }, (_, h) => (
          <rect
            key={h}
            x={x(h) - (W - L - R) / 46}
            y={T - 10}
            width={(W - L - R) / 23}
            height={H - T - B + 10}
            fill="transparent"
            onMouseEnter={() => setHover(h)}
            onClick={() => setHover(h)}
          />
        ))}
      </svg>
    </motion.div>
  );
};

// ---------------------------------------------------------------- member scatter

const LANDING_SCATTER: RhythmScatterTheme = {
  dot: 'rgba(34,211,238,0.75)',
  line: 'rgba(255,255,255,0.15)',
  label: 'text-gray-500',
  weekendText: 'text-pink-300',
  weekdayText: 'text-cyan-300',
  highlight: '#ffffff',
};

const ChronoScatter: React.FC<{ timeRhythm: TimeRhythm }> = ({ timeRhythm }) => {
  const points = useMemo(() => rhythmPoints(timeRhythm), [timeRhythm]);
  const center = timeRhythm.group?.center_minute;
  if (points.length < 2 || center == null) return null;
  return (
    <motion.div {...reveal} className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-4 md:p-5 text-left">
      <div className="text-lg font-bold text-white mb-3">群友作息坐标</div>
      <RhythmScatter points={points} groupCenter={center} dayStart={timeRhythm.day_start_hour} theme={LANDING_SCATTER} />
    </motion.div>
  );
};

// ---------------------------------------------------------------- personal awards

const AWARD_STYLES: Array<{ key: TimeAwardKey; containerClass: string; titleClass: string }> = [
  { key: 'nightOwl', containerClass: 'from-indigo-900/30 to-slate-900/30 border-indigo-500/30', titleClass: 'text-indigo-300' },
  { key: 'earlyBird', containerClass: 'from-amber-900/30 to-orange-900/20 border-amber-500/30', titleClass: 'text-amber-300' },
  { key: 'weekendWarrior', containerClass: 'from-pink-900/30 to-rose-900/20 border-pink-500/30', titleClass: 'text-pink-300' },
  { key: 'weekdayWarrior', containerClass: 'from-blue-900/30 to-slate-900/30 border-blue-500/30', titleClass: 'text-blue-300' },
  { key: 'steady', containerClass: 'from-teal-900/30 to-emerald-900/20 border-teal-500/30', titleClass: 'text-teal-300' },
  { key: 'slacker', containerClass: 'from-cyan-900/30 to-blue-900/20 border-cyan-500/30', titleClass: 'text-cyan-300' },
  { key: 'clockwork', containerClass: 'from-purple-900/30 to-fuchsia-900/20 border-purple-500/30', titleClass: 'text-purple-300' },
  { key: 'allDay', containerClass: 'from-green-900/30 to-emerald-900/20 border-green-500/30', titleClass: 'text-green-300' },
];

const TimeAwards: React.FC<{ awards: TimeRhythm['awards'] }> = ({ awards }) => {
  const items = AWARD_STYLES.map((style) => ({ cfg: { ...style, ...TIME_AWARDS[style.key] }, ranking: (awards[style.key] ?? []) as TimeAwardEntry[] })).filter((x) => x.ranking.length > 0);
  if (items.length === 0) return null;

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      {items.map(({ cfg, ranking }, i) => {
        const [winner, ...rest] = ranking;
        return (
          <motion.div
            key={cfg.key}
            {...reveal}
            transition={{ delay: i * 0.05 }}
            className={`bg-linear-to-br ${cfg.containerClass} backdrop-blur-md border rounded-xl p-5 text-center flex flex-col`}
          >
            <div className="text-3xl mb-1">{cfg.icon}</div>
            <div className={`text-lg font-bold mb-3 ${cfg.titleClass}`}>{cfg.title}</div>
            <div className="flex flex-col items-center">
              <UserAvatar userId={winner.userId} nickname={winner.nickname} className="w-14 h-14 mb-2 text-xl" />
              <div className="text-xl font-black text-white truncate max-w-full">{winner.nickname}</div>
            </div>
            <div className="text-sm text-gray-200 mt-1 text-balance">{winner.value}</div>
            <div className="text-[11px] text-gray-400 leading-snug">{winner.detail}</div>
            {rest.length > 0 && (
              <div className="mt-3 pt-3 border-t border-white/10 space-y-1.5 text-left">
                {rest.map((r, idx) => (
                  <div key={r.userId} className="w-full flex items-center gap-2 text-xs px-1 py-0.5 text-left">
                    <span className="text-gray-500 font-mono w-3 shrink-0">{idx + 2}</span>
                    <UserAvatar userId={r.userId} nickname={r.nickname} className="w-6 h-6 text-[9px] shrink-0" />
                    <span className="min-w-0 flex-1 text-gray-200 truncate">{r.nickname}</span>
                    <span className="shrink-0 text-[11px] text-gray-400 font-mono" title={r.value}>{r.short}</span>
                  </div>
                ))}
              </div>
            )}
          </motion.div>
        );
      })}
    </div>
  );
};

// ---------------------------------------------------------------- section

const TimeRhythmSection: React.FC<TimeRhythmSectionProps> = ({ timeRhythm }) => {
  if (!timeRhythm.group) return null;
  return (
    <section className="mt-20 pointer-events-auto max-w-6xl mx-auto">
      <motion.h2
        {...reveal}
        className="text-3xl font-bold mb-8 text-center"
      >
        <span aria-hidden="true" className="mr-2">🕰️</span>
        <span className="text-transparent bg-clip-text bg-linear-to-r from-indigo-300 to-cyan-400">群聊生物钟</span>
      </motion.h2>

      <RhythmHeatmap timeRhythm={timeRhythm} />

      <h3 className="text-xl font-bold text-gray-200 mt-10 mb-4">全群作息</h3>
      <GroupTraits timeRhythm={timeRhythm} />

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mt-4">
        <DayProfileChart timeRhythm={timeRhythm} />
        <ChronoScatter timeRhythm={timeRhythm} />
      </div>

      <h3 className="text-xl font-bold text-gray-200 mt-10 mb-4">作息奖项</h3>
      <TimeAwards awards={timeRhythm.awards} />
    </section>
  );
};

export default TimeRhythmSection;
