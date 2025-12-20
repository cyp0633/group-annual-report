import React, { useEffect, useRef, useMemo, useState } from 'react';
import { useData } from '../contexts/DataContext';
import { Link } from 'react-router-dom';
import TopicGalaxy from '../components/TopicGalaxy';
import MediaStatsSection from '../components/viz/MediaStatsSection';
import AwardsSection from '../components/viz/AwardsSection';
import UserAvatar from '../components/ui/UserAvatar';
import { useInView, useMotionValue, useSpring, motion } from 'framer-motion';

const AnimatedNumber = ({ value }: { value: number }) => {
  const ref = useRef<HTMLSpanElement>(null);
  const motionValue = useMotionValue(0);
  const springValue = useSpring(motionValue, { damping: 50, stiffness: 100 });
  const isInView = useInView(ref, { once: true, margin: "-100px" });

  useEffect(() => {
    if (isInView) {
      motionValue.set(value);
    }
  }, [isInView, value, motionValue]);

  useEffect(() => {
    springValue.on("change", (latest) => {
      if (ref.current) {
        ref.current.textContent = Math.round(latest).toLocaleString();
      }
    });
  }, [springValue]);

  return <span ref={ref}>0</span>;
};

const Landing: React.FC = () => {
  const {
    meta,
    galaxySegments,
    users,
    isLoading,
    globalStats,
    userMessagingStyle,
    socialCentrality,
    userPersona,
    userActivityMetrics,
    userCheckInStreakDays,
    achievements,
    mediaStats,
    loadGlobalStats,
    loadUserMessagingStyle,
    loadSocialCentrality,
    loadUserPersona,
    loadUserActivityMetrics,
    loadUserCheckInStreakDays,
    loadAchievements,
    loadMediaStats,
    hallOfFame: hallOfFameFromFile,
    loadHallOfFame,
  } = useData();

  const [pihuawangMetric, setPihuawangMetric] = useState<'length' | 'messages'>('length');

  // Load additional stats on mount
  useEffect(() => {
    loadGlobalStats();
    loadUserMessagingStyle();
    loadSocialCentrality();
    loadUserPersona();
    loadUserActivityMetrics();
    loadUserCheckInStreakDays();
    loadAchievements();
    loadMediaStats();
    loadHallOfFame();
  }, []);

  // Compute Hall of Fame winners
  const hallOfFame = useMemo(() => {
    const hallOfFameKeys = [
      'withdrawNinja',
      'fastestResponder',
      'mostInfluential',
      'nightOwlKing',
      'conversationArchitect',
      'networkHub',
      'emojiArtist',
      'inquisitor',
      'novelist',
      'repeatParrot',
      'attendanceKing',
      'checkInKing',
      'featuredMessageKing',
      'rednoteScholar',
    ];
    const hasHallOfFameFile = !!hallOfFameFromFile;
    const fileHasAllKeys = hasHallOfFameFile
      && hallOfFameKeys.every((key) => Object.prototype.hasOwnProperty.call(hallOfFameFromFile, key));

    if (fileHasAllKeys) {
      return hallOfFameFromFile;
    }

    if (!userMessagingStyle || !socialCentrality || !userPersona || !users) {
      return hallOfFameFromFile ?? null;
    }

    const EPS = 1e-12;
    const nearlyEqual = (a: number, b: number) => Math.abs(a - b) <= EPS;

    const topTies = <T,>(
      items: T[],
      score: (item: T) => number | null | undefined,
      direction: 'asc' | 'desc',
      isTie: (a: number, b: number) => boolean = nearlyEqual,
    ): { bestScore: number; winners: T[] } | null => {
      const scored = items
        .map((item) => ({ item, s: score(item) }))
        .filter((x): x is { item: T; s: number } => typeof x.s === 'number' && Number.isFinite(x.s));

      if (scored.length === 0) return null;

      scored.sort((a, b) => (direction === 'asc' ? a.s - b.s : b.s - a.s));
      const bestScore = scored[0].s;
      const winners = scored.filter((x) => isTie(x.s, bestScore)).map((x) => x.item);
      return { bestScore, winners };
    };

    const fmtUser = (userId: number, value: string) => ({
      userId,
      nickname: users[userId]?.nickname || String(userId),
      value,
    });

    // Fastest Responder (lowest median reply latency)
    const fastestResponder = topTies(
      Object.values(userMessagingStyle),
      (s) => s.median_reply_latency_seconds,
      'asc',
    );

    // Most Influential (PageRank)
    const mostInfluential = topTies(Object.values(socialCentrality), (s) => s.pagerank, 'desc');

    // Night Owl King
    const nightOwlCandidates = Object.values(userMessagingStyle).filter((s) => s.chronotype_label === 'Night Owl');
    const nightOwlKing = topTies(nightOwlCandidates, (s) => s.chronotype_hour, 'desc');

    // Conversation Architect (most firestarter topics)
    const conversationArchitect = topTies(Object.values(userPersona), (p) => p.firestarter_topics_count, 'desc', (a, b) => a === b);

    // Network Hub (Social Butterfly) - Highest degree
    const networkHub = topTies(Object.values(socialCentrality), (s) => s.degree, 'desc', (a, b) => a === b);

    // Emoji Artist - Highest emoji count
    const emojiArtist = topTies(Object.values(userMessagingStyle), (s) => s.emoji_count, 'desc', (a, b) => a === b);

    // The Inquisitor - Highest question rate
    const inquisitor = topTies(Object.values(userMessagingStyle), (s) => s.question_rate, 'desc');

    // The Novelist - Highest avg message length
    const novelist = topTies(Object.values(userMessagingStyle), (s) => s.avg_message_length_words, 'desc');

    // Attendance King - Max active days
    const attendanceKing = userActivityMetrics
      ? topTies(Object.values(userActivityMetrics), (m) => m.active_days, 'desc', (a, b) => a === b)
      : null;

    // Check-In King - Longest consecutive active streak
    const checkInWinners = userCheckInStreakDays
      ? (() => {
        const entries = Object.entries(userCheckInStreakDays).map(([uid, streakDays]) => ({ uid, streakDays }));
        if (entries.length === 0) return null;
        const maxStreak = Math.max(...entries.map((e) => e.streakDays));
        return entries
          .filter((e) => e.streakDays === maxStreak)
          // Stable display: higher message_count first
          .sort((a, b) => (users[b.uid]?.message_count ?? 0) - (users[a.uid]?.message_count ?? 0));
      })()
      : null;

    // Featured Message King - Most featured messages
    const featuredMessageKing = (() => {
      const usersWithFeatured = Object.entries(users)
        .map(([uid, user]) => ({ user_id: Number(uid), ...user }))
        .filter((u) => (u.featured_message_count ?? 0) > 0);
      if (usersWithFeatured.length === 0) return null;
      return topTies(
        usersWithFeatured,
        (u) => u.featured_message_count,
        'desc',
        (a, b) => a === b
      );
    })();

    const repeatParrot = (() => {
      const entries = Object.entries(users)
        .map(([uid, user]) => ({
          user_id: Number(uid),
          repeat_count: user.repeat_count ?? 0,
        }))
        .filter((u) => u.repeat_count > 0);
      if (entries.length === 0) return null;
      const maxRepeat = Math.max(...entries.map((e) => e.repeat_count));
      return entries
        .filter((e) => e.repeat_count === maxRepeat)
        .sort((a, b) => (users[b.user_id]?.message_count ?? 0) - (users[a.user_id]?.message_count ?? 0))
        .map((w) => fmtUser(w.user_id, `${w.repeat_count}次复读`));
    })();

    const out = {
      withdrawNinja: null,
      fastestResponder: fastestResponder
        ? fastestResponder.winners.map((w) => fmtUser(w.user_id, `${(w.median_reply_latency_seconds! / 60).toFixed(1)}分钟`))
        : null,
      mostInfluential: mostInfluential
        ? mostInfluential.winners.map((w) => fmtUser(w.user_id, w.pagerank.toFixed(2)))
        : null,
      nightOwlKing: nightOwlKing
        ? nightOwlKing.winners.map((w) =>
          fmtUser(
            w.user_id,
            `${Math.floor(w.chronotype_hour)}:${String(Math.round((w.chronotype_hour % 1) * 60)).padStart(2, '0')}`,
          ),
        )
        : null,
      conversationArchitect: conversationArchitect
        ? conversationArchitect.winners.map((w) => fmtUser(w.user_id, `${w.firestarter_topics_count}个话题`))
        : null,
      networkHub: networkHub
        ? networkHub.winners.map((w) => fmtUser(w.user_id, `${w.degree}个连接`))
        : null,
      emojiArtist: emojiArtist
        ? emojiArtist.winners.map((w) => fmtUser(w.user_id, `${w.emoji_count}个表情`))
        : null,
      inquisitor: inquisitor
        ? inquisitor.winners.map((w) => fmtUser(w.user_id, `${w.question_rate.toFixed(1)}% 提问率`))
        : null,
      novelist: novelist
        ? novelist.winners.map((w) => fmtUser(w.user_id, `平均 ${w.avg_message_length_words.toFixed(1)} 字`))
        : null,
      attendanceKing: attendanceKing
        ? attendanceKing.winners
          // Stable display: higher message_count first
          .slice()
          .sort((a, b) => (users[b.user_id]?.message_count ?? 0) - (users[a.user_id]?.message_count ?? 0))
          .map((w) => fmtUser(w.user_id, `${w.active_days}天`))
        : null,
      checkInKing: checkInWinners
        ? checkInWinners.map((w) => fmtUser(Number(w.uid), `${w.streakDays}天`))
        : null,
      featuredMessageKing: featuredMessageKing
        ? featuredMessageKing.winners.map((w) => fmtUser(w.user_id, `${w.featured_message_count}条`))
        : null,
      repeatParrot,
      rednoteScholar: null,
    } as any;

    if (hallOfFameFromFile) {
      hallOfFameKeys.forEach((key) => {
        if (Object.prototype.hasOwnProperty.call(hallOfFameFromFile, key)) {
          out[key] = hallOfFameFromFile[key];
        }
      });
    }

    return out;
  }, [userMessagingStyle, socialCentrality, userPersona, users, userActivityMetrics, userCheckInStreakDays, hallOfFameFromFile]);

  // Compute Year in Numbers stats
  const yearStats = useMemo(() => {
    if (!globalStats || !userMessagingStyle || !achievements) {
      return null;
    }

    const peakHour = globalStats.top_active_hours?.[0]?.hour;
    const avgWords = Object.values(userMessagingStyle).length > 0
      ? Math.round(Object.values(userMessagingStyle).reduce((sum, s) => sum + s.avg_message_length_words, 0) / Object.values(userMessagingStyle).length)
      : 0;

    return {
      peakHour: peakHour !== undefined ? `${peakHour}:00` : '--',
      avgWords,
      nightOwls: achievements.night_owls_count,
      withdrawnMessages: meta?.withdrawn_message_count ?? 0,
    };
  }, [globalStats, userMessagingStyle, achievements, meta]);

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

  if (isLoading) return <div className="min-h-screen bg-black text-cyan-400 flex items-center justify-center animate-pulse">Loading Universe...</div>;

  return (
    <div className="min-h-screen bg-black text-white flex flex-col items-center justify-center relative overflow-hidden py-24 md:py-32">
      {/* Background decoration */}
      <div className="absolute top-0 left-0 w-full h-full bg-[radial-gradient(ellipse_at_center,var(--tw-gradient-stops))] from-slate-900 via-black to-black -z-10"></div>

      {/* Galaxy Viz Background */}
      <div className="absolute inset-0 opacity-60">
        <TopicGalaxy segments={galaxySegments} />
      </div>

      <div className="z-10 text-center w-full max-w-4xl px-4 pointer-events-none"> {/* Disable pointer events to let clicks pass to chart */}
        <h1 className="text-6xl md:text-8xl font-black mb-6 tracking-tighter drop-shadow-2xl">
          <span className="bg-linear-to-r from-cyan-400 via-blue-500 to-purple-600 bg-clip-text text-transparent">
            2025
          </span>
          <br />
          <span className="text-white">年度群聊报告</span>
        </h1>

        <p className="text-xl md:text-2xl text-gray-400 mb-6 font-light drop-shadow-md">
          穿越 <span className="font-mono text-cyan-300 font-bold"><AnimatedNumber value={meta?.total_messages || 0} /></span> 条消息的星河，<br />
          重温 <span className="font-mono text-purple-300 font-bold"><AnimatedNumber value={meta?.total_topics || 0} /></span> 个难忘瞬间。
        </p>

        {dateRange && (
          <div className="text-sm md:text-base text-gray-500 mb-10 font-mono">
            统计周期 {dateRange}
          </div>
        )}

        <div className="flex flex-col md:flex-row gap-4 justify-center items-center pointer-events-auto w-full"> {/* Re-enable pointer events for buttons */}
          <div className="flex flex-col gap-4 w-full max-w-sm sm:max-w-none sm:flex-row sm:w-auto justify-center items-stretch">
            <Link to="/timeline" className="px-8 py-4 bg-white text-black rounded-full font-bold hover:scale-105 transition-transform shadow-[0_0_20px_rgba(255,255,255,0.3)] w-full sm:w-auto">
              话题时间线
            </Link>
            <Link to="/report" className="px-8 py-4 border border-white/20 text-white rounded-full hover:bg-white/10 transition-colors backdrop-blur-sm w-full sm:w-auto">
              我的报告
            </Link>
            <Link
              to="/graph"
              className="px-8 py-4 border border-white/20 text-white rounded-full hover:bg-white/10 transition-colors backdrop-blur-sm w-full sm:w-auto"
            >
              关系网
            </Link>
          </div>
        </div>

        <div className="mt-8 text-xs text-gray-600 font-mono">
          Cmd/Ctrl + K 随时搜索
        </div>

        {/* Year in Numbers Grid */}
        {yearStats && (
          <div className="mt-16 pointer-events-auto">
            <div className="grid grid-cols-2 md:grid-cols-3 gap-4 max-w-2xl mx-auto">
              <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.5 }}
                className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-4 text-center"
              >
                <div className="text-3xl mb-2">📊</div>
                <div className="text-2xl font-bold text-white"><AnimatedNumber value={meta?.total_messages || 0} /></div>
                <div className="text-xs text-gray-500 uppercase tracking-wider">消息总数</div>
              </motion.div>

              <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.6 }}
                className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-4 text-center"
              >
                <div className="text-3xl mb-2">🔥</div>
                <div className="text-2xl font-bold text-white"><AnimatedNumber value={meta?.total_topics || 0} /></div>
                <div className="text-xs text-gray-500 uppercase tracking-wider">话题数量</div>
              </motion.div>

              <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.7 }}
                className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-4 text-center"
              >
                <div className="text-3xl mb-2">👥</div>
                <div className="text-2xl font-bold text-white"><AnimatedNumber value={meta?.total_users || 0} /></div>
                <div className="text-xs text-gray-500 uppercase tracking-wider">活跃成员</div>
              </motion.div>

              <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.75 }}
                className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-4 text-center"
              >
                <div className="text-3xl mb-2">🗑️</div>
                <div className="text-2xl font-bold text-white"><AnimatedNumber value={yearStats.withdrawnMessages || 0} /></div>
                <div className="text-xs text-gray-500 uppercase tracking-wider">撤回消息</div>
              </motion.div>

              <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.8 }}
                className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-4 text-center"
              >
                <div className="text-3xl mb-2">⏰</div>
                <div className="text-2xl font-bold text-white">{yearStats.peakHour}</div>
                <div className="text-xs text-gray-500 uppercase tracking-wider">最活跃时段</div>
              </motion.div>

              <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.9 }}
                className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-4 text-center"
              >
                <div className="text-3xl mb-2">💬</div>
                <div className="text-2xl font-bold text-white">{yearStats.avgWords}</div>
                <div className="text-xs text-gray-500 uppercase tracking-wider">平均字数</div>
              </motion.div>

              <motion.div
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 1.0 }}
                className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-4 text-center"
              >
                <div className="text-3xl mb-2">🌙</div>
                <div className="text-2xl font-bold text-white">{yearStats.nightOwls}</div>
                <div className="text-xs text-gray-500 uppercase tracking-wider">夜猫子</div>
              </motion.div>
            </div>
            <div className="text-center text-[10px] text-gray-500 mt-4">
              注：已撤回的消息内容不可见且未被解析
            </div>
          </div>
        )}

        {/* Hall of Fame (抽象为组件) */}
        {hallOfFame && <AwardsSection hallOfFame={hallOfFame} />}

        {/* Monthly "屁话王" */}
        {monthlyPihuawang && monthlyPihuawang.length > 0 && (
          <div className="mt-16 pointer-events-auto">
            <motion.h2
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: 1.05 }}
              className="text-3xl font-bold mb-4 text-transparent bg-clip-text bg-linear-to-r from-emerald-300 to-cyan-400"
            >
              🗓️ 每月「屁话王」
            </motion.h2>

            <div className="flex items-center justify-center gap-2 mb-8">
              <button
                onClick={() => setPihuawangMetric('length')}
                className={[
                  "px-4 py-2 rounded-full text-sm border backdrop-blur-sm transition-colors",
                  pihuawangMetric === 'length'
                    ? "bg-emerald-400/20 border-emerald-400/40 text-emerald-200"
                    : "bg-white/5 border-white/10 text-gray-400 hover:text-white hover:bg-white/10",
                ].join(' ')}
              >
                按字数/词数
              </button>
              <button
                onClick={() => setPihuawangMetric('messages')}
                className={[
                  "px-4 py-2 rounded-full text-sm border backdrop-blur-sm transition-colors",
                  pihuawangMetric === 'messages'
                    ? "bg-emerald-400/20 border-emerald-400/40 text-emerald-200"
                    : "bg-white/5 border-white/10 text-gray-400 hover:text-white hover:bg-white/10",
                ].join(' ')}
              >
                按消息数
              </button>
            </div>

            <div className="overflow-x-auto pb-4 -mx-4 px-4">
              <div className="flex gap-4 min-w-max">
                {monthlyPihuawang.map((item, idx) => (
                  <motion.div
                    key={item.month}
                    initial={{ opacity: 0, scale: 0.95 }}
                    animate={{ opacity: 1, scale: 1 }}
                    transition={{ delay: 1.1 + idx * 0.05 }}
                    className="bg-linear-to-br from-emerald-900/25 to-cyan-900/20 backdrop-blur-md border border-emerald-500/25 rounded-xl p-4 text-center hover:scale-105 transition-transform flex flex-col items-center w-36 shrink-0"
                  >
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
                        ? `${item.value.toLocaleString()} 条`
                        : `${item.value.toLocaleString()} 字`}
                    </div>
                  </motion.div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* 媒体统计区域 */}
        {mediaStats && <MediaStatsSection mediaStats={mediaStats} users={users} />}
      </div>
    </div>
  );
};

export default Landing;
