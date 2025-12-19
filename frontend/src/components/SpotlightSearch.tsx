import React, { useState, useEffect, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { useData } from '../contexts/DataContext';
import { Dialog, DialogPanel, Transition, TransitionChild } from '@headlessui/react';
import { Search, User, MessageSquare } from 'lucide-react';
import Fuse from 'fuse.js';
import { deduplicateTimelineByTopicId } from '../utils/timelineUtils';

const SpotlightSearch: React.FC = () => {
  const { timeline, users } = useData();
  const [isOpen, setIsOpen] = useState(false);
  const [query, setQuery] = useState('');
  const navigate = useNavigate();

  // Toggle on Cmd+K
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault();
        setIsOpen(prev => !prev);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  // Initialize Fuse
  const fuse = useMemo(() => {
    if (!timeline.length && !Object.keys(users).length) return null;

    // Deduplicate timeline by topic_id (keep first occurrence)
    const uniqueTimeline = deduplicateTimelineByTopicId(timeline);

    const topicDocs = uniqueTimeline.map(t => ({
      type: 'topic',
      id: t.topic_id,
      title: t.title,
      text: t.summary,
      display: t.title,
      sub: new Date(t.start_ts).toLocaleDateString()
    }));

    const userDocs = Object.entries(users).map(([uid, u]) => ({
      type: 'user',
      id: uid,
      title: u.nickname || uid,
      text: uid,
      display: u.nickname || uid,
      sub: uid
    }));

    return new Fuse([...topicDocs, ...userDocs], {
      keys: ['title', 'text'],
      threshold: 0.3
    });
  }, [timeline, users]);

  const results = useMemo(() => {
    if (!query || !fuse) return [];
    return fuse.search(query).slice(0, 10).map(r => r.item);
  }, [query, fuse]);

  const handleSelect = (item: any) => {
    setIsOpen(false);
    setQuery('');
    if (item.type === 'topic') {
      // Navigate to timeline with topic param to open modal
      // We need to implement this logic in Timeline.tsx
      navigate(`/timeline?topic_id=${item.id}`);
    } else {
      // Navigate to report
      // We might need to handle query param in PersonalReport too if we want auto-open
      // But for now let's just go there and user can type? No that's bad UX.
      // Let's assume we can pass state or query param.
      // PersonalReport current implementation takes manual input. 
      // I should update PersonalReport to read from URL param.
      navigate(`/report?qq=${item.id}`);
    }
  };

  return (
    <Transition show={isOpen} as={React.Fragment}>
      <Dialog as="div" className="relative z-[200]" onClose={() => setIsOpen(false)}>
        <TransitionChild
          as={React.Fragment}
          enter="ease-out duration-300"
          enterFrom="opacity-0"
          enterTo="opacity-100"
          leave="ease-in duration-200"
          leaveFrom="opacity-100"
          leaveTo="opacity-0"
        >
          <div className="fixed inset-0 bg-black/60 backdrop-blur-sm" />
        </TransitionChild>

        <div className="fixed inset-0 overflow-y-auto p-4 pt-[20vh]">
          <TransitionChild
            as={React.Fragment}
            enter="ease-out duration-300"
            enterFrom="opacity-0 scale-95"
            enterTo="opacity-100 scale-100"
            leave="ease-in duration-200"
            leaveFrom="opacity-100 scale-100"
            leaveTo="opacity-0 scale-95"
          >
            <DialogPanel className="mx-auto max-w-xl w-full bg-slate-900 border border-white/20 shadow-2xl rounded-2xl overflow-hidden divide-y divide-white/10">
              <div className="flex items-center px-4 py-4 gap-3">
                <Search className="w-6 h-6 text-gray-400" />
                <input
                  className="flex-1 bg-transparent text-xl text-white placeholder-gray-500 focus:outline-none"
                  placeholder="搜索话题或群友..."
                  value={query}
                  onChange={e => setQuery(e.target.value)}
                  autoFocus
                />
                <div className="text-xs text-gray-500 font-mono border border-white/10 px-2 py-1 rounded">ESC</div>
              </div>

              {results.length > 0 && (
                <div className="max-h-[60vh] overflow-y-auto py-2">
                  {results.map((item: any) => (
                    <button
                      key={`${item.type}-${item.id}`}
                      onClick={() => handleSelect(item)}
                      className="w-full flex items-center gap-4 px-4 py-3 hover:bg-white/10 transition-colors text-left group"
                    >
                      <div className={`w-10 h-10 rounded-full flex items-center justify-center ${item.type === 'user' ? 'bg-cyan-900 text-cyan-400' : 'bg-purple-900 text-purple-400'}`}>
                        {item.type === 'user' ? <User size={20} /> : <MessageSquare size={20} />}
                      </div>
                      <div className="flex-1 min-w-0">
                        <div className="text-white font-medium truncate group-hover:text-cyan-300 transition-colors">{item.display}</div>
                        <div className="text-sm text-gray-500 truncate">{item.type === 'topic' ? item.text : `QQ: ${item.sub}`}</div>
                      </div>
                      {item.type === 'topic' && (
                         <div className="text-xs text-gray-600 font-mono">{item.sub}</div>
                      )}
                    </button>
                  ))}
                </div>
              )}

              {query && results.length === 0 && (
                <div className="p-8 text-center text-gray-500">
                  没有找到相关结果
                </div>
              )}
              
              {!query && (
                 <div className="p-4 text-xs text-gray-600 text-center">
                   输入关键词搜索，支持拼音模糊匹配 (取决于 Fuse 配置)
                 </div>
              )}
            </DialogPanel>
          </TransitionChild>
        </div>
      </Dialog>
    </Transition>
  );
};

export default SpotlightSearch;

