import React from 'react';
import { motion } from 'framer-motion';
import UserAvatar from '../ui/UserAvatar';

export interface HallOfFameEntry {
  userId: number;
  nickname: string;
  value: string; // already formatted (e.g., '1.5分钟', '平均 8.7 字')
}

export type HallOfFameWinners = HallOfFameEntry | HallOfFameEntry[] | null;

export interface HallOfFame {
  withdrawNinja: HallOfFameWinners;
  fastestResponder: HallOfFameWinners;
  mostInfluential: HallOfFameWinners;
  nightOwlKing: HallOfFameWinners;
  conversationArchitect: HallOfFameWinners;
  networkHub: HallOfFameWinners;
  emojiArtist: HallOfFameWinners;
  inquisitor: HallOfFameWinners;
  novelist: HallOfFameWinners;
  repeatParrot: HallOfFameWinners;
  attendanceKing: HallOfFameWinners;
  checkInKing: HallOfFameWinners;
  featuredMessageKing: HallOfFameWinners;
  rednoteScholar: HallOfFameWinners;
}

interface AwardsSectionProps {
  hallOfFame: HallOfFame | null;
}

const AwardsSection: React.FC<AwardsSectionProps> = ({ hallOfFame }) => {
  if (!hallOfFame) return null;

  const normalizeWinners = (winners: HallOfFameWinners): HallOfFameEntry[] => {
    if (!winners) return [];
    return Array.isArray(winners) ? winners : [winners];
  };

  const awardConfigs: Array<{
    key: keyof HallOfFame;
    icon: string;
    title: string;
    containerClass: string;
    titleClass: string;
    valuePrefix?: string;
    delay: number;
  }> = [
      {
        key: 'withdrawNinja',
        icon: '💨',
        title: '闪撤忍者',
        containerClass: 'bg-gradient-to-br from-slate-900/30 to-cyan-900/30 backdrop-blur-md border border-cyan-400/30',
        titleClass: 'text-cyan-200',
        valuePrefix: '平均撤回 ',
        delay: 1.15,
      },
      {
        key: 'fastestResponder',
        icon: '⚡',
        title: '最快响应者',
        containerClass: 'bg-gradient-to-br from-cyan-900/30 to-blue-900/30 backdrop-blur-md border border-cyan-500/30',
        titleClass: 'text-cyan-400',
        delay: 1.2,
      },
      {
        key: 'mostInfluential',
        icon: '👑',
        title: '最具影响力',
        containerClass: 'bg-gradient-to-br from-purple-900/30 to-pink-900/30 backdrop-blur-md border border-purple-500/30',
        titleClass: 'text-purple-400',
        valuePrefix: '影响力 ',
        delay: 1.3,
      },
      {
        key: 'nightOwlKing',
        icon: '🌙',
        title: '夜猫子之王',
        containerClass: 'bg-gradient-to-br from-indigo-900/30 to-slate-900/30 backdrop-blur-md border border-indigo-500/30',
        titleClass: 'text-indigo-400',
        valuePrefix: '活跃时段 ',
        delay: 1.4,
      },
      {
        key: 'conversationArchitect',
        icon: '🔥',
        title: '话题建筑师',
        containerClass: 'bg-gradient-to-br from-orange-900/30 to-red-900/30 backdrop-blur-md border border-orange-500/30',
        titleClass: 'text-orange-400',
        valuePrefix: '发起 ',
        delay: 1.5,
      },
      {
        key: 'networkHub',
        icon: '🕸️',
        title: '社交枢纽',
        containerClass: 'bg-gradient-to-br from-blue-900/30 to-indigo-900/30 backdrop-blur-md border border-blue-500/30',
        titleClass: 'text-blue-400',
        delay: 1.6,
      },
      {
        key: 'emojiArtist',
        icon: '🎨',
        title: '表情艺术家',
        containerClass: 'bg-gradient-to-br from-yellow-900/30 to-amber-900/30 backdrop-blur-md border border-yellow-500/30',
        titleClass: 'text-yellow-400',
        delay: 1.7,
      },
      {
        key: 'inquisitor',
        icon: '❓',
        title: '好奇宝宝',
        containerClass: 'bg-gradient-to-br from-pink-900/30 to-rose-900/30 backdrop-blur-md border border-pink-500/30',
        titleClass: 'text-pink-400',
        delay: 1.8,
      },
      {
        key: 'novelist',
        icon: '📖',
        title: '长文小说家',
        containerClass: 'bg-gradient-to-br from-green-900/30 to-emerald-900/30 backdrop-blur-md border border-green-500/30',
        titleClass: 'text-green-400',
        delay: 1.9,
      },
      {
        key: 'attendanceKing',
        icon: '🏅',
        title: '全勤奖',
        containerClass: 'bg-gradient-to-br from-teal-900/30 to-emerald-900/30 backdrop-blur-md border border-teal-500/30',
        titleClass: 'text-teal-300',
        valuePrefix: '活跃 ',
        delay: 2.0,
      },
      {
        key: 'checkInKing',
        icon: '📅',
        title: '打卡王',
        containerClass: 'bg-gradient-to-br from-slate-900/30 to-cyan-900/30 backdrop-blur-md border border-cyan-500/30',
        titleClass: 'text-cyan-300',
        valuePrefix: '最长连击 ',
        delay: 2.1,
      },
      {
        key: 'featuredMessageKing',
        icon: '⭐',
        title: '精华达人',
        containerClass: 'bg-gradient-to-br from-yellow-900/30 to-amber-900/30 backdrop-blur-md border border-yellow-500/30',
        titleClass: 'text-yellow-300',
        valuePrefix: '精华 ',
        delay: 2.2,
      },
      {
        key: 'repeatParrot',
        icon: '🦜',
        title: '复读狂魔',
        containerClass: 'bg-gradient-to-br from-slate-900/30 via-green-900/20 to-emerald-900/30 backdrop-blur-md border border-emerald-500/30',
        titleClass: 'text-emerald-300',
        valuePrefix: '累计 ',
        delay: 2.25,
      },
      {
        key: 'rednoteScholar',
        icon: '📕',
        title: '红学家',
        containerClass: 'bg-gradient-to-br from-red-900/30 via-pink-900/20 to-rose-900/30 backdrop-blur-md border border-red-500/30',
        titleClass: 'text-red-300',
        valuePrefix: '',
        delay: 2.3,
      },
    ];

  const items = awardConfigs
    .map((cfg) => {
      const winners = normalizeWinners(hallOfFame[cfg.key]);
      if (winners.length === 0) return null;
      return { cfg, winners };
    })
    .filter(Boolean) as Array<{ cfg: typeof awardConfigs[number]; winners: HallOfFameEntry[] }>;

  if (items.length === 0) return null;

  return (
    <section className="mt-16 pointer-events-auto">
      <motion.h2
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ delay: 1.1 }}
        className="text-3xl font-bold mb-8 text-center text-transparent bg-clip-text bg-linear-to-r from-yellow-400 to-orange-500"
      >
        🏆 名人堂
      </motion.h2>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 max-w-5xl mx-auto">
        {items.map(({ cfg, winners }) => (
          <motion.div
            key={cfg.key}
            initial={{ opacity: 0, scale: 0.9 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ delay: cfg.delay }}
            className={`${cfg.containerClass} rounded-xl p-6 text-center hover:scale-105 transition-transform`}
          >
            <div className="text-4xl mb-3">{cfg.icon}</div>
            <div className={`text-lg font-bold mb-2 ${cfg.titleClass}`}>{cfg.title}</div>

            {winners.length === 1 ? (
              <div className="flex flex-col items-center">
                <UserAvatar
                  userId={winners[0].userId}
                  nickname={winners[0].nickname}
                  className="w-16 h-16 mb-2 text-2xl"
                />
                <div className="text-2xl font-black text-white mb-1">{winners[0].nickname}</div>
                <div className="text-sm text-gray-400">
                  {cfg.valuePrefix ? `${cfg.valuePrefix}${winners[0].value}` : winners[0].value}
                </div>
              </div>
            ) : (
              <div className="mt-2 w-full flex justify-center">
                <div className="flex flex-col gap-1 w-fit max-w-full">
                  {winners.map((winner) => (
                    <div key={winner.userId} className="flex items-center gap-3 py-1 text-left">
                      <UserAvatar
                        userId={winner.userId}
                        nickname={winner.nickname}
                        className="w-8 h-8 text-xs shrink-0"
                      />
                      <div className="flex flex-col justify-center min-w-0">
                        <span className="text-sm font-bold text-gray-100 truncate max-w-[160px] leading-tight">
                          {winner.nickname}
                        </span>
                        <span className="text-[11px] text-gray-400 leading-tight">
                          {cfg.valuePrefix ? `${cfg.valuePrefix}${winner.value}` : winner.value}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </motion.div>
        ))}
      </div>
    </section>
  );
};

export default AwardsSection;
