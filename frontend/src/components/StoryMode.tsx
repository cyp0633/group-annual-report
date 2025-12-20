import React, { useState, useMemo, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { X, Download } from 'lucide-react';
import html2canvas from 'html2canvas-pro';
import type { Topic, UserMap } from '../types/data';
import { useData } from '../contexts/DataContext';
import { deduplicateTimelineByTopicId } from '../utils/timelineUtils';
import MetricCard from './viz/MetricCard';
import RadarChart from './viz/RadarChart';
import BingoGrid from './viz/BingoGrid';
import QuoteCard from './viz/QuoteCard';
import WordCloudCanvas from './viz/WordCloudCanvas';
import UserAvatar from './ui/UserAvatar';

interface StoryModeProps {
  user: any; // Use any to bypass inconsistent type definitions between User and UserMap value
  usersMap: UserMap; // For ranking context
  timeline: Topic[];
  onClose: () => void;
}

const VARIANTS = {
  enter: (direction: number) => ({
    x: direction > 0 ? 1000 : -1000,
    opacity: 0
  }),
  center: {
    zIndex: 1,
    x: 0,
    opacity: 1
  },
  exit: (direction: number) => ({
    zIndex: 0,
    x: direction < 0 ? 1000 : -1000,
    opacity: 0
  })
};

const StoryMode: React.FC<StoryModeProps> = ({ user, usersMap, timeline, onClose }) => {
  const [[page, direction], setPage] = useState([0, 0]);
  const withdrawnCount = user?.withdrawn_message_count ?? 0;

  // Load additional data
  const {
    userPersona,
    userMessagingStyle,
    socialCentrality,
    topicLoyalty,
    userWordcloudYearly,
    userActivityMetrics,
    userCheckInStreakDays,
    userAnnualSummaries,
    loadUserPersona,
    loadUserMessagingStyle,
    loadSocialCentrality,
    loadTopicLoyalty,
    loadUserWordcloudYearly,
    loadUserActivityMetrics,
    loadUserCheckInStreakDays,
    loadUserAnnualSummaries,
    mediaStats,
  } = useData();

  useEffect(() => {
    loadUserPersona();
    loadUserMessagingStyle();
    loadSocialCentrality();
    loadTopicLoyalty();
    loadUserWordcloudYearly();
    loadUserActivityMetrics();
    loadUserCheckInStreakDays();
    loadUserAnnualSummaries();
  }, []);

  const persona = userPersona?.[user.user_id];
  const messagingStyle = userMessagingStyle?.[user.user_id];
  const centrality = socialCentrality?.[user.user_id];
  const loyalty = topicLoyalty?.[user.user_id];
  const wordcloud = userWordcloudYearly?.[String(user.user_id)] || null;
  const activityMetric = userActivityMetrics?.[String(user.user_id)] || null;
  const longestStreakDays = userCheckInStreakDays?.[String(user.user_id)] ?? null;
  const annualSummary = userAnnualSummaries?.[String(user.user_id)] || null;

  // --- Derived Stats ---
  const stats = useMemo(() => {
    // 1. Ranking
    const allUsers = Object.values(usersMap);
    const sortedByMsg = [...allUsers].sort((a, b) => b.message_count - a.message_count);
    const rank = sortedByMsg.findIndex(u => u.message_count === user.message_count) + 1;
    const percentile = Math.round(((allUsers.length - rank) / allUsers.length) * 100);

    // 2. Top Topics
    // Filter topics where user is a participant
    // IMPORTANT: Deduplicate by topic_id since timeline may have multiple monthly entries for same topic
    const myTopicsRaw = timeline.filter(t => (t.participants || []).includes(user.user_id));
    const myTopics = deduplicateTimelineByTopicId(myTopicsRaw);
    const sortedTopics = myTopics.sort((a, b) => {
      // Use total_topic_messages if available, otherwise fall back to messages
      const aTotal = (a as any).total_topic_messages || a.messages || a.message_count || 0;
      const bTotal = (b as any).total_topic_messages || b.messages || b.message_count || 0;
      return bTotal - aTotal;
    });
    const topTopics = sortedTopics.slice(0, 3);

    // 3. Best Friend (Jaccard Similarity)
    // Pre-compute unique topics for all users (optimization)
    const uniqueTimeline = deduplicateTimelineByTopicId(timeline);
    const userTopicMap: Record<string, Set<number>> = {};
    uniqueTimeline.forEach(t => {
      (t.participants || []).forEach(uid => {
        if (!userTopicMap[uid]) {
          userTopicMap[uid] = new Set();
        }
        userTopicMap[uid].add(t.topic_id);
      });
    });
    
    const myTopicIds = new Set(myTopics.map(t => t.topic_id));
    
    // Count co-occurrences in unique topics
    const interactionMap: Record<string, number> = {};
    myTopics.forEach(t => {
      (t.participants || []).forEach(uid => {
        if (uid !== user.user_id) {
          interactionMap[uid] = (interactionMap[uid] || 0) + 1;
        }
      });
    });

    let bestFriendId: string | null = null;
    let maxScore = -1;

    Object.entries(interactionMap).forEach(([uid, count]) => {
      const otherUser = usersMap[uid];
      if (!otherUser) return;

      // Jaccard Index = Intersection / Union
      const otherTopicIds = userTopicMap[uid] || new Set();
      
      const myTotal = myTopicIds.size;
      const otherTotal = otherTopicIds.size;
      const intersection = count; // Topics they both appear in
      const union = myTotal + otherTotal - intersection;
      
      // Avoid division by zero
      const score = union > 0 ? intersection / union : 0;

      if (score > maxScore) {
        maxScore = score;
        bestFriendId = uid;
      }
    });

    const bestFriend = bestFriendId ? usersMap[bestFriendId] : null;

    return { 
      rank, 
      percentile, 
      topTopics, 
      bestFriend, 
      bestFriendCount: bestFriendId ? interactionMap[bestFriendId] : 0,
      bestFriendScore: maxScore 
    };
  }, [user, usersMap, timeline]);

  // Helper: Get messaging style label
  const getStyleLabel = (style: typeof messagingStyle) => {
    if (!style) return "神秘人";
    if (style.avg_message_length_words > 30) return "长篇大论者";
    if (style.max_consecutive_messages >= 5) return "连珠炮";
    if (style.median_reply_latency_seconds && style.median_reply_latency_seconds < 60) return "闪电侠";
    if (style.reply_rate > 20) return "互动达人";
    return "随性聊天者";
  };

  // Helper: Get loyalty label
  const getLoyaltyLabel = (score: number) => {
    if (score > 0.7) return "专家";
    if (score > 0.4) return "爱好者";
    return "全能选手";
  };

  const slides = [
    // Slide 0: Intro
    {
      bg: "bg-gradient-to-br from-indigo-900 to-black",
      content: (
        <div className="flex flex-col items-center justify-center h-full text-center p-8">
           <motion.div 
             initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ delay: 0.2 }}
             className="w-32 h-32 rounded-full bg-linear-to-tr from-cyan-400 to-purple-500 p-1 mb-8 shadow-[0_0_50px_rgba(168,85,247,0.4)]"
           >
             <UserAvatar 
               userId={user.user_id} 
               nickname={user.nickname} 
               size={140}
               avatarDataUrl={user.avatar_data_url}
               className="w-full h-full text-4xl" 
             />
           </motion.div>
           <motion.h2 
             initial={{ y: 20, opacity: 0 }} animate={{ y: 0, opacity: 1 }} transition={{ delay: 0.4 }}
             className="text-4xl font-black mb-4"
           >
             你好，{user.nickname}
           </motion.h2>
           <motion.p 
             initial={{ y: 20, opacity: 0 }} animate={{ y: 0, opacity: 1 }} transition={{ delay: 0.6 }}
             className="text-xl text-gray-400"
           >
             准备好回顾你的 2025 了吗？
           </motion.p>
        </div>
      )
    },
    // Slide 1: Activity Overview
    {
      bg: "bg-gradient-to-bl from-slate-900 to-cyan-900",
      content: (
        <div className="flex flex-col items-center justify-center h-full text-center p-8">
           <h3 className="text-gray-400 text-lg mb-8 uppercase tracking-widest">年度活跃度</h3>
           <motion.div initial={{ scale: 0.5, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} className="mb-12">
             <div className="text-7xl font-black text-cyan-400 mb-2">{user.message_count.toLocaleString()}</div>
             <div className="text-xl">条消息</div>
           </motion.div>

           <motion.div initial={{ y: 50, opacity: 0 }} animate={{ y: 0, opacity: 1 }} transition={{ delay: 0.3 }} className="bg-white/10 p-8 rounded-3xl backdrop-blur-sm border border-white/10 mb-8 w-full max-w-md">
              <p className="text-2xl leading-relaxed mb-4">
                你击败了全群 <span className="text-yellow-400 font-bold text-4xl">{stats.percentile}%</span> 的用户
              </p>
              <div className="w-full bg-gray-700 h-2 rounded-full overflow-hidden mb-2">
                 <motion.div 
                   initial={{ width: 0 }} 
                   animate={{ width: `${stats.percentile}%` }} 
                   transition={{ delay: 0.8, duration: 1 }}
                   className="h-full bg-yellow-400"
                 />
              </div>
              <p className="text-sm text-gray-400">全群排名第 {stats.rank}</p>
           </motion.div>
        </div>
      )
    },
    // Slide 2: Activity Details
    {
      bg: "bg-gradient-to-bl from-slate-900 to-cyan-900",
      content: (
        <div className="flex flex-col items-center justify-center h-full text-center p-8">
           <h3 className="text-gray-400 text-lg mb-8 uppercase tracking-widest">活跃详情</h3>
           
           {(activityMetric || longestStreakDays !== null || user.featured_message_count || user.repeat_count !== undefined) && (
             <motion.div
               initial={{ y: 30, opacity: 0 }}
               animate={{ y: 0, opacity: 1 }}
               transition={{ delay: 0.25 }}
               className="grid grid-cols-2 gap-4 w-full max-w-md mx-auto mb-8"
             >
               <MetricCard
                 icon="🏅"
                 label="活跃天数"
                 value={activityMetric ? `${activityMetric.active_days} 天` : '--'}
               />
               <MetricCard
                 icon="📅"
                 label="最长连击"
                 value={longestStreakDays !== null ? `${longestStreakDays} 天` : '--'}
               />
               <MetricCard
                 icon="⭐"
                 label="精华消息"
                 value={user.featured_message_count ? `${user.featured_message_count} 条` : '0 条'}
               />
               <MetricCard
                 icon="🔁"
                 label="复读次数"
                 value={`${user.repeat_count ?? 0} 次`}
               />
             </motion.div>
           )}

           <motion.div initial={{ y: 30, opacity: 0 }} animate={{ y: 0, opacity: 1 }} transition={{ delay: 0.5 }} className="bg-white/5 p-6 rounded-2xl border border-cyan-500/30 text-sm text-gray-300 w-full max-w-md">
             <div className="flex justify-between items-center mb-2">
                <div className="text-lg font-bold text-cyan-200">撤回消息</div>
                <div className="text-3xl font-black text-white">{withdrawnCount.toLocaleString()}</div>
             </div>
             <div className="text-left text-[11px] text-gray-500">注：已撤回的消息内容不可见且未被解析</div>
           </motion.div>
           
           {messagingStyle && (
             <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.6 }} className="flex items-center gap-2 text-lg mt-8">
               <span className="text-2xl">
                 {messagingStyle.chronotype_label === "Night Owl" ? "🌙" : 
                  messagingStyle.chronotype_label === "Morning Person" ? "🌅" :
                  messagingStyle.chronotype_label === "Insomniac" ? "😴" : "☀️"}
               </span>
               <span className="text-cyan-300">
                 你是一只 <span className="font-bold">{messagingStyle.chronotype_label === "Night Owl" ? "夜猫子" : 
                  messagingStyle.chronotype_label === "Morning Person" ? "早起鸟" :
                  messagingStyle.chronotype_label === "Insomniac" ? "失眠星人" : "正常人"}</span>
               </span>
             </motion.div>
           )}
        </div>
      )
    },
    // Slide 2: Conversation Style (NEW)
    {
      bg: "bg-gradient-to-br from-emerald-900 to-teal-900",
      content: (
        <div className="flex flex-col items-center justify-center h-full text-center p-8">
           <h3 className="text-gray-400 text-lg mb-8 uppercase tracking-widest">你的聊天风格</h3>
           {messagingStyle ? (
             <>
               <div className="grid grid-cols-2 gap-4 max-w-lg mx-auto mb-8">
                 <MetricCard icon="📏" label="平均字数" value={`${messagingStyle.avg_message_length_words.toFixed(0)} 字`} />
                 <MetricCard icon="💬" label="回复/引用率" value={`${messagingStyle.reply_rate.toFixed(0)}%`} />
                 <MetricCard icon="⚡" label="回复速度" value={messagingStyle.median_reply_latency_seconds ? `${(messagingStyle.median_reply_latency_seconds / 60).toFixed(1)} 分钟` : "N/A"} />
                 <MetricCard icon="🔥" label="连发记录" value={`${messagingStyle.max_consecutive_messages} 条`} />
               </div>
               <motion.p 
                 initial={{ opacity: 0, y: 20 }} 
                 animate={{ opacity: 1, y: 0 }} 
                 transition={{ delay: 0.5 }}
                 className="text-2xl"
               >
                 你是一位 <span className="font-bold text-emerald-400 text-3xl">{getStyleLabel(messagingStyle)}</span>
               </motion.p>
             </>
            ) : (
              <p className="text-gray-400">加载中...</p>
            )}
        </div>
      )
    },
    // Slide 3: Word Cloud (NEW)
    {
      bg: "bg-gradient-to-br from-slate-900 to-purple-950",
      content: (
        <div className="flex flex-col items-center justify-center h-full text-center p-8">
          <h3 className="text-gray-400 text-lg mb-8 uppercase tracking-widest">你的年度词云</h3>
          {wordcloud && wordcloud.length > 0 ? (
            <div className="w-full max-w-2xl">
              <div className="bg-white/5 border border-white/10 rounded-3xl p-6 backdrop-blur-sm">
                <WordCloudCanvas items={wordcloud} seed={`user:${user.user_id}`} height={280} />
                <div className="mt-4 flex flex-wrap justify-center gap-2">
                  {wordcloud.slice(0, 10).map(w => (
                    <span
                      key={w.term}
                      className="text-xs font-mono text-cyan-200/80 bg-black/40 border border-white/10 px-2 py-1 rounded-full"
                      title={`${w.count}`}
                    >
                      {w.term}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <p className="text-gray-400">暂无足够文本生成词云</p>
          )}
        </div>
      )
    },
    // Slide 4: Topics (Enhanced)
    {
      bg: "bg-gradient-to-br from-purple-900 to-black",
      content: (
        <div className="flex flex-col items-center justify-center h-full text-center p-8">
           <h3 className="text-gray-400 text-lg mb-8 uppercase tracking-widest">你的话题足迹</h3>
           {loyalty && (
             <motion.div initial={{ scale: 0.9, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} className="mb-6">
               <p className="text-xl mb-4">
                 你是 <span className="font-bold text-purple-400 text-2xl">{getLoyaltyLabel(loyalty.loyalty_score)}</span>
               </p>
               <p className="text-sm text-gray-400">
                 {(loyalty.dominant_topic_ratio * 100).toFixed(0)}% 的消息集中在少数话题
               </p>
             </motion.div>
           )}
           <div className="space-y-4 w-full max-w-md">
             {stats.topTopics.map((t, idx) => (
               <motion.div 
                 key={t.topic_id}
                 initial={{ x: -50, opacity: 0 }}
                 animate={{ x: 0, opacity: 1 }}
                 transition={{ delay: idx * 0.2 }}
                 className="bg-white/5 p-4 rounded-xl border-l-4 border-purple-500 text-left"
               >
                 <div className="text-xs text-gray-500 mb-1">{new Date(t.start_ts).toLocaleDateString()}</div>
                 <div className="font-bold text-lg text-white mb-1 truncate">{t.title}</div>
                 <div className="text-xs text-purple-300">参与热度: {(t.intensity || 0).toFixed(1)}</div>
               </motion.div>
             ))}
           </div>
           <p className="mt-6 text-gray-500 text-sm">你一共参与了 {user.topic_participation_count} 个话题讨论</p>
        </div>
      )
    },
    // Slide 4: Social DNA (NEW - Radar Chart)
    {
      bg: "bg-gradient-to-br from-indigo-900 via-purple-900 to-black",
      content: (
        <div className="flex flex-col items-center justify-center h-full text-center p-8">
           <h3 className="text-gray-400 text-lg mb-8 uppercase tracking-widest">你的社交 DNA</h3>
           {messagingStyle && centrality && persona && loyalty ? (
             <>
               <RadarChart
                 data={{
                   "🌙 夜猫子": Math.min(Math.max(messagingStyle.night_owl_ratio ?? 0, 0), 1),
                   "🔥 发起者": Math.min(persona.firestarter_topics_count / 10, 1),
                   "💬 社交达人": Math.min(centrality.degree / 50, 1),
                   "⚡ 回复者": messagingStyle.median_reply_latency_seconds ? Math.max(0, 1 - messagingStyle.median_reply_latency_seconds / 600) : 0.5,
                   "🎯 专注度": loyalty.loyalty_score,
                 }}
                 size={280}
               />
               <motion.p 
                 initial={{ opacity: 0 }} 
                 animate={{ opacity: 1 }} 
                 transition={{ delay: 0.5 }}
                 className="mt-8 text-gray-400 text-sm max-w-md"
               >
                 你的独特社交特质组合
               </motion.p>
             </>
           ) : (
             <p className="text-gray-400">加载中...</p>
           )}
        </div>
      )
    },
    // Slide 5: Greatest Hits (Enhanced with top quoted messages)
    {
      bg: "bg-gradient-to-br from-amber-900 to-orange-900",
      content: (
        <div className="flex flex-col items-center justify-center h-full text-center p-8">
           <h3 className="text-gray-400 text-lg mb-8 uppercase tracking-widest">你的年度金句</h3>
           {persona && persona.top_quoted_messages && persona.top_quoted_messages.length > 0 ? (
             <div className="space-y-4 w-full max-w-lg">
               {persona.top_quoted_messages.slice(0, 3).map((msg, idx) => (
                 <motion.div
                   key={idx}
                   initial={{ x: -50, opacity: 0 }}
                   animate={{ x: 0, opacity: 1 }}
                   transition={{ delay: idx * 0.2 }}
                 >
                   <QuoteCard
                     text={msg.text}
                     author={user.nickname || String(user.user_id)}
                     refs={msg.reference_count}
                   />
                 </motion.div>
               ))}
             </div>
           ) : (
             <p className="text-gray-400">暂无被引用的消息</p>
           )}
           <motion.p 
             initial={{ opacity: 0 }} 
             animate={{ opacity: 1 }} 
             transition={{ delay: 0.6 }}
             className="mt-8 text-yellow-400 text-sm"
           >
             ✨ 这些话让大家印象深刻
           </motion.p>
        </div>
      )
    },
    // Slide 6: Your People
    {
      bg: "bg-gradient-to-t from-pink-900 to-slate-900",
      content: (
        <div className="flex flex-col items-center justify-center h-full text-center p-8">
           <h3 className="text-gray-400 text-lg mb-12 uppercase tracking-widest">年度最佳损友</h3>
           {stats.bestFriend ? (
             <>
               <motion.div 
                 initial={{ scale: 0 }} animate={{ scale: 1 }} 
                 className="w-40 h-40 rounded-full border-4 border-pink-500 overflow-hidden mb-6 shadow-2xl"
               >
                 <UserAvatar 
                   userId={stats.bestFriend.user_id || 0} 
                   nickname={stats.bestFriend.nickname || ''} 
                   size={140}
                   avatarDataUrl={stats.bestFriend.avatar_data_url}
                   className="w-full h-full text-5xl" 
                 />
               </motion.div>
               <motion.h2 initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="text-4xl font-bold mb-4">
                 {stats.bestFriend.nickname}
               </motion.h2>
               <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.3 }} className="text-xl text-pink-300">
                 你们共同出现在 <span className="font-bold text-white text-3xl mx-1">{stats.bestFriendCount}</span> 个话题中
               </motion.p>
               <p className="mt-8 text-gray-500 text-sm">
                 话题重合度 {Math.round(stats.bestFriendScore * 100)}% · 简直是形影不离！
               </p>
             </>
           ) : (
             <p className="text-xl text-gray-500">看来你更喜欢独来独往...</p>
           )}
        </div>
      )
    },
    // Slide 7: Achievements (NEW - Bingo Grid)
    {
      bg: "bg-gradient-to-br from-gray-900 via-slate-900 to-black",
      content: (
        <div className="flex flex-col items-center justify-center h-full text-center p-8">
           <h3 className="text-yellow-500 text-lg mb-8 uppercase tracking-widest font-bold">成就解锁</h3>
           {messagingStyle && persona ? (
             <BingoGrid badges={[
               {
                 unlocked: messagingStyle.median_reply_latency_seconds !== null && messagingStyle.median_reply_latency_seconds < 60,
                 icon: "⚡",
                 text: "闪电侠"
               },
               {
                 unlocked: persona.reviver_count > 0,
                 icon: "🔮",
                 text: "话题复燃者"
               },
               {
                 unlocked: messagingStyle.chronotype_label === "Night Owl",
                 icon: "🌙",
                 text: "3AM 俱乐部"
               },
               {
                 unlocked: persona.firestarter_topics_count >= 5,
                 icon: "🔥",
                 text: "话题发起者"
               },
               {
                 unlocked: messagingStyle.max_consecutive_messages >= 5,
                 icon: "💬",
                 text: "连珠炮"
               },
               {
                 unlocked: messagingStyle.avg_message_length_words > 30,
                 icon: "📚",
                 text: "长篇大论"
               },
               {
                 unlocked: user.topic_participation_count >= 20,
                 icon: "🎯",
                 text: "话题达人"
               },
               {
                 unlocked: messagingStyle.emoji_density > 0.5,
                 icon: "😀",
                 text: "表情包大师"
               },
               {
                 unlocked: user.reply_received_count >= 100,
                 icon: "⭐",
                 text: "人气王"
               },
             ]} />
           ) : (
             <p className="text-gray-400">加载中...</p>
           )}
           <motion.p 
             initial={{ opacity: 0 }} 
             animate={{ opacity: 1 }} 
             transition={{ delay: 1 }}
             className="mt-8 text-gray-500 text-sm"
           >
             已解锁 {messagingStyle && persona ? [
               messagingStyle.median_reply_latency_seconds !== null && messagingStyle.median_reply_latency_seconds < 60,
               persona.reviver_count > 0,
               messagingStyle.chronotype_label === "Night Owl",
               persona.firestarter_topics_count >= 5,
               messagingStyle.max_consecutive_messages >= 5,
               messagingStyle.avg_message_length_words > 30,
               user.topic_participation_count >= 20,
               messagingStyle.emoji_density > 0.5,
               user.reply_received_count >= 100,
             ].filter(Boolean).length : 0} / 9
           </motion.p>
        </div>
      )
    },
    // Slide 8: 多媒体画像
    {
      bg: "bg-gradient-to-br from-purple-900 via-indigo-900 to-slate-900",
      content: (() => {
        const userMediaData = mediaStats?.by_user?.[String(user.user_id)];
        
        // 如果用户没有任何媒体数据，跳过此页面（在 slides.filter 中处理）
        if (!userMediaData || (
          userMediaData.voice.count === 0 && 
          userMediaData.image.count === 0 && 
          userMediaData.share.count === 0 && 
          userMediaData.file.count === 0
        )) {
          return null;
        }

        const voice = userMediaData.voice;
        const share = userMediaData.share;
        const image = userMediaData.image;
        const file = userMediaData.file;
        const awards = userMediaData.awards || [];
        
        // 计算平台分布
        const platformCounts: Record<string, number> = share.platform_counts || {};
        
        const platformNames: Record<string, string> = {
          bilibili: 'B站',
          chat_history: '聊天记录',
          article: '文章',
          xiaohongshu: '小红书',
          other: '其他',
        };
        
        const awardLabels: Record<string, string> = {
          voice_king: '🎙️ 语音话痨王',
          voice_author: '📖 语音长篇作家',
          share_master: '🔗 外链劳模',
          bilibili_missionary: '📺 B站传教士',
          xiaohongshu_ambassador: '📷 小红书安利官',
          chat_collector: '💬 聊天记录收藏家',
          night_sharer: '🌃 夜间分享怪',
          academic_expert: '📚 学术高人',
        };

        return (
          <div className="p-8 overflow-y-auto h-full pb-24">
            <h3 className="text-yellow-400 mb-8 uppercase tracking-widest text-center">📱 你的多媒体画像</h3>
            
            <div className="max-w-2xl mx-auto space-y-6">
              {/* 语音数据 */}
              {voice.count > 0 && (
                <motion.div
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-6"
                >
                  <h4 className="text-xl mb-4 text-purple-400 font-bold">🎙️ 语音数据</h4>
                  <div className="grid grid-cols-3 gap-4">
                    <div className="text-center">
                      <div className="text-3xl font-bold text-white">{voice.count}</div>
                      <div className="text-xs text-gray-400">语音消息</div>
                    </div>
                    <div className="text-center">
                      <div className="text-3xl font-bold text-white">{(voice.total_duration / 60).toFixed(1)}m</div>
                      <div className="text-xs text-gray-400">总时长</div>
                    </div>
                    <div className="text-center">
                      <div className="text-3xl font-bold text-white">{voice.max_duration}s</div>
                      <div className="text-xs text-gray-400">最长语音</div>
                    </div>
                  </div>
                </motion.div>
              )}

              {/* 分享数据 */}
              {share.count > 0 && (
                <motion.div
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.1 }}
                  className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-6"
                >
                  <h4 className="text-xl mb-4 text-cyan-400 font-bold">🔗 分享数据</h4>
                  <div className="text-center mb-4">
                    <div className="text-4xl font-bold text-white">{share.count}</div>
                    <div className="text-xs text-gray-400">次分享</div>
                  </div>
                  {Object.keys(platformCounts).length > 0 && (
                    <div className="space-y-2">
                      <div className="text-sm text-gray-400 mb-2">平台分布</div>
                      {Object.entries(platformCounts)
                        .sort((a, b) => b[1] - a[1])
                        .map(([platform, count]) => (
                          <div key={platform} className="flex items-center gap-2">
                            <div className="w-20 text-xs text-gray-400">{platformNames[platform] || platform}</div>
                            <div className="flex-1 h-4 bg-white/10 rounded-full overflow-hidden">
                              <div 
                                className="h-full bg-linear-to-r from-cyan-500 to-blue-600" 
                                style={{ width: `${(count / share.count) * 100}%` }}
                              />
                            </div>
                            <div className="w-12 text-right text-xs text-white">{count}次</div>
                          </div>
                        ))}
                    </div>
                  )}
                </motion.div>
              )}

              {/* 图片数据 */}
              {image.count > 0 && (
                <motion.div
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.2 }}
                  className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-6"
                >
                  <h4 className="text-xl mb-4 text-pink-300 font-bold">🖼️ 图片数据</h4>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div className="text-center">
                      <div className="text-3xl font-bold text-white">{image.count}</div>
                      <div className="text-xs text-gray-400">图片消息</div>
                    </div>
                  </div>
                </motion.div>
              )}

              {/* 文件数据 */}
              {file.count > 0 && (
                <motion.div
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.25 }}
                  className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-6"
                >
                  <h4 className="text-xl mb-4 text-emerald-400 font-bold">📦 文件数据</h4>
                  <div className="grid grid-cols-2 gap-4">
                    <div className="text-center">
                      <div className="text-3xl font-bold text-white">{file.count}</div>
                      <div className="text-xs text-gray-400">个文件</div>
                    </div>
                    <div className="text-center">
                      <div className="text-3xl font-bold text-white">
                        {(file.total_size / 1024 / 1024).toFixed(1)}MB
                      </div>
                      <div className="text-xs text-gray-400">总大小</div>
                    </div>
                  </div>
                </motion.div>
              )}

              {/* 奖项展示 */}
              {awards.length > 0 && (
                <motion.div
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.3 }}
                  className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-6"
                >
                  <h4 className="text-xl mb-4 text-yellow-400 font-bold">🏆 获得的奖项</h4>
                  <div className="flex flex-wrap gap-2">
                    {awards.map(award => (
                      <div
                        key={award}
                        className="px-4 py-2 bg-linear-to-r from-yellow-500/20 to-orange-500/20 border border-yellow-500/30 rounded-full text-sm"
                      >
                        {awardLabels[award] || award}
                      </div>
                    ))}
                  </div>
                </motion.div>
              )}
            </div>
          </div>
        );
      })()
    },
    // Slide 9: Summary
    {
      bg: "bg-black",
      content: (
        <div className="flex flex-col items-center justify-center h-full text-center p-8 relative">
           {/* Background noise/grain could go here */}
           <div className="absolute inset-0 bg-[radial-gradient(circle_at_center,var(--tw-gradient-stops))] from-slate-800 via-black to-black -z-10"></div>
           
           <h3 className="text-yellow-500 text-lg mb-8 uppercase tracking-widest font-bold">2025 年度总结</h3>
           
           <motion.div 
             initial={{ scale: 0.9, opacity: 0 }} 
             animate={{ scale: 1, opacity: 1 }} 
             className="w-full sm:max-w-xl lg:max-w-3xl bg-linear-to-b from-slate-800 to-slate-900 p-8 rounded-3xl border border-white/10 shadow-2xl relative overflow-hidden"
             id="summary-card"
           >
              {/* Card Decor */}
              <div className="absolute -top-10 -right-10 w-32 h-32 bg-cyan-500/20 rounded-full blur-2xl"></div>
              <div className="absolute -bottom-10 -left-10 w-32 h-32 bg-purple-500/20 rounded-full blur-2xl"></div>

              <div
                id="summary-content"
                className="relative z-10 space-y-4 text-left max-h-[70vh] sm:max-h-[75vh] lg:max-h-none overflow-y-auto overscroll-contain pr-2"
              >
                <div className="flex items-center gap-4">
                  <div className="w-16 h-16 rounded-full bg-white/5 border border-white/10 overflow-hidden flex items-center justify-center">
                    <UserAvatar
                      userId={user.user_id}
                      nickname={user.nickname}
                      size={100}
                      avatarDataUrl={user.avatar_data_url}
                      className="w-full h-full text-2xl"
                    />
                  </div>
                  <div className="text-left">
                    <div className="text-xl font-bold text-white">{user.nickname}</div>
                    <div className="text-xs text-gray-400">2025 群消息年度总结</div>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-4">
                  <div className="bg-white/5 p-3 rounded-lg">
                    <div className="text-2xl font-bold text-cyan-400">{user.message_count}</div>
                    <div className="text-[10px] text-gray-500">条消息</div>
                  </div>
                  <div className="bg-white/5 p-3 rounded-lg">
                    <div className="text-2xl font-bold text-purple-400">{user.topic_participation_count}</div>
                    <div className="text-[10px] text-gray-500">个话题讨论</div>
                  </div>
                </div>

                {annualSummary ? (
                  <div className="space-y-3">
                    <div className="text-base sm:text-lg text-gray-200 whitespace-pre-wrap leading-relaxed">
                      {annualSummary.summary_markdown}
                    </div>
                    <div className="text-amber-300 text-sm font-semibold">
                      {annualSummary.one_liner || '这一年，有点意思。'}
                    </div>
                    {annualSummary.keywords?.length > 0 && (
                      <div className="flex flex-wrap gap-2 text-xs text-gray-400">
                        {annualSummary.keywords.map(k => (
                          <span key={k} className="px-2 py-1 rounded-full bg-white/5 border border-white/10">#{k}</span>
                        ))}
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="text-sm text-gray-500">
                    年度总结生成中，稍后再来看看。
                  </div>
                )}
                
                <div className="pt-4 border-t border-white/10 flex justify-between items-end">
                   <div className="text-[10px] text-gray-500">
                      以上文字由 AI 大模型生成，不代表任何人类观点，仅供娱乐
                   </div>
                   <div className="text-xs font-mono text-gray-600">2025</div>
                </div>
              </div>
           </motion.div>
        </div>
      )
    }
  ].filter(slide => slide.content !== null); // 过滤掉没有内容的slide

  const paginate = (newDirection: number) => {
    const newPage = page + newDirection;
    if (newPage >= 0 && newPage < slides.length) {
      setPage([newPage, newDirection]);
    }
  };

  const handleSaveImage = async () => {
    const element = document.getElementById('summary-card');
    if (element) {
      const content = element.querySelector('#summary-content') as HTMLElement | null;
      const previousCardStyles = {
        maxHeight: element.style.maxHeight,
        height: element.style.height,
        overflow: element.style.overflow,
      };
      const previousContentStyles = content
        ? {
            maxHeight: content.style.maxHeight,
            height: content.style.height,
            overflowY: content.style.overflowY,
            paddingRight: content.style.paddingRight,
          }
        : null;
      try {
        // Expand for capture so the full summary is included in the image.
        element.style.maxHeight = 'none';
        element.style.height = 'auto';
        element.style.overflow = 'visible';
        if (content) {
          content.style.maxHeight = 'none';
          content.style.height = 'auto';
          content.style.overflowY = 'visible';
          content.style.paddingRight = '0px';
        }
        const canvas = await html2canvas(element, {
          backgroundColor: null,
          scale: 2, // Higher resolution
          useCORS: true,
        });
        const link = document.createElement('a');
        link.download = `2025-annual-report-${user.nickname || user.user_id}.png`;
        link.href = canvas.toDataURL('image/png');
        link.click();
      } catch (err) {
        console.error('Failed to save image:', err);
        alert('保存图片失败，请尝试手动截图');
      } finally {
        element.style.maxHeight = previousCardStyles.maxHeight;
        element.style.height = previousCardStyles.height;
        element.style.overflow = previousCardStyles.overflow;
        if (content && previousContentStyles) {
          content.style.maxHeight = previousContentStyles.maxHeight;
          content.style.height = previousContentStyles.height;
          content.style.overflowY = previousContentStyles.overflowY;
          content.style.paddingRight = previousContentStyles.paddingRight;
        }
      }
    }
  };

  return (
    <div className="fixed inset-0 z-100 bg-black text-white flex flex-col">
      {/* Progress Bar */}
      <div className="absolute top-0 left-0 w-full flex gap-1 p-2 z-20">
        {slides.map((_, idx) => (
          <div key={idx} className="h-1 flex-1 bg-white/20 rounded-full overflow-hidden">
            <motion.div 
              className="h-full bg-white"
              initial={{ width: "0%" }}
              animate={{ width: idx <= page ? "100%" : "0%" }}
              transition={{ duration: 0.3 }}
            />
          </div>
        ))}
      </div>

      {/* Controls */}
      <div className="absolute top-6 right-6 z-20 flex gap-4">
        {page === slides.length - 1 && (
          <button onClick={handleSaveImage} className="p-2 hover:bg-white/10 rounded-full transition-colors" title="保存图片">
            <Download className="text-gray-400 hover:text-white" />
          </button>
        )}
        <button onClick={onClose} className="p-2 hover:bg-white/10 rounded-full transition-colors">
          <X className="text-gray-400 hover:text-white" />
        </button>
      </div>

      {/* Slide Content */}
      <div className="flex-1 relative overflow-hidden">
        <AnimatePresence initial={false} custom={direction} mode='wait'>
          <motion.div
            key={page}
            custom={direction}
            variants={VARIANTS}
            initial="enter"
            animate="center"
            exit="exit"
            transition={{
              x: { type: "spring", stiffness: 300, damping: 30 },
              opacity: { duration: 0.2 }
            }}
            className={`absolute inset-0 w-full h-full ${slides[page].bg}`}
          >
            {slides[page].content}
          </motion.div>
        </AnimatePresence>
      </div>

      {/* Navigation Areas */}
      <div className="absolute inset-0 flex z-10 pointer-events-none">
         <div className="w-1/5 h-full cursor-w-resize pointer-events-auto" onClick={() => paginate(-1)}></div>
         <div className="flex-1 h-full"></div>{/* Middle safe zone for scrolling/interaction */}
         <div className="w-1/5 h-full cursor-e-resize pointer-events-auto" onClick={() => paginate(1)}></div>
      </div>
      
      {/* Footer Hint */}
      <div className="absolute bottom-6 w-full text-center text-sm text-gray-500 pointer-events-none z-20">
         {page === 0 && "点击屏幕右侧继续 →"}
         {page === slides.length - 1 && "点击右上角保存图片"}
      </div>
    </div>
  );
};

export default StoryMode;
