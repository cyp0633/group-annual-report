import React, { useState } from 'react';
import { motion } from 'framer-motion';
import type { MediaStats, UserMap } from '../../types/data';
import UserAvatar from '../ui/UserAvatar';

interface MediaStatsSectionProps {
  mediaStats: MediaStats;
  users: UserMap;
}

type RankingEntries = Array<[number, string?]>; // [user_id, optional line under the name]

interface RankingCardProps {
  title: string;
  caption?: string;
  theme: string; // gradient and border classes
  titleColor: string;
  entries?: RankingEntries;
  // Several rankings of one kind, switched by a toggle in the top-right corner
  tabs?: Array<{ key: string; label: string; entries: RankingEntries }>;
  activeTab?: string; // tailwind classes for the selected toggle
  users: UserMap;
}

const medalClass = (index: number) =>
  index === 0 ? 'bg-yellow-400 text-black' : index === 1 ? 'bg-gray-300 text-black' : 'bg-amber-600 text-white';

const RankingCard: React.FC<RankingCardProps> = ({ title, caption, theme, titleColor, entries: single, tabs, activeTab, users }) => {
  const usable = (tabs ?? []).filter((t) => t.entries.length > 0);
  const [tabKey, setTabKey] = useState(usable[0]?.key);
  const tab = usable.find((t) => t.key === tabKey) ?? usable[0];
  const entries = tab ? tab.entries : single ?? [];
  if (entries.length === 0) return null;
  return (
    <div className={`bg-linear-to-br ${theme} backdrop-blur-md border rounded-xl p-3`}>
      <div className={`flex items-center justify-between gap-2 ${caption ? 'mb-1' : 'mb-4'}`}>
        <h3 className={`text-lg font-bold ${titleColor} flex items-center gap-2`}>{title}</h3>
        {usable.length > 1 && (
          <div className="flex shrink-0 rounded-full border border-white/10 bg-black/30 p-0.5" role="tablist">
            {usable.map((t) => (
              <button
                key={t.key}
                type="button"
                role="tab"
                aria-selected={t.key === tab?.key}
                onClick={() => setTabKey(t.key)}
                className={`px-2.5 py-0.5 rounded-full text-xs transition-colors ${
                  t.key === tab?.key ? activeTab ?? 'bg-white/15 text-white' : 'text-gray-400 hover:text-white'
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
        )}
      </div>
      {caption && <div className="text-xs text-gray-400 mb-4">{caption}</div>}
      <div className="space-y-3">
        {entries.map(([userId, detail], index) => {
          const nickname = users[String(userId)]?.nickname || String(userId);
          return (
            <div key={userId} className="flex items-center gap-3 p-2 rounded-lg bg-black/20">
              <div className="relative shrink-0">
                <UserAvatar userId={userId} nickname={nickname} className="w-10 h-10 text-xs" />
                <div
                  className={`absolute -top-2 -left-2 w-5 h-5 rounded-full flex items-center justify-center text-xs font-bold border border-black/50 shadow-sm ${medalClass(index)}`}
                >
                  {index + 1}
                </div>
              </div>
              <div className="flex-1 min-w-0">
                <div className="text-white font-medium truncate text-sm" title={nickname}>{nickname}</div>
                {detail && <div className="text-xs text-gray-400">{detail}</div>}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

const MediaStatsSection: React.FC<MediaStatsSectionProps> = ({ mediaStats, users }) => {
  const { global, rankings } = mediaStats;

  // 计算平台分布百分比
  const platformEntries = Object.entries(global.share_platforms);
  const totalShares = Object.values(global.share_platforms).reduce((sum, count) => sum + count, 0);
  
  const platformNames: Record<string, string> = {
    bilibili: 'B站',
    chat_history: '聊天记录',
    article: '文章',
    xiaohongshu: '小红书',
    other: '其他',
  };

  // 格式化文件大小
  const formatFileSize = (bytes: number): string => {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return `${(bytes / Math.pow(k, i)).toFixed(1)} ${sizes[i]}`;
  };

  // 个人语音总时长
  const formatVoiceTime = (seconds: number): string => {
    const minutes = Math.round(seconds / 60);
    if (minutes < 1) return `${Math.round(seconds)}秒`;
    if (minutes < 60) return `${minutes}分钟`;
    return `${Math.floor(minutes / 60)}小时${minutes % 60}分`;
  };

  // 格式化时长
  const formatDuration = (seconds: number): string => {
    const minutes = Math.floor(seconds / 60);
    const hours = Math.floor(minutes / 60);
    if (hours > 0) {
      return `${hours}h ${minutes % 60}m`;
    }
    return `${minutes}m`;
  };

  return (
    <section className="mt-20 pointer-events-auto max-w-6xl mx-auto">
      <motion.h2
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ delay: 1.6 }}
        className="text-3xl font-bold mb-8 text-center"
      >
        <span aria-hidden="true" className="mr-2">📱</span>
        <span className="text-transparent bg-clip-text bg-linear-to-r from-cyan-400 to-blue-500">多媒体画像</span>
      </motion.h2>

      {/* 全局统计卡片 */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 1.7 }}
        className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4 mb-12"
      >
        <div className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-4 text-center">
          <div className="text-3xl mb-2">🎤</div>
          <div className="text-2xl font-bold text-white">{global.voice_total}</div>
          <div className="text-xs text-gray-500 uppercase tracking-wider">语音消息</div>
        </div>
        
        <div className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-4 text-center">
          <div className="text-3xl mb-2">⏱️</div>
          <div className="text-2xl font-bold text-white">{formatDuration(global.voice_duration_total)}</div>
          <div className="text-xs text-gray-500 uppercase tracking-wider">总时长</div>
        </div>

        <div className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-4 text-center">
          <div className="text-3xl mb-2">🖼️</div>
          <div className="text-2xl font-bold text-white">{global.image_total}</div>
          <div className="text-xs text-gray-500 uppercase tracking-wider">图片消息</div>
        </div>
        
        <div className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-4 text-center">
          <div className="text-3xl mb-2">🔗</div>
          <div className="text-2xl font-bold text-white">{global.share_total}</div>
          <div className="text-xs text-gray-500 uppercase tracking-wider">分享链接</div>
        </div>
        
        <div className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-4 text-center">
          <div className="text-3xl mb-2">📦</div>
          <div className="text-2xl font-bold text-white">{global.file_total}</div>
          <div className="text-xs text-gray-500 uppercase tracking-wider">文件传输</div>
        </div>
        
        <div className="bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-4 text-center">
          <div className="text-3xl mb-2">💾</div>
          <div className="text-2xl font-bold text-white">{formatFileSize(global.file_size_total)}</div>
          <div className="text-xs text-gray-500 uppercase tracking-wider">总大小</div>
        </div>
      </motion.div>

      {/* 分享平台分布 */}
      {platformEntries.length > 0 && (
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 1.8 }}
          className="mb-12 bg-white/5 backdrop-blur-md border border-white/10 rounded-xl p-6"
        >
          <h3 className="text-xl font-bold mb-6 text-center text-cyan-400">🎯 分享平台分布</h3>
          <div className="space-y-3">
            {platformEntries
              .sort((a, b) => b[1] - a[1])
              .map(([platform, count]) => {
                const percentage = totalShares > 0 ? (count / totalShares) * 100 : 0;
                return (
                  <div key={platform} className="flex items-center gap-3">
                    <div className="w-24 text-sm text-gray-400">{platformNames[platform] || platform}</div>
                    <div className="flex-1 h-6 bg-white/10 rounded-full overflow-hidden">
                      <motion.div
                        initial={{ width: 0 }}
                        animate={{ width: `${percentage}%` }}
                        transition={{ delay: 1.9, duration: 0.5 }}
                        className="h-full bg-linear-to-r from-cyan-500 to-blue-600"
                      />
                    </div>
                    <div className="w-16 text-right text-sm font-mono text-white">{percentage.toFixed(0)}%</div>
                    <div className="w-12 text-right text-xs text-gray-500">{count}次</div>
                  </div>
                );
              })}
          </div>
        </motion.div>
      )}

      {/* TOP 3 排行榜 */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 2.0 }}
        className="grid md:grid-cols-2 gap-3"
      >
        <RankingCard
          title="🎙️ 语音王TOP 3"
          theme="from-purple-900/30 to-indigo-900/30 border-purple-500/30"
          titleColor="text-purple-400"
          activeTab="bg-purple-400/25 text-purple-100"
          tabs={[
            { key: 'count', label: '条数', entries: rankings.voice_top3.map(([userId, count]) => [userId, `${count}条语音`]) },
            {
              key: 'chars',
              label: '字数',
              entries: (rankings.voice_chars_top3 ?? []).filter((e) => Array.isArray(e)).map(([userId, chars]) => [userId, `${chars.toLocaleString()}字`]),
            },
            {
              key: 'duration',
              label: '时长',
              entries: (rankings.voice_duration_top3 ?? []).map(([userId, seconds]) => [userId, formatVoiceTime(seconds)]),
            },
          ]}
          users={users}
        />
        <RankingCard
          title="🖼️ 发图达人TOP 3"
          theme="from-pink-900/30 to-rose-900/30 border-pink-500/30"
          titleColor="text-pink-300"
          entries={rankings.image_top3.map(([userId, count]) => [userId, `${count}张图片`])}
          users={users}
        />
        <RankingCard
          title="🔗 分享达人TOP 3"
          theme="from-cyan-900/30 to-blue-900/30 border-cyan-500/30"
          titleColor="text-cyan-400"
          entries={rankings.share_top3.map(([userId, count]) => [userId, `${count}次分享`])}
          users={users}
        />
        <RankingCard
          title="📚 学术高人TOP 3"
          theme="from-emerald-900/30 to-teal-900/30 border-emerald-500/30"
          titleColor="text-emerald-400"
          entries={rankings.academic_top3.map(([userId, count]) => [userId, `${count}份资料`])}
          users={users}
        />
      </motion.div>
    </section>
  );
};

export default MediaStatsSection;
