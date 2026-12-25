import React, { useState, useEffect, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { useData } from '../contexts/DataContext';
import { Dialog, DialogPanel, Transition, TransitionChild } from '@headlessui/react';
import { Search, MessageSquare, Waypoints } from 'lucide-react';
import Fuse from 'fuse.js';
import { plainText } from './timeline/topics';

interface SearchItem {
  type: 'storyline' | 'instance';
  id: string;
  title: string;
  text: string;
  sub: string;
}

const SpotlightSearch: React.FC = () => {
  const { topics, loadTopics, users } = useData();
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

  useEffect(() => {
    if (isOpen) loadTopics();
    // loadTopics is a new function on every render and runs only once anyway.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen]);

  const fuse = useMemo(() => {
    const day = (d: string) => new Date(`${d}T00:00:00`).toLocaleDateString('zh-CN');
    const storylines: SearchItem[] = (topics?.storylines ?? []).map(s => ({
      type: 'storyline', id: s.id, title: plainText(s.title, users), text: plainText(s.summary, users), sub: `主线，${s.count}次`,
    }));
    const instances: SearchItem[] = (topics?.instances ?? []).map(i => ({
      type: 'instance', id: i.id, title: plainText(i.title, users), text: plainText(i.summary, users), sub: day(i.day),
    }));
    // ignoreLocation: a match late in a summary counts as much as one at its start.
    return new Fuse([...storylines, ...instances], {
      keys: [{ name: 'title', weight: 2 }, 'text'],
      threshold: 0.2,
      ignoreLocation: true,
    });
  }, [topics, users]);

  const results = useMemo(() => {
    if (!query || !fuse) return [];
    return fuse.search(query).slice(0, 10).map(r => r.item);
  }, [query, fuse]);

  const handleSelect = (item: SearchItem) => {
    setIsOpen(false);
    setQuery('');
    navigate(item.type === 'storyline' ? `/timeline?s=${item.id}` : `/timeline?i=${item.id}`);
  };

  return (
    <Transition show={isOpen} as={React.Fragment}>
      <Dialog as="div" className="relative z-200" onClose={() => setIsOpen(false)}>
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
                  placeholder="搜索话题…"
                  value={query}
                  onChange={e => setQuery(e.target.value)}
                  autoFocus
                />
                <div className="text-xs text-gray-500 font-mono border border-white/10 px-2 py-1 rounded">ESC</div>
              </div>

              {results.length > 0 && (
                <div className="max-h-[60vh] overflow-y-auto py-2">
                  {results.map(item => (
                    <button
                      key={`${item.type}-${item.id}`}
                      onClick={() => handleSelect(item)}
                      className="w-full flex items-center gap-4 px-4 py-3 hover:bg-white/10 transition-colors text-left group"
                    >
                      <div className="w-10 h-10 rounded-full flex items-center justify-center bg-purple-900 text-purple-400">
                        {item.type === 'storyline' ? <Waypoints size={20} /> : <MessageSquare size={20} />}
                      </div>
                      <div className="flex-1 min-w-0">
                        <div className="text-white font-medium truncate group-hover:text-cyan-300 transition-colors">{item.title}</div>
                        <div className="text-sm text-gray-500 truncate">{item.text}</div>
                      </div>
                      {item.sub && (
                         <div className="shrink-0 text-xs text-gray-500">{item.sub}</div>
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
                   输入关键词或群友昵称，搜主线和每一段对话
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

