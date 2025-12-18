import React, { useEffect, useRef, useMemo, useState } from 'react';
import { useData } from '../contexts/DataContext';
import { Link } from 'react-router-dom';
import TopicGalaxy from '../components/TopicGalaxy';
import MediaStatsSection from '../components/viz/MediaStatsSection';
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
    timeline, 
    users,
    isLoading,
    globalStats,
    userMessagingStyle,
    socialCentrality,
    userPersona,
    achievements,
    mediaStats,
    loadGlobalStats,
    loadUserMessagingStyle,
    loadSocialCentrality,
    loadUserPersona,
    loadAchievements,
    loadMediaStats,
  } = useData();

  const [pihuawangMetric, setPihuawangMetric] = useState<'length' | 'messages'>('length');

  // Load additional stats on mount
  useEffect(() => {
    loadGlobalStats();
    loadUserMessagingStyle();
    loadSocialCentrality();
    loadUserPersona();
    loadAchievements();
    loadMediaStats();
  }, []);

  // Compute Hall of Fame winners
  const hallOfFame = useMemo(() => {
    if (!userMessagingStyle || !socialCentrality || !userPersona || !users) {
      return null;
    }

    // Fastest Responder
    const fastestResponder = Object.values(userMessagingStyle)
      .filter(s => s.median_reply_latency_seconds !== null)
      .sort((a, b) => (a.median_reply_latency_seconds || Infinity) - (b.median_reply_latency_seconds || Infinity))[0];

    // Most Influential (PageRank)
    const mostInfluential = Object.values(socialCentrality)
      .sort((a, b) => b.pagerank - a.pagerank)[0];

    // Night Owl King
    const nightOwlKing = Object.values(userMessagingStyle)
      .filter(s => s.chronotype_label === "Night Owl")
      .sort((a, b) => b.chronotype_hour - a.chronotype_hour)[0];

    // Conversation Architect (most firestarter topics)
    const conversationArchitect = Object.values(userPersona)
      .sort((a, b) => b.firestarter_topics_count - a.firestarter_topics_count)[0];

    return {
      fastestResponder: fastestResponder ? {
        userId: fastestResponder.user_id,
        nickname: users[fastestResponder.user_id]?.nickname || String(fastestResponder.user_id),
        value: `${(fastestResponder.median_reply_latency_seconds! / 60).toFixed(1)}分钟`,
      } : null,
      mostInfluential: mostInfluential ? {
        userId: mostInfluential.user_id,
        nickname: users[mostInfluential.user_id]?.nickname || String(mostInfluential.user_id),
        value: mostInfluential.pagerank.toFixed(2),
      } : null,
      nightOwlKing: nightOwlKing ? {
        userId: nightOwlKing.user_id,
        nickname: users[nightOwlKing.user_id]?.nickname || String(nightOwlKing.user_id),
        value: `${Math.floor(nightOwlKing.chronotype_hour)}:${String(Math.round((nightOwlKing.chronotype_hour % 1) * 60)).padStart(2, '0')}`,
      } : null,
      conversationArchitect: conversationArchitect ? {
        userId: conversationArchitect.user_id,
        nickname: users[conversationArchitect.user_id]?.nickname || String(conversationArchitect.user_id),
        value: `${conversationArchitect.firestarter_topics_count}个话题`,
      } : null,
    };
  }, [userMessagingStyle, socialCentrality, userPersona, users]);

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
      return m ? `${m[1]}年${Number(m[2])}月` : month;
    };

    const sorted = [...monthSeries].sort((a, b) => b.month.localeCompare(a.month));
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

    return items.slice(0, 6);
  }, [globalStats, users, pihuawangMetric]);

  if (isLoading) return <div className="min-h-screen bg-black text-cyan-400 flex items-center justify-center animate-pulse">Loading Universe...</div>;

  return (
    <div className="min-h-screen bg-black text-white flex flex-col items-center justify-center relative overflow-hidden py-24 md:py-32">
      {/* Background decoration */}
      <div className="absolute top-0 left-0 w-full h-full bg-[radial-gradient(ellipse_at_center,_var(--tw-gradient-stops))] from-slate-900 via-black to-black -z-10"></div>
      
      {/* Galaxy Viz Background */}
      <div className="absolute inset-0 opacity-60">
        <TopicGalaxy topics={timeline} />
      </div>
      
      <div className="z-10 text-center max-w-4xl px-4 pointer-events-none"> {/* Disable pointer events to let clicks pass to chart */}
        <h1 className="text-6xl md:text-8xl font-black mb-6 tracking-tighter drop-shadow-2xl">
          <span className="bg-gradient-to-r from-cyan-400 via-blue-500 to-purple-600 bg-clip-text text-transparent">
            2025
          </span>
          <br />
          <span className="text-white">年度群聊报告</span>
        </h1>
        
        <p className="text-xl md:text-2xl text-gray-400 mb-12 font-light drop-shadow-md">
          穿越 <span className="font-mono text-cyan-300 font-bold"><AnimatedNumber value={meta?.total_messages || 0} /></span> 条消息的星河，<br/>
          重温 <span className="font-mono text-purple-300 font-bold"><AnimatedNumber value={meta?.total_topics || 0} /></span> 个难忘瞬间。
        </p>

        <div className="flex flex-col md:flex-row gap-6 justify-center items-center pointer-events-auto"> {/* Re-enable pointer events for buttons */}
          <Link to="/timeline" className="px-8 py-4 bg-white text-black rounded-full font-bold hover:scale-105 transition-transform shadow-[0_0_20px_rgba(255,255,255,0.3)] w-full md:w-auto">
            话题时间线
          </Link>
          <div className="flex gap-4 w-full md:w-auto justify-center">
            <Link to="/report" className="px-8 py-4 border border-white/20 text-white rounded-full hover:bg-white/10 transition-colors backdrop-blur-sm whitespace-nowrap">
              我的报告
            </Link>
            <button 
              onClick={() => document.dispatchEvent(new KeyboardEvent('keydown', {key: 'k', metaKey: true}))}
              className="px-4 py-4 border border-white/20 text-gray-400 rounded-full hover:text-white hover:bg-white/10 transition-colors backdrop-blur-sm"
              title="搜索 (Cmd+K)"
            >
              🔍
            </button>
          </div>
        </div>
        
        <div className="mt-8 text-xs text-gray-600 font-mono">
           Cmd/Ctrl + K 随时搜索
        </div>

        {/* Year in Numbers Grid */}
        {yearStats && (
          <div className="mt-16 pointer-events-auto">
            <div className="grid grid-cols-3 gap-4 max-w-2xl mx-auto">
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

        {/* Hall of Fame */}
        {hallOfFame && (
          <div className="mt-16 pointer-events-auto">
            <motion.h2 
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: 1.1 }}
              className="text-3xl font-bold mb-8 text-transparent bg-clip-text bg-gradient-to-r from-yellow-400 to-orange-500"
            >
              🏆 名人堂
            </motion.h2>
            
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 max-w-5xl mx-auto">
              {hallOfFame.fastestResponder && (
                <motion.div
                  initial={{ opacity: 0, scale: 0.9 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={{ delay: 1.2 }}
                  className="bg-gradient-to-br from-cyan-900/30 to-blue-900/30 backdrop-blur-md border border-cyan-500/30 rounded-xl p-6 text-center hover:scale-105 transition-transform"
                >
                  <div className="text-4xl mb-3">⚡</div>
                  <div className="text-lg font-bold text-cyan-400 mb-2">最快响应者</div>
                  <div className="text-2xl font-black text-white mb-1">{hallOfFame.fastestResponder.nickname}</div>
                  <div className="text-sm text-gray-400">{hallOfFame.fastestResponder.value}</div>
                </motion.div>
              )}
              
              {hallOfFame.mostInfluential && (
                <motion.div
                  initial={{ opacity: 0, scale: 0.9 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={{ delay: 1.3 }}
                  className="bg-gradient-to-br from-purple-900/30 to-pink-900/30 backdrop-blur-md border border-purple-500/30 rounded-xl p-6 text-center hover:scale-105 transition-transform"
                >
                  <div className="text-4xl mb-3">👑</div>
                  <div className="text-lg font-bold text-purple-400 mb-2">最具影响力</div>
                  <div className="text-2xl font-black text-white mb-1">{hallOfFame.mostInfluential.nickname}</div>
                  <div className="text-sm text-gray-400">影响力 {hallOfFame.mostInfluential.value}</div>
                </motion.div>
              )}
              
              {hallOfFame.nightOwlKing && (
                <motion.div
                  initial={{ opacity: 0, scale: 0.9 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={{ delay: 1.4 }}
                  className="bg-gradient-to-br from-indigo-900/30 to-slate-900/30 backdrop-blur-md border border-indigo-500/30 rounded-xl p-6 text-center hover:scale-105 transition-transform"
                >
                  <div className="text-4xl mb-3">🌙</div>
                  <div className="text-lg font-bold text-indigo-400 mb-2">夜猫子之王</div>
                  <div className="text-2xl font-black text-white mb-1">{hallOfFame.nightOwlKing.nickname}</div>
                  <div className="text-sm text-gray-400">活跃时段 {hallOfFame.nightOwlKing.value}</div>
                </motion.div>
              )}
              
              {hallOfFame.conversationArchitect && (
                <motion.div
                  initial={{ opacity: 0, scale: 0.9 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={{ delay: 1.5 }}
                  className="bg-gradient-to-br from-orange-900/30 to-red-900/30 backdrop-blur-md border border-orange-500/30 rounded-xl p-6 text-center hover:scale-105 transition-transform"
                >
                  <div className="text-4xl mb-3">🔥</div>
                  <div className="text-lg font-bold text-orange-400 mb-2">话题建筑师</div>
                  <div className="text-2xl font-black text-white mb-1">{hallOfFame.conversationArchitect.nickname}</div>
                  <div className="text-sm text-gray-400">发起 {hallOfFame.conversationArchitect.value}</div>
                </motion.div>
              )}
            </div>
          </div>
        )}

        {/* Monthly "屁话王" */}
        {monthlyPihuawang && monthlyPihuawang.length > 0 && (
          <div className="mt-16 pointer-events-auto">
            <motion.h2
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: 1.05 }}
              className="text-3xl font-bold mb-4 text-transparent bg-clip-text bg-gradient-to-r from-emerald-300 to-cyan-400"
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

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 max-w-5xl mx-auto">
              {monthlyPihuawang.map((item, idx) => (
                <motion.div
                  key={item.month}
                  initial={{ opacity: 0, scale: 0.95 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={{ delay: 1.1 + idx * 0.05 }}
                  className="bg-gradient-to-br from-emerald-900/25 to-cyan-900/20 backdrop-blur-md border border-emerald-500/25 rounded-xl p-6 text-center hover:scale-105 transition-transform"
                >
                  <div className="text-[10px] font-mono text-emerald-200/70 mb-2 uppercase tracking-wider">
                    {item.monthLabel}
                  </div>
                  <div className="text-4xl mb-3">🗣️</div>
                  <div className="text-lg font-bold text-emerald-300 mb-2">屁话王</div>
                  <div className="text-2xl font-black text-white mb-1">{item.nickname}</div>
                  <div className="text-sm text-gray-400">
                    {pihuawangMetric === 'messages'
                      ? `${item.value.toLocaleString()} 条消息`
                      : `${item.value.toLocaleString()} 字/词`}
                  </div>
                </motion.div>
              ))}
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
