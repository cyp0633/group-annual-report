import React, { useEffect, useRef, useMemo, useState } from 'react';
import { useData } from '../contexts/DataContext';
import { Link } from 'react-router-dom';
import { Star } from 'lucide-react';
import TopicGalaxy from '../components/TopicGalaxy';
import { SkyContext, useSky } from '../components/sky';
import MediaStatsSection from '../components/viz/MediaStatsSection';
import AwardsSection from '../components/viz/AwardsSection';
import TimeRhythmSection from '../components/viz/TimeRhythmSection';
import UserAvatar from '../components/ui/UserAvatar';
import Glass from '../components/viz/Glass';
import { MomentsSection } from '../components/viz/TopicHighlights';
import { dateLabel } from '../components/timeline/topics';
import { yoy } from '../components/report/format';
import { reveal, revealParts, inTurn } from '../components/viz/reveal';
import { animate, motion, useInView, useReducedMotion } from 'framer-motion';

const TILES_AFTER = 0.2; // seconds: the title first, then the numbers of the year

/** Counts up once it is in view. Takes the width of the whole number from the start, so nothing around it moves. */
const AnimatedNumber = ({ value, delay = 0 }: { value: number; delay?: number }) => {
  const ref = useRef<HTMLSpanElement>(null);
  const isInView = useInView(ref, { once: true });
  const still = useReducedMotion();

  useEffect(() => {
    const el = ref.current;
    if (!isInView || !el) return;
    const show = (n: number) => { el.textContent = Math.round(n).toLocaleString(); };
    if (still) {
      show(value);
      return;
    }
    const counting = animate(0, value, { duration: 1.2, delay, ease: 'easeOut', onUpdate: show });
    return () => counting.stop();
  }, [isInView, value, delay, still]);

  return (
    <span className="inline-grid text-right tabular-nums">
      <span aria-hidden="true" className="invisible col-start-1 row-start-1">{value.toLocaleString()}</span>
      <span ref={ref} className="col-start-1 row-start-1">0</span>
    </span>
  );
};

const Landing: React.FC = () => {
  const {
    meta,
    homeTopics,
    users,
    isLoading,
    globalStats,
    mediaStats,
    loadGlobalStats,
    loadMediaStats,
    hallOfFame,
    loadHallOfFame,
    timeRhythm,
    loadTimeRhythm,
  } = useData();

  const [skyBox, setSkyBox] = useState<HTMLElement | null>(null);
  const sky = useSky(isLoading ? null : homeTopics, skyBox);
  const [skyOnly, setSkyOnly] = useState(false);
  const [pihuawangMetric, setPihuawangMetric] = useState<'length' | 'messages'>('length');

  useEffect(() => {
    if (!skyOnly) return;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setSkyOnly(false);
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [skyOnly]);

  // Load additional stats on mount
  useEffect(() => {
    loadGlobalStats();
    loadMediaStats();
    loadHallOfFame();
    loadTimeRhythm();
  }, []);

  // Compute Year in Numbers stats
  const yearStats = useMemo(() => {
    if (!globalStats) {
      return null;
    }

    const before = globalStats.previous_year;
    const peakHour = globalStats.top_active_hours?.[0]?.hour;
    const change = (now: number, then?: number) => (then === undefined ? null : yoy(now, then)?.replace(/^\+0%$/, '持平') ?? null);
    const messages = meta?.total_messages || 0;
    const members = meta?.total_users || 0;
    const withdrawn = meta?.withdrawn_message_count ?? 0;
    const reactions = globalStats.reaction_total ?? 0;

    return {
      tiles: [
        { icon: '📊', label: '消息总数', value: messages, change: change(messages, before?.total_messages) },
        { icon: '👥', label: '活跃成员', value: members, change: change(members, before?.total_users) },
        { icon: '🗑️', label: '撤回消息', value: withdrawn, change: change(withdrawn, before?.withdrawn_message_count) },
        {
          icon: '⏰',
          label: '最活跃时段',
          value: peakHour !== undefined ? `${peakHour}:00` : '--',
          // An hour has no percentage: name the one of last year
          change: before ? (before.peak_hour === peakHour ? '没有变' : `原来是${before.peak_hour}:00`) : null,
        },
        { icon: '💬', label: '平均字数', value: Math.round(globalStats.avg_message_length), change: change(globalStats.avg_message_length, before?.avg_message_length) },
        { icon: '💖', label: '表情回应', value: reactions, change: change(reactions, before?.reaction_total) },
      ],
      // The same days of last year, as an unfinished year would lose against a whole one
      comparedWith: before ? `${before.start.slice(0, 4)}年${dateLabel(before.start)}至${dateLabel(before.end)}` : null,
    };
  }, [globalStats, meta]);

  const monthlyPihuawang = useMemo(() => {
    const monthSeries = globalStats?.month_series;
    if (!monthSeries || !users) return null;

    const fmtMonth = (month: string) => {
      const m = month.match(/^(\d{4})-(\d{2})$/);
      return m ? `${Number(m[2])}月` : month;
    };

    const sorted = [...monthSeries].sort((a, b) => a.month.localeCompare(b.month));
    const items = sorted
      .map((m) => {
        const metric = pihuawangMetric === 'messages' ? m.top_speaker?.by_messages : m.top_speaker?.by_length;
        if (!metric) return null;
        const nickname = users[String(metric.user_id)]?.nickname || String(metric.user_id);
        return {
          month: m.month,
          monthLabel: fmtMonth(m.month),
          userId: metric.user_id,
          nickname,
          value: metric.value,
        };
      })
      .filter(Boolean) as Array<{ month: string; monthLabel: string; userId: number; nickname: string; value: number }>;

    return items;
  }, [globalStats, users, pihuawangMetric]);

  const dateRange = useMemo(() => {
    const formatDate = (value?: string | null) => {
      if (!value) return null;
      const date = new Date(value);
      if (Number.isNaN(date.getTime())) return null;
      return date.toLocaleDateString('zh-CN');
    };

    const start = formatDate(meta?.start_timestamp);
    const end = formatDate(meta?.end_timestamp);
    if (!start && !end) return null;
    if (start && end) return `${start} - ${end}`;
    return start ?? end;
  }, [meta?.start_timestamp, meta?.end_timestamp]);

  // The title does not wait for the names and the stars, which take the longest. What needs them
  // comes in together, as a section that is late would push the others down.
  const ready = !isLoading;
  if (isLoading && !meta) return <div className="min-h-screen bg-black text-cyan-400 flex items-center justify-center animate-pulse">Loading Universe...</div>;

  return (
    <div className="min-h-screen bg-black text-white flex flex-col items-center justify-center relative overflow-hidden py-24 md:py-32">
      {/* Background decoration */}
      <div className="absolute top-0 left-0 w-full h-full bg-[radial-gradient(ellipse_at_center,var(--tw-gradient-stops))] from-slate-900 via-black to-black -z-10"></div>

      {/* Galaxy Viz Background */}
      <div ref={setSkyBox} className={`absolute inset-0 transition-opacity duration-500 ${skyOnly ? '' : 'opacity-35 md:opacity-50'}`}>
        {homeTopics && sky && <TopicGalaxy topics={homeTopics} sky={sky} users={users} open={skyOnly} />}
      </div>

      {ready && homeTopics && (
        <button
          onClick={() => setSkyOnly(!skyOnly)}
          aria-label="只看星空" aria-pressed={skyOnly} title="只看星空"
          className={`fixed right-4 bottom-4 z-30 flex h-12 w-12 items-center justify-center rounded-full border transition-colors md:right-8 md:bottom-8 ${skyOnly ? 'border-white bg-white text-black' : 'border-white/25 bg-black text-white hover:border-white/60'}`}
        >
          <Star size={20} aria-hidden="true" />
        </button>
      )}

      <SkyContext.Provider value={sky}>
      <div className={`z-10 text-center w-full max-w-4xl px-4 pointer-events-none transition-[opacity,visibility] duration-500 ${skyOnly ? 'invisible opacity-0' : ''}`}> {/* Disable pointer events to let clicks pass to chart */}
        <h1 className="text-6xl md:text-8xl font-black mb-6 tracking-tighter drop-shadow-2xl">
          <span className="bg-linear-to-r from-cyan-400 via-blue-500 to-purple-600 bg-clip-text text-transparent">
            {meta?.end_timestamp?.slice(0, 4)}
          </span>
          <br />
          <span className="text-white">年度群聊报告</span>
        </h1>

        <p className="text-xl md:text-2xl text-gray-400 mb-6 font-light drop-shadow-md">
          穿越<span className="font-mono text-cyan-300 font-bold"><AnimatedNumber value={meta?.total_messages || 0} /></span>条消息的星河，<br />
          重温这一年的难忘瞬间。
        </p>

        {dateRange && (
          <div className="text-sm md:text-base text-gray-500 mb-10 font-mono">
            统计周期{dateRange}
          </div>
        )}

        <div className="flex flex-col md:flex-row gap-4 justify-center items-center pointer-events-auto w-full"> {/* Re-enable pointer events for buttons */}
          <div className="flex flex-col gap-4 w-full max-w-sm sm:max-w-none sm:flex-row sm:w-auto justify-center items-stretch">
            <Link to="/report" className="px-8 py-4 bg-white text-black rounded-full font-bold hover:scale-105 transition-transform shadow-[0_0_20px_rgba(255,255,255,0.3)] w-full sm:w-auto">
              我的报告
            </Link>
            <Link to="/timeline" className="px-8 py-4 border border-white/20 text-white rounded-full relative isolate bg-black hover:bg-[#1a1a1a] transition-colors w-full sm:w-auto">
              <Glass />
              话题时间线
            </Link>
            <Link
              to="/graph"
              className="px-8 py-4 border border-white/20 text-white rounded-full relative isolate bg-black hover:bg-[#1a1a1a] transition-colors w-full sm:w-auto"
            >
              <Glass />
              关系网
            </Link>
          </div>
        </div>

        <div className="mt-8 text-xs text-gray-600 font-mono">
          Cmd/Ctrl + K随时搜索
        </div>

        {/* Year in Numbers Grid */}
        {yearStats && (
          <div className="mt-16 pointer-events-auto">
            <div className="grid grid-cols-2 md:grid-cols-3 gap-4 max-w-2xl mx-auto">
              {yearStats.tiles.map((tile, i) => (
                <motion.div
                  key={tile.label}
                  {...revealParts}
                  variants={inTurn}
                  custom={TILES_AFTER + i * 0.08}
                  className="relative isolate bg-[#0d0d0d] border border-white/10 rounded-xl p-4 text-center"
                >
                  <Glass />
                  <div className="text-3xl mb-2">{tile.icon}</div>
                  <div className="text-2xl font-bold text-white">
                    {typeof tile.value === 'number' ? <AnimatedNumber value={tile.value} delay={TILES_AFTER + i * 0.08} /> : tile.value}
                  </div>
                  <div className="text-xs text-gray-500 uppercase tracking-wider">{tile.label}</div>
                  {tile.change && <div className="mt-1.5 text-xs text-cyan-300/90 tabular-nums">{tile.change}</div>}
                </motion.div>
              ))}
            </div>
            {yearStats.comparedWith && (
              <p className="mt-3 text-xs text-gray-500">变化是和{yearStats.comparedWith}相比</p>
            )}
          </div>
        )}

        {ready && homeTopics && homeTopics.moments.length > 0 && <MomentsSection moments={homeTopics.moments} users={users} />}

        {/* Hall of Fame（抽象为组件） */}
        {ready && hallOfFame && <AwardsSection hallOfFame={hallOfFame} />}

        {/* Monthly "屁话王" */}
        {ready && monthlyPihuawang && monthlyPihuawang.length > 0 && (
          <div className="mt-16 pointer-events-auto">
            <motion.h2
              {...reveal}
              className="text-3xl font-bold mb-4"
            >
              <span aria-hidden="true" className="mr-2">🗓️</span>
              <span className="text-transparent bg-clip-text bg-linear-to-r from-emerald-300 to-cyan-400">每月「屁话王」</span>
            </motion.h2>

            <div className="flex items-center justify-center gap-2 mb-8">
              <button
                onClick={() => setPihuawangMetric('length')}
                className={[
                  "relative isolate px-4 py-2 rounded-full text-sm border transition-colors",
                  pihuawangMetric === 'length'
                    ? "bg-[#0a2a1f] border-emerald-400/40 text-emerald-200"
                    : "bg-[#0d0d0d] border-white/10 text-gray-400 hover:text-white hover:bg-[#1a1a1a]",
                ].join(' ')}
              >
                <Glass />
                按字数/词数
              </button>
              <button
                onClick={() => setPihuawangMetric('messages')}
                className={[
                  "relative isolate px-4 py-2 rounded-full text-sm border transition-colors",
                  pihuawangMetric === 'messages'
                    ? "bg-[#0a2a1f] border-emerald-400/40 text-emerald-200"
                    : "bg-[#0d0d0d] border-white/10 text-gray-400 hover:text-white hover:bg-[#1a1a1a]",
                ].join(' ')}
              >
                <Glass />
                按消息数
              </button>
            </div>

            <div data-slides onScroll={e => e.currentTarget.style.setProperty('--slide', `${e.currentTarget.scrollLeft}px`)} className="overflow-x-auto pb-4 -mx-4 px-4">
              {/* All twelve start from the row: those past its edge would come in one by one on the way there */}
              <motion.div {...revealParts} className="flex gap-4 min-w-max">
                {monthlyPihuawang.map((item, idx) => (
                  <motion.div
                    key={item.month}
                    variants={inTurn}
                    custom={idx * 0.04}
                    className="relative isolate bg-linear-to-br from-emerald-900/25 to-cyan-900/20 bg-black border border-emerald-500/25 rounded-xl p-4 text-center hover:scale-105 transition-[scale] flex flex-col items-center w-36 shrink-0"
                  >
                    <Glass />
                    {/* <div className="text-4xl mb-3">🗣️</div> */}
                    <div className="text-xl font-bold text-emerald-300 mb-1">{item.monthLabel}</div>
                    <div className="text-xs text-emerald-200/70 mb-2">屁话王</div>
                    <UserAvatar
                      userId={item.userId}
                      nickname={item.nickname}
                      className="w-12 h-12 mb-2 text-xl"
                    />
                    <div className="text-base font-black text-white mb-1 truncate w-full px-1">{item.nickname}</div>
                    <div className="text-xs text-gray-400">
                      {pihuawangMetric === 'messages'
                        ? `${item.value.toLocaleString()}条`
                        : `${item.value.toLocaleString()}字`}
                    </div>
                  </motion.div>
                ))}
              </motion.div>
            </div>
          </div>
        )}

        {/* 时间分布：热力图、全群作息与作息奖项 */}
        {ready && timeRhythm && <TimeRhythmSection timeRhythm={timeRhythm} />}

        {/* 媒体统计区域 */}
        {ready && mediaStats && <MediaStatsSection mediaStats={mediaStats} users={users} />}
      </div>
      </SkyContext.Provider>
    </div>
  );
};

export default Landing;
