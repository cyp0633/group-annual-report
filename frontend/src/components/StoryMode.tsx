import React, { useState, useMemo, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { ChevronRight, ChevronLeft, X, Share2, Download } from 'lucide-react';
import type { User, Topic, UserMap } from '../types/data';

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

  // --- Derived Stats ---
  const stats = useMemo(() => {
    // 1. Ranking
    const allUsers = Object.values(usersMap);
    const sortedByMsg = [...allUsers].sort((a, b) => b.message_count - a.message_count);
    const rank = sortedByMsg.findIndex(u => u.message_count === user.message_count) + 1;
    const percentile = Math.round(((allUsers.length - rank) / allUsers.length) * 100);

    // 2. Top Topics
    // Filter topics where user is a participant
    const myTopics = timeline.filter(t => (t.participants || []).includes(user.user_id));
    const sortedTopics = myTopics.sort((a, b) => (b.intensity || 0) - (a.intensity || 0)); // Or by some other metric?
    // Actually maybe by message count within topic? We don't have per-user-per-topic msg count in Topic struct easily 
    // without parsing messages. Let's use Topic global importance for now or just recent ones.
    const topTopics = sortedTopics.slice(0, 3);

    // 3. Best Friend (Co-occurrence)
    const interactionMap: Record<string, number> = {};
    myTopics.forEach(t => {
      (t.participants || []).forEach(uid => {
        if (uid !== user.user_id) {
          interactionMap[uid] = (interactionMap[uid] || 0) + 1;
        }
      });
    });
    const bestFriendId = Object.entries(interactionMap).sort((a, b) => b[1] - a[1])[0]?.[0];
    const bestFriend = bestFriendId ? usersMap[bestFriendId] : null;

    return { rank, percentile, topTopics, bestFriend, bestFriendCount: bestFriendId ? interactionMap[bestFriendId] : 0 };
  }, [user, usersMap, timeline]);

  const slides = [
    // Slide 0: Intro
    {
      bg: "bg-gradient-to-br from-indigo-900 to-black",
      content: (
        <div className="flex flex-col items-center justify-center h-full text-center p-8">
           <motion.div 
             initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ delay: 0.2 }}
             className="w-32 h-32 rounded-full bg-gradient-to-tr from-cyan-400 to-purple-500 p-1 mb-8 shadow-[0_0_50px_rgba(168,85,247,0.4)]"
           >
             <div className="w-full h-full rounded-full bg-slate-900 flex items-center justify-center text-4xl font-bold">
               {user.nickname ? user.nickname[0] : '?'}
             </div>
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
    // Slide 1: Activity
    {
      bg: "bg-gradient-to-bl from-slate-900 to-cyan-900",
      content: (
        <div className="flex flex-col items-center justify-center h-full text-center p-8">
           <h3 className="text-gray-400 text-lg mb-8 uppercase tracking-widest">年度活跃度</h3>
           <motion.div initial={{ scale: 0.5, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} className="mb-12">
             <div className="text-7xl font-black text-cyan-400 mb-2">{user.message_count.toLocaleString()}</div>
             <div className="text-xl">条消息</div>
           </motion.div>
           <motion.div initial={{ y: 50, opacity: 0 }} animate={{ y: 0, opacity: 1 }} transition={{ delay: 0.3 }} className="bg-white/10 p-6 rounded-2xl backdrop-blur-sm border border-white/10">
              <p className="text-2xl leading-relaxed">
                你击败了全群 <span className="text-yellow-400 font-bold text-3xl">{stats.percentile}%</span> 的用户
              </p>
              <p className="text-sm text-gray-400 mt-2">全群排名第 {stats.rank}</p>
           </motion.div>
        </div>
      )
    },
    // Slide 2: Topics
    {
      bg: "bg-gradient-to-br from-purple-900 to-black",
      content: (
        <div className="flex flex-col items-center justify-center h-full text-center p-8">
           <h3 className="text-gray-400 text-lg mb-12 uppercase tracking-widest">你的话题足迹</h3>
           <div className="space-y-6 w-full max-w-md">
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
           <p className="mt-8 text-gray-500 text-sm">你一共参与了 {user.topic_participation_count} 个话题讨论</p>
        </div>
      )
    },
    // Slide 3: Social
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
                 <div className="w-full h-full bg-gray-800 flex items-center justify-center text-5xl">
                   {stats.bestFriend.nickname ? stats.bestFriend.nickname[0] : '?'}
                 </div>
               </motion.div>
               <motion.h2 initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="text-4xl font-bold mb-4">
                 {stats.bestFriend.nickname}
               </motion.h2>
               <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.3 }} className="text-xl text-pink-300">
                 你们共同出现在 <span className="font-bold text-white text-3xl mx-1">{stats.bestFriendCount}</span> 个话题中
               </motion.p>
               <p className="mt-8 text-gray-500 text-sm">简直是形影不离！</p>
             </>
           ) : (
             <p className="text-xl text-gray-500">看来你更喜欢独来独往...</p>
           )}
        </div>
      )
    },
    // Slide 4: Award & Summary
    {
      bg: "bg-black",
      content: (
        <div className="flex flex-col items-center justify-center h-full text-center p-8 relative">
           {/* Background noise/grain could go here */}
           <div className="absolute inset-0 bg-[radial-gradient(circle_at_center,_var(--tw-gradient-stops))] from-slate-800 via-black to-black -z-10"></div>
           
           <h3 className="text-yellow-500 text-lg mb-8 uppercase tracking-widest font-bold">2025 年度总结</h3>
           
           <motion.div 
             initial={{ scale: 0.9, opacity: 0 }} 
             animate={{ scale: 1, opacity: 1 }} 
             className="w-full max-w-sm bg-gradient-to-b from-slate-800 to-slate-900 p-8 rounded-3xl border border-white/10 shadow-2xl relative overflow-hidden"
             id="summary-card"
           >
              {/* Card Decor */}
              <div className="absolute -top-10 -right-10 w-32 h-32 bg-cyan-500/20 rounded-full blur-2xl"></div>
              <div className="absolute -bottom-10 -left-10 w-32 h-32 bg-purple-500/20 rounded-full blur-2xl"></div>

              <div className="relative z-10">
                <div className="flex items-center gap-4 mb-6">
                   <div className="w-16 h-16 rounded-full bg-gray-700 flex items-center justify-center text-2xl font-bold">
                      {user.nickname ? user.nickname[0] : '?'}
                   </div>
                   <div className="text-left">
                      <div className="text-xl font-bold">{user.nickname}</div>
                      <div className="text-xs text-gray-400">QQ Group 2025 Report</div>
                   </div>
                </div>

                {user.award && (
                  <div className="mb-8">
                     <div className="text-sm text-gray-400 mb-2">年度称号</div>
                     <div className="text-3xl font-black text-transparent bg-clip-text bg-gradient-to-r from-yellow-400 to-orange-500 transform -rotate-1">
                       {user.award.title}
                     </div>
                  </div>
                )}

                <div className="grid grid-cols-2 gap-4 mb-6 text-left">
                   <div className="bg-white/5 p-3 rounded-lg">
                      <div className="text-2xl font-bold text-cyan-400">{user.message_count}</div>
                      <div className="text-[10px] text-gray-500">MESSAGES</div>
                   </div>
                   <div className="bg-white/5 p-3 rounded-lg">
                      <div className="text-2xl font-bold text-purple-400">{user.topic_participation_count}</div>
                      <div className="text-[10px] text-gray-500">TOPICS</div>
                   </div>
                </div>

                {user.award && (
                  <div className="text-sm text-gray-300 italic border-t border-white/10 pt-4">
                    "{user.award.comment}"
                  </div>
                )}
                
                <div className="mt-6 flex justify-center">
                   {/* QR Code Placeholder */}
                   <div className="w-12 h-12 bg-white p-1 rounded">
                      <div className="w-full h-full bg-black"></div>
                   </div>
                </div>
              </div>
           </motion.div>

           <motion.p 
             initial={{ opacity: 0 }} 
             animate={{ opacity: 1 }} 
             transition={{ delay: 1 }}
             className="mt-8 text-xs text-gray-500"
           >
             截图分享你的年度报告
           </motion.p>
        </div>
      )
    }
  ];

  const paginate = (newDirection: number) => {
    const newPage = page + newDirection;
    if (newPage >= 0 && newPage < slides.length) {
      setPage([newPage, newDirection]);
    }
  };

  return (
    <div className="fixed inset-0 z-[100] bg-black text-white flex flex-col">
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
      <button onClick={onClose} className="absolute top-6 right-6 z-20 p-2 hover:bg-white/10 rounded-full">
        <X className="text-gray-400 hover:text-white" />
      </button>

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
      <div className="absolute inset-0 flex z-10">
         <div className="w-1/3 h-full cursor-w-resize" onClick={() => paginate(-1)}></div>
         <div className="w-1/3 h-full cursor-default"></div>{/* Middle click safe zone */}
         <div className="w-1/3 h-full cursor-e-resize" onClick={() => paginate(1)}></div>
      </div>
      
      {/* Footer Hint */}
      <div className="absolute bottom-6 w-full text-center text-sm text-gray-500 pointer-events-none z-20">
         {page === 0 && "点击屏幕右侧继续 →"}
         {page === slides.length - 1 && "长按保存图片 (手机) / 截图 (PC)"}
      </div>
    </div>
  );
};

export default StoryMode;

