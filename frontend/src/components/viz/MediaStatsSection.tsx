import React from 'react';
import { motion } from 'framer-motion';
import type { MediaStats, UserMap } from '../../types/data';
import UserAvatar from '../ui/UserAvatar';

interface MediaStatsSectionProps {
  mediaStats: MediaStats;
  users: UserMap;
}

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
        className="text-3xl font-bold mb-8 text-center text-transparent bg-clip-text bg-linear-to-r from-cyan-400 to-blue-500"
      >
        📱 多媒体画像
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
        className="grid md:grid-cols-2 lg:grid-cols-4 gap-3"
      >
        {/* 语音王 */}
        {rankings.voice_top3.length > 0 && (
          <div className="bg-linear-to-br from-purple-900/30 to-indigo-900/30 backdrop-blur-md border border-purple-500/30 rounded-xl p-3">
            <h3 className="text-lg font-bold mb-4 text-purple-400 flex items-center gap-2">
              🎙️ 语音王 TOP 3
            </h3>
            <div className="space-y-3">
              {rankings.voice_top3.map(([userId, count], index) => {
                const user = users[String(userId)];
                const nickname = user?.nickname || String(userId);
                return (
                  <div
                    key={userId}
                    className="flex items-center gap-3 p-2 rounded-lg bg-black/20"
                  >
                    <div className="relative shrink-0">
                      <UserAvatar 
                        userId={userId} 
                        nickname={nickname} 
                        className="w-10 h-10 text-xs" 
                      />
                      <div className={`absolute -top-2 -left-2 w-5 h-5 rounded-full flex items-center justify-center text-xs font-bold border border-black/50 shadow-sm ${
                        index === 0 ? 'bg-yellow-400 text-black' : 
                        index === 1 ? 'bg-gray-300 text-black' : 
                        'bg-amber-600 text-white'
                      }`}>
                        {index + 1}
                      </div>
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="text-white font-medium truncate text-sm" title={nickname}>{nickname}</div>
                      <div className="text-xs text-gray-400">{count} 条语音</div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* 发图达人 */}
        {rankings.image_top3.length > 0 && (
          <div className="bg-linear-to-br from-pink-900/30 to-rose-900/30 backdrop-blur-md border border-pink-500/30 rounded-xl p-3">
            <h3 className="text-lg font-bold mb-4 text-pink-300 flex items-center gap-2">
              🖼️ 发图达人 TOP 3
            </h3>
            <div className="space-y-3">
              {rankings.image_top3.map(([userId, count], index) => {
                const user = users[String(userId)];
                const nickname = user?.nickname || String(userId);
                return (
                  <div
                    key={userId}
                    className="flex items-center gap-3 p-2 rounded-lg bg-black/20"
                  >
                    <div className="relative shrink-0">
                      <UserAvatar 
                        userId={userId} 
                        nickname={nickname} 
                        className="w-10 h-10 text-xs" 
                      />
                      <div className={`absolute -top-2 -left-2 w-5 h-5 rounded-full flex items-center justify-center text-xs font-bold border border-black/50 shadow-sm ${
                        index === 0 ? 'bg-yellow-400 text-black' : 
                        index === 1 ? 'bg-gray-300 text-black' : 
                        'bg-amber-600 text-white'
                      }`}>
                        {index + 1}
                      </div>
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="text-white font-medium truncate text-sm" title={nickname}>{nickname}</div>
                      <div className="text-xs text-gray-400">{count} 张图片</div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* 分享达人 */}
        {rankings.share_top3.length > 0 && (
          <div className="bg-linear-to-br from-cyan-900/30 to-blue-900/30 backdrop-blur-md border border-cyan-500/30 rounded-xl p-3">
            <h3 className="text-lg font-bold mb-4 text-cyan-400 flex items-center gap-2">
              🔗 分享达人 TOP 3
            </h3>
            <div className="space-y-3">
              {rankings.share_top3.map(([userId, count], index) => {
                const user = users[String(userId)];
                const nickname = user?.nickname || String(userId);
                return (
                  <div
                    key={userId}
                    className="flex items-center gap-3 p-2 rounded-lg bg-black/20"
                  >
                    <div className="relative shrink-0">
                      <UserAvatar 
                        userId={userId} 
                        nickname={nickname} 
                        className="w-10 h-10 text-xs" 
                      />
                      <div className={`absolute -top-2 -left-2 w-5 h-5 rounded-full flex items-center justify-center text-xs font-bold border border-black/50 shadow-sm ${
                        index === 0 ? 'bg-yellow-400 text-black' : 
                        index === 1 ? 'bg-gray-300 text-black' : 
                        'bg-amber-600 text-white'
                      }`}>
                        {index + 1}
                      </div>
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="text-white font-medium truncate text-sm" title={nickname}>{nickname}</div>
                      <div className="text-xs text-gray-400">{count} 次分享</div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* 学术高人 */}
        {rankings.academic_top3.length > 0 && (
          <div className="bg-linear-to-br from-emerald-900/30 to-teal-900/30 backdrop-blur-md border border-emerald-500/30 rounded-xl p-3">
            <h3 className="text-lg font-bold mb-4 text-emerald-400 flex items-center gap-2">
              📚 学术高人 TOP 3
            </h3>
            <div className="space-y-3">
              {rankings.academic_top3.map(([userId, count], index) => {
                const user = users[String(userId)];
                const nickname = user?.nickname || String(userId);
                return (
                  <div
                    key={userId}
                    className="flex items-center gap-3 p-2 rounded-lg bg-black/20"
                  >
                    <div className="relative shrink-0">
                      <UserAvatar 
                        userId={userId} 
                        nickname={nickname} 
                        className="w-10 h-10 text-xs" 
                      />
                      <div className={`absolute -top-2 -left-2 w-5 h-5 rounded-full flex items-center justify-center text-xs font-bold border border-black/50 shadow-sm ${
                        index === 0 ? 'bg-yellow-400 text-black' : 
                        index === 1 ? 'bg-gray-300 text-black' : 
                        'bg-amber-600 text-white'
                      }`}>
                        {index + 1}
                      </div>
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="text-white font-medium truncate text-sm" title={nickname}>{nickname}</div>
                      <div className="text-xs text-gray-400">{count} 份资料</div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </motion.div>
    </section>
  );
};

export default MediaStatsSection;
