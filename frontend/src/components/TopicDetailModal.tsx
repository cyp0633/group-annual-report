import React, { useEffect } from 'react';
import { Dialog, DialogPanel, DialogTitle, Transition, TransitionChild } from '@headlessui/react';
import { X, MessageSquare, Users, Star, Clock, RotateCcw } from 'lucide-react';
import type { Topic, UserMap } from '../types/data';
import { useData } from '../contexts/DataContext';
import QuoteCard from './viz/QuoteCard';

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
              <DialogPanel className="w-full max-w-2xl transform overflow-hidden rounded-2xl bg-slate-900 border border-white/10 p-6 text-left align-middle shadow-xl transition-all">
                
                {/* Header */}
                <div className="flex justify-between items-start mb-6">
                  <div>
                     <div className="flex items-center gap-3 mb-2">
                        <span className="text-xs font-mono text-cyan-400 bg-cyan-950/30 px-2 py-1 rounded">
                             {new Date(topic.start_ts).toLocaleDateString()}
                        </span>
                        {topic.category && (
                             <span className="text-xs font-bold text-purple-400 border border-purple-500/30 px-2 py-1 rounded-full uppercase tracking-wider">
                               {topic.category}
                             </span>
                        )}
                     </div>
                     <DialogTitle as="h3" className="text-2xl font-black text-white leading-tight">
                        {topic.title}
                     </DialogTitle>
                  </div>
                  <button onClick={onClose} className="p-2 hover:bg-white/10 rounded-full transition-colors">
                    <X className="w-6 h-6 text-gray-400" />
                  </button>
                </div>

                {/* Content */}
                <div className="space-y-6">
                   {/* Summary Section */}
                   <div className="bg-white/5 p-4 rounded-xl border-l-4 border-cyan-500">
                      <p className="text-gray-300 leading-relaxed text-sm md:text-base">
                        {topic.summary}
                      </p>
                   </div>

                   {/* Stats Grid */}
                   <div className="grid grid-cols-3 gap-4">
                      <div className="bg-white/5 p-3 rounded-lg text-center">
                         <div className="flex justify-center mb-1"><MessageSquare size={18} className="text-cyan-400" /></div>
                         <div className="text-xl font-bold text-white">{topic.message_count || 0}</div>
                         <div className="text-[10px] uppercase text-gray-500 tracking-wider">消息数</div>
                      </div>
                      <div className="bg-white/5 p-3 rounded-lg text-center">
                         <div className="flex justify-center mb-1"><Users size={18} className="text-purple-400" /></div>
                         <div className="text-xl font-bold text-white">{topic.participant_count || 0}</div>
                         <div className="text-[10px] uppercase text-gray-500 tracking-wider">参与人数</div>
                      </div>
                      <div className="bg-white/5 p-3 rounded-lg text-center">
                         <div className="flex justify-center mb-1"><Star size={18} className="text-yellow-400" /></div>
                         <div className="text-xl font-bold text-white">{(topic.intensity || 0).toFixed(1)}</div>
                         <div className="text-[10px] uppercase text-gray-500 tracking-wider">讨论热度</div>
                      </div>
                   </div>

                   {/* Keywords Cloud (Simple List) */}
                   {keywords.length > 0 && (
                     <div>
                       <h4 className="text-sm font-bold text-gray-400 mb-3 uppercase tracking-wider">关键词</h4>
                       <div className="flex flex-wrap gap-2">
                         {keywords.map(([word]) => (
                           <span key={word} className="px-3 py-1 bg-slate-800 rounded-full text-xs text-gray-300 border border-white/5">
                             #{word}
                           </span>
                         ))}
                       </div>
                     </div>
                   )}

                   {/* Topic Metrics (Duration & Revivals) */}
                   {extra && (
                     <div>
                       <h4 className="text-sm font-bold text-gray-400 mb-3 uppercase tracking-wider">话题指标</h4>
                       <div className="grid grid-cols-2 gap-4">
                         <div className="bg-white/5 p-3 rounded-lg text-center">
                           <div className="flex justify-center mb-1"><Clock size={18} className="text-cyan-400" /></div>
                           <div className="text-xl font-bold text-white">{extra.duration_hours.toFixed(1)}小时</div>
                           <div className="text-[10px] uppercase text-gray-500 tracking-wider">持续时长</div>
                         </div>
                         <div className="bg-white/5 p-3 rounded-lg text-center">
                           <div className="flex justify-center mb-1"><RotateCcw size={18} className="text-purple-400" /></div>
                           <div className="text-xl font-bold text-white">{extra.revival_count}次</div>
                           <div className="text-[10px] uppercase text-gray-500 tracking-wider">话题复燃</div>
                         </div>
                       </div>
                     </div>
                   )}

                   {/* Top Participants */}
                   {extra && extra.top_participants && extra.top_participants.length > 0 && (
                     <div>
                       <h4 className="text-sm font-bold text-gray-400 mb-3 uppercase tracking-wider">最活跃成员</h4>
                       <div className="flex flex-wrap gap-2">
                         {extra.top_participants.slice(0, 8).map(p => (
                           <div key={p.user_id} className="flex items-center gap-2 bg-white/5 px-3 py-2 rounded-lg border border-white/10">
                             <div className="w-8 h-8 rounded-full bg-gradient-to-br from-cyan-500 to-blue-600 flex items-center justify-center text-xs font-bold text-white">
                               {(users[p.user_id]?.nickname || String(p.user_id))[0]}
                             </div>
                             <div>
                               <div className="text-xs text-white font-medium">
                                 {users[p.user_id]?.nickname || p.user_id}
                               </div>
                               <div className="text-[10px] text-gray-500">
                                 {p.message_count} 条消息
                               </div>
                             </div>
                           </div>
                         ))}
                       </div>
                     </div>
                   )}

                   {/* Highlight Quotes */}
                   {extra && extra.highlight_quotes && extra.highlight_quotes.length > 0 && (
                     <details className="group">
                       <summary className="cursor-pointer text-sm font-bold text-gray-400 mb-3 uppercase tracking-wider hover:text-cyan-400 transition-colors">
                         💬 金句精选 ({extra.highlight_quotes.length})
                       </summary>
                       <div className="space-y-3 mt-3">
                         {extra.highlight_quotes.map(q => (
                           <QuoteCard 
                             key={q.seq}
                             text={q.text}
                             author={q.sender_nickname}
                             refs={q.reference_count}
                           />
                         ))}
                       </div>
                     </details>
                   )}

                   {/* Participants List */}
                   {(topic.participants && topic.participants.length > 0) && (
                   <div>
                      <h4 className="text-sm font-bold text-gray-400 mb-3 uppercase tracking-wider">全部参与成员</h4>
                      <div className="flex flex-wrap gap-3">
                         {topic.participants.slice(0, 15).map(uid => (
                            <div key={uid} className="flex items-center gap-2 bg-white/5 pr-3 rounded-full">
                               <div className="w-8 h-8 rounded-full bg-gradient-to-br from-cyan-500 to-blue-600 flex items-center justify-center text-xs font-bold text-white">
                                  {(users[uid]?.nickname || String(uid))[0]}
                               </div>
                               <span className="text-xs text-gray-300 max-w-[80px] truncate">
                                  {users[uid]?.nickname || uid}
                               </span>
                            </div>
                         ))}
                         {topic.participants.length > 15 && (
                           <div className="text-xs text-gray-500 flex items-center">
                             +{topic.participants.length - 15} more
                           </div>
                         )}
                      </div>
                   </div>
                   )}

                </div>

                {/* Footer */}
                <div className="mt-8 pt-6 border-t border-white/10 text-center">
                   <p className="text-xs text-gray-500">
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

