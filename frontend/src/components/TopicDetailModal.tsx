import React, { useEffect } from 'react';
import { Dialog, DialogPanel, DialogTitle, Transition, TransitionChild } from '@headlessui/react';
import { X } from 'lucide-react';
import type { Topic, UserMap } from '../types/data';
import { useData } from '../contexts/DataContext';
import UserAvatar from './ui/UserAvatar';

interface TopicDetailModalProps {
  topic: Topic | null;
  users: UserMap;
  onClose: () => void;
}

const TopicDetailModal: React.FC<TopicDetailModalProps> = ({ topic, users, onClose }) => {
  const { topicMetricsExtra, loadTopicMetricsExtra } = useData();

  useEffect(() => {
    if (topic) {
      loadTopicMetricsExtra();
    }
  }, [topic, loadTopicMetricsExtra]);

  if (!topic) return null;

  const isOpen = !!topic;
  const extra = topicMetricsExtra?.[topic.topic_id];

  // Mock Keywords (if not present)
  const keywords = topic.keywords ? Object.entries(topic.keywords).sort((a,b) => b[1] - a[1]).slice(0, 10) : [];

  return (
    <Transition show={isOpen} as={React.Fragment}>
      <Dialog as="div" className="relative z-50" onClose={onClose}>
        <TransitionChild
          as={React.Fragment}
          enter="ease-out duration-300"
          enterFrom="opacity-0"
          enterTo="opacity-100"
          leave="ease-in duration-200"
          leaveFrom="opacity-100"
          leaveTo="opacity-0"
        >
          <div className="fixed inset-0 bg-black/80 backdrop-blur-sm" />
        </TransitionChild>

        <div className="fixed inset-0 overflow-y-auto">
          <div className="flex min-h-full items-center justify-center p-4 text-center">
            <TransitionChild
              as={React.Fragment}
              enter="ease-out duration-300"
              enterFrom="opacity-0 scale-95"
              enterTo="opacity-100 scale-100"
              leave="ease-in duration-200"
              leaveFrom="opacity-100 scale-100"
              leaveTo="opacity-0 scale-95"
            >
              <DialogPanel className="w-full max-w-2xl transform overflow-hidden rounded-xl bg-neutral-950/95 backdrop-blur-xl border border-white/10 p-5 md:p-6 text-left align-middle transition-all">
                
                {/* Header */}
                <div className="flex justify-between items-start mb-6">
                  <div>
                     <div className="flex items-center gap-3 mb-2">
                        <span className="text-xs font-mono text-cyan-300 bg-cyan-400/10 px-2 py-1 rounded">
                             {new Date(topic.start_ts).toLocaleDateString()}
                        </span>
                        {topic.category && (
                             <span className="text-xs text-purple-300 bg-purple-400/10 border border-purple-400/30 px-2 py-0.5 rounded-full">
                               {topic.category}
                             </span>
                        )}
                     </div>
                     <DialogTitle as="h3" className="text-2xl font-black text-white leading-tight">
                        {topic.title}
                     </DialogTitle>
                  </div>
                  <button onClick={onClose} aria-label="关闭" className="p-2 border border-white/10 hover:bg-white/10 rounded-full transition-colors">
                    <X className="w-5 h-5 text-gray-400" />
                  </button>
                </div>

                {/* Content */}
                <div className="space-y-6">
                   {/* Summary Section */}
                   <div className="bg-white/5 p-4 rounded-xl border border-white/10">
                      <p className="text-gray-300 leading-relaxed text-sm md:text-base">
                        {topic.summary}
                      </p>
                   </div>

                   {/* Stats Grid */}
                   <div className="grid grid-cols-3 gap-3">
                      {[
                        { icon: '💬', value: String(topic.message_count || 0), label: '消息数' },
                        { icon: '👥', value: String(topic.participant_count || 0), label: '参与人数' },
                        { icon: '🔥', value: (topic.intensity || 0).toFixed(1), label: '讨论热度' },
                      ].map(c => (
                        <div key={c.label} className="bg-white/5 border border-white/10 p-3 rounded-xl text-center">
                          <div className="text-2xl mb-1">{c.icon}</div>
                          <div className="text-xl font-bold text-white font-mono">{c.value}</div>
                          <div className="text-xs text-gray-500 uppercase tracking-wider">{c.label}</div>
                        </div>
                      ))}
                   </div>

                   {/* Keywords Cloud (Simple List) */}
                   {keywords.length > 0 && (
                     <div>
                       <h4 className="text-xs text-gray-500 mb-3 uppercase tracking-wider">关键词</h4>
                       <div className="flex flex-wrap gap-2">
                         {keywords.map(([word]) => (
                           <span key={word} className="px-3 py-1 bg-white/5 rounded-full text-xs text-gray-300 border border-white/10">
                             #{word}
                           </span>
                         ))}
                       </div>
                     </div>
                   )}

                   {/* Topic Metrics (Duration & Revivals) */}
                   {extra && (
                     <div>
                       <h4 className="text-xs text-gray-500 mb-3 uppercase tracking-wider">话题指标</h4>
                       <div className="grid grid-cols-2 gap-3">
                         <div className="bg-white/5 border border-white/10 p-3 rounded-xl text-center">
                           <div className="text-2xl mb-1">⏱️</div>
                           <div className="text-xl font-bold text-white"><span className="font-mono">{extra.duration_hours.toFixed(1)}</span> 小时</div>
                           <div className="text-xs text-gray-500 uppercase tracking-wider">持续时长</div>
                         </div>
                         <div className="bg-white/5 border border-white/10 p-3 rounded-xl text-center">
                           <div className="text-2xl mb-1">🔁</div>
                           <div className="text-xl font-bold text-white"><span className="font-mono">{extra.revival_count}</span> 次</div>
                           <div className="text-xs text-gray-500 uppercase tracking-wider">话题复燃</div>
                         </div>
                       </div>
                     </div>
                   )}

                   {/* Top Participants */}
                   {extra && extra.top_participants && extra.top_participants.length > 0 && (
                     <div>
                       <h4 className="text-xs text-gray-500 mb-3 uppercase tracking-wider">最活跃成员</h4>
                       <div className="flex flex-wrap gap-2">
                         {extra.top_participants.slice(0, 8).map(p => (
                           <div key={p.user_id} className="flex items-center gap-2 bg-white/5 px-3 py-2 rounded-xl border border-white/10">
                             <UserAvatar 
                               userId={p.user_id} 
                               nickname={users[p.user_id]?.nickname || String(p.user_id)} 
                               className="w-8 h-8 text-xs" 
                             />
                             <div>
                               <div className="text-xs text-white font-medium">
                                 {users[p.user_id]?.nickname || p.user_id}
                               </div>
                               <div className="text-[10px] text-gray-500">
                                 {p.message_count}条消息
                               </div>
                             </div>
                           </div>
                         ))}
                       </div>
                     </div>
                   )}

                   {/* Participants List */}
                   {(topic.participants && topic.participants.length > 0) && (
                   <div>
                      <h4 className="text-xs text-gray-500 mb-3 uppercase tracking-wider">全部参与成员</h4>
                      <div className="flex flex-wrap gap-3">
                         {topic.participants.slice(0, 15).map(uid => (
                            <div key={uid} className="flex items-center gap-2 bg-white/5 border border-white/10 pr-3 rounded-full">
                               <UserAvatar 
                                  userId={uid} 
                                  nickname={users[uid]?.nickname || String(uid)} 
                                  className="w-8 h-8 text-xs" 
                               />
                               <span className="text-xs text-gray-300 max-w-20 truncate">
                                  {users[uid]?.nickname || uid}
                               </span>
                            </div>
                         ))}
                         {topic.participants.length > 15 && (
                           <div className="text-xs text-gray-500 flex items-center">
                             还有 {topic.participants.length - 15} 人
                           </div>
                         )}
                      </div>
                   </div>
                   )}

                </div>

                {/* Footer */}
                <div className="mt-8 pt-6 border-t border-white/10 text-center">
                   <p className="text-xs text-gray-600 font-mono">
                      Topic ID: {topic.topic_id} | Start: {new Date(topic.start_ts).toLocaleString()}
                   </p>
                </div>

              </DialogPanel>
            </TransitionChild>
          </div>
        </div>
      </Dialog>
    </Transition>
  );
};

export default TopicDetailModal;
