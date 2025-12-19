import React, { useMemo, useState, useRef, useEffect } from 'react';
import { useData } from '../contexts/DataContext';
import { Link, useSearchParams } from 'react-router-dom';
import TimelineItem from '../components/TimelineItem';
import MonthlyTopTopicsBarChart from '../components/viz/MonthlyTopTopicsBarChart';
import TopicDetailModal from '../components/TopicDetailModal';
import YearCalendarHeatmap from '../components/viz/YearCalendarHeatmap';
import WordCloudCanvas from '../components/viz/WordCloudCanvas';
import type { Topic } from '../types/data';
import { ChevronDown } from 'lucide-react';

const Timeline: React.FC = () => {
  const { timeline, users, isLoading, globalStats, loadGlobalStats, monthlyWordcloud, loadMonthlyWordcloud } = useData();
  const [expandedMonths, setExpandedMonths] = useState<Record<string, boolean>>({});
  const [selectedTopic, setSelectedTopic] = useState<Topic | null>(null);
  const [filteredDate, setFilteredDate] = useState<string | null>(null);
  const monthRefs = useRef<Record<string, HTMLDivElement | null>>({});
  const monthObserver = useRef<IntersectionObserver | null>(null);
  const [visibleMonths, setVisibleMonths] = useState<Record<string, boolean>>({});
  const topicRefs = useRef<Record<number, HTMLDivElement | null>>({});
  
  const [searchParams, setSearchParams] = useSearchParams();

  // Load global stats
  useEffect(() => {
    loadGlobalStats();
    loadMonthlyWordcloud();
  }, [loadGlobalStats, loadMonthlyWordcloud]);

  useEffect(() => {
    monthObserver.current = new IntersectionObserver(
      entries => {
        entries.forEach(entry => {
          const monthKey = entry.target.getAttribute('data-month');
          if (!monthKey) return;
          setVisibleMonths(prev => {
            const nextVisible = entry.isIntersecting;
            if (prev[monthKey] === nextVisible) return prev;
            return { ...prev, [monthKey]: nextVisible };
          });
        });
      },
      { root: null, rootMargin: '800px 0px', threshold: 0.01 }
    );

    Object.values(monthRefs.current).forEach(el => {
      if (el) monthObserver.current?.observe(el);
    });

    return () => {
      monthObserver.current?.disconnect();
      monthObserver.current = null;
    };
  }, []);

  // Handle URL Query Params
  useEffect(() => {
    if (!isLoading && timeline.length > 0) {
      const topicId = searchParams.get('topic_id');
      if (topicId) {
        const topic = timeline.find(t => t.topic_id === Number(topicId));
        if (topic) {
          // Expand the month containing this topic
          const date = new Date(topic.start_ts);
          const monthKey = `${date.getFullYear()}年${date.getMonth() + 1}月`;
          setExpandedMonths(prev => ({ ...prev, [monthKey]: true }));
          setVisibleMonths(prev => ({ ...prev, [monthKey]: true }));
          
          // Scroll to the topic after a short delay to ensure DOM is ready
          setTimeout(() => {
            const topicEl = topicRefs.current[Number(topicId)];
            if (topicEl) {
              const y = topicEl.getBoundingClientRect().top + window.scrollY - 120;
              window.scrollTo({ top: y, behavior: 'smooth' });
              
              // Open the modal after scrolling
              setTimeout(() => {
                setSelectedTopic(topic);
              }, 500);
            }
          }, 100);
        }
      }
    }
  }, [searchParams, isLoading, timeline]);

  // Handle Modal Close: clear URL param
  const handleCloseModal = () => {
     setSelectedTopic(null);
     setSearchParams({});
  };

  const handleSelectTopic = (topic: Topic) => {
     setSelectedTopic(topic);
     setSearchParams({ topic_id: String(topic.topic_id) });
  };

  // Group by month
  const groupedTimeline = useMemo(() => {
    const groups: Record<string, Topic[]> = {};
    const sorted = [...timeline].sort((a, b) => new Date(a.start_ts).getTime() - new Date(b.start_ts).getTime());
    
    // Filter by date if filteredDate is set - check if the date falls within the topic's date range
    const filtered = filteredDate 
      ? sorted.filter(topic => {
          const topicStart = topic.start_ts.split('T')[0]; // Get date part only
          const topicEnd = topic.end_ts.split('T')[0];
          return filteredDate >= topicStart && filteredDate <= topicEnd;
        })
      : sorted;
    
    filtered.forEach(topic => {
      const date = new Date(topic.start_ts);
      const key = `${date.getFullYear()}年${date.getMonth() + 1}月`;
      if (!groups[key]) groups[key] = [];
      groups[key].push(topic);
    });
    return groups;
  }, [timeline, filteredDate]);

  const scrollToMonth = (month: string) => {
    setVisibleMonths(prev => ({ ...prev, [month]: true }));
    const el = monthRefs.current[month];
    if (el) {
      const y = el.getBoundingClientRect().top + window.scrollY - 100; // Offset for sticky header
      window.scrollTo({ top: y, behavior: 'smooth' });
    }
  };

  const toggleMonth = (month: string) => {
    setExpandedMonths(prev => ({ ...prev, [month]: !prev[month] }));
  };

  const setMonthRef = (month: string) => (el: HTMLDivElement | null) => {
    const previous = monthRefs.current[month];
    if (previous && monthObserver.current) {
      monthObserver.current.unobserve(previous);
    }
    monthRefs.current[month] = el;
    if (el && monthObserver.current) {
      monthObserver.current.observe(el);
    }
  };

  useEffect(() => {
    setVisibleMonths({});
  }, [filteredDate, timeline.length]);

  const isMajorTopic = (t: Topic) => {
    const messageCount = t.messages ?? t.message_count ?? 0;
    return messageCount > 30 || t.participant_count > 5 || (t.intensity || 0) > 1.0; 
  };

  if (isLoading) return <div className="min-h-screen bg-black text-cyan-400 flex items-center justify-center">Loading History...</div>;

  const monthLabelToId = (label: string) => {
    const m = label.match(/^(\d{4})年(\d{1,2})月$/);
    if (!m) return null;
    const year = m[1];
    const month = String(Number(m[2])).padStart(2, '0');
    return `${year}-${month}`;
  };

  const monthList = Object.keys(groupedTimeline);

  return (
    <div className="min-h-screen bg-slate-950 text-white font-sans selection:bg-cyan-500/30">
      {/* Navbar */}
      <nav className="fixed top-0 left-0 w-full bg-black/80 backdrop-blur-md border-b border-white/5 z-50 px-6 py-4 flex justify-between items-center">
        <Link to="/" className="text-xl font-black tracking-tighter hover:text-cyan-400 transition-colors">
          2025 REWIND
        </Link>
        <div className="flex gap-4 text-sm font-medium text-gray-400">
          <Link to="/timeline" className="text-white">时间轴</Link>
          <Link to="/graph" className="hover:text-white transition-colors">关系网</Link>
          <Link to="/report" className="hover:text-white transition-colors">我的报告</Link>
        </div>
      </nav>

      {/* Month Navigation Sidebar - only visible on large screens */}
      {monthList.length > 0 && (
        <aside className="hidden xl:block fixed left-8 top-32 z-40 w-40">
          <div className="bg-black/60 backdrop-blur-md border border-white/10 rounded-xl p-4 shadow-xl">
            <h3 className="text-xs font-mono text-gray-400 mb-3 uppercase tracking-wider">月份导航</h3>
            <div className="space-y-1">
              {monthList.map((month) => (
                <button
                  key={month}
                  onClick={() => scrollToMonth(month)}
                  className="block w-full text-left text-sm text-gray-300 hover:text-cyan-400 hover:bg-cyan-950/30 px-2 py-1.5 rounded transition-colors"
                >
                  {month}
                </button>
              ))}
            </div>
          </div>
        </aside>
      )}

      <div className="container mx-auto px-4 pt-24 pb-20 max-w-4xl">
        
        {/* Navigator Chart */}
        <div className="mb-12">
            <h2 className="text-2xl font-bold mb-6 text-transparent bg-clip-text bg-linear-to-r from-cyan-400 to-blue-500">
              每月话题热度排行
            </h2>
            <MonthlyTopTopicsBarChart topics={timeline} onMonthClick={scrollToMonth} topN={5} />
        </div>

        {/* Activity Calendar Heatmap */}
        {globalStats && globalStats.date_series && (
          <div className="mb-12">
            <h2 className="text-xl font-bold mb-4 text-transparent bg-clip-text bg-linear-to-r from-purple-400 to-pink-500">
              活跃日历
            </h2>
            <YearCalendarHeatmap 
              data={globalStats.date_series}
              onDayClick={(date) => setFilteredDate(date)}
            />
            {filteredDate && (
              <div className="mt-4 text-sm text-gray-400 text-center">
                已筛选: {filteredDate}
                <button 
                  onClick={() => setFilteredDate(null)}
                  className="ml-3 text-cyan-400 hover:text-cyan-300 underline"
                >
                  清除筛选
                </button>
              </div>
            )}
          </div>
        )}

        <div className="space-y-16">
          {Object.entries(groupedTimeline).map(([month, topics]) => {
            const majorTopics = topics.filter(isMajorTopic);
            const minorTopics = topics.filter(t => !isMajorTopic(t));
            const isExpanded = expandedMonths[month];
            const monthId = monthLabelToId(month);
            const cloudItems = monthId ? monthlyWordcloud?.[monthId] : null;
            
            const displayTopics = (majorTopics.length > 0) ? majorTopics : topics.slice(0, 3);
            const hiddenCount = topics.length - displayTopics.length;
            const isMonthVisible = visibleMonths[month];
            const estimatedHeight = 120
              + (cloudItems && cloudItems.length > 0 ? 320 : 0)
              + topics.length * 120;

            return (
              <div 
                key={month} 
                className="relative" 
                ref={setMonthRef(month)}
                data-month={month}
              >
                {/* Month Header - Sticky and Clickable */}
                <div className="sticky top-20 z-40 mb-8 pointer-events-none">
                  <button 
                    onClick={() => scrollToMonth(month)}
                    className="inline-block pointer-events-auto bg-cyan-950/90 backdrop-blur text-cyan-400 px-4 py-1 rounded-full text-sm font-mono border border-cyan-500/30 shadow-[0_0_15px_rgba(34,211,238,0.2)] hover:bg-cyan-900/90 hover:shadow-[0_0_20px_rgba(34,211,238,0.4)] transition-all cursor-pointer"
                    title="回到月初"
                  >
                    {month}
                  </button>
                </div>

                {/* Timeline Line */}
                <div className="absolute left-5.75 top-10 bottom-0 w-0.5 bg-linear-to-b from-cyan-500/50 via-slate-800 to-transparent"></div>

                {/* Items */}
                <div className="space-y-8 pl-16">
                  {isMonthVisible ? (
                    <>
                      {cloudItems && cloudItems.length > 0 && (
                        <div className="relative">
                          <div className="absolute -left-10.25 top-8 w-4 h-4 rounded-full bg-slate-950 border-2 border-purple-500 shadow-[0_0_10px_rgba(168,85,247,0.5)] z-10" />
                          <div className="border rounded-2xl bg-white/5 border-white/10 p-6 backdrop-blur-sm">
                            <div className="flex items-center justify-between gap-4 mb-4">
                              <div className="text-sm font-mono text-purple-300 bg-purple-950/30 px-2 py-1 rounded">
                                本月词云
                              </div>
                            </div>
                            <WordCloudCanvas items={cloudItems} seed={`month:${monthId}`} />
                          </div>
                        </div>
                      )}
                      {displayTopics.map((topic, idx) => (
                        <div key={topic.topic_id} ref={el => { topicRefs.current[topic.topic_id] = el; }}>
                          <TimelineItem 
                            topic={topic} 
                            users={users} 
                            index={idx}
                            onClick={handleSelectTopic}
                          />
                        </div>
                      ))}

                      {/* Minor Topics Expansion */}
                      {hiddenCount > 0 && !isExpanded && (
                        <button 
                          onClick={() => toggleMonth(month)}
                          className="group flex items-center gap-2 text-xs text-gray-500 hover:text-cyan-400 transition-colors bg-black/20 px-4 py-2 rounded-lg border border-white/5 hover:border-cyan-500/20 w-full md:w-auto"
                        >
                          <ChevronDown size={14} className="group-hover:animate-bounce" />
                          展开另外 {hiddenCount} 个次要话题...
                        </button>
                      )}

                      {/* Expanded Items */}
                      {isExpanded && minorTopics.length > 0 && (
                         <div className="space-y-3 pl-4 border-l border-white/5 animate-in fade-in slide-in-from-top-4 duration-500 mt-4">
                            <div className="text-[10px] font-mono text-gray-600 mb-2 uppercase tracking-wider">其他话题</div>
                            {minorTopics.map((topic, idx) => (
                              <div 
                                key={topic.topic_id} 
                                className="opacity-60 hover:opacity-100 transition-opacity"
                                ref={el => { topicRefs.current[topic.topic_id] = el; }}
                              >
                                  <TimelineItem 
                                    topic={topic} 
                                    users={users} 
                                    index={idx + 100} 
                                    onClick={handleSelectTopic}
                                    compact={true}
                                  />
                              </div>
                            ))}
                            <button 
                              onClick={() => toggleMonth(month)}
                              className="text-xs text-gray-600 hover:text-gray-400 py-3 w-full text-left"
                            >
                              收起列表
                            </button>
                         </div>
                      )}
                    </>
                  ) : (
                    <div
                      className="text-xs text-gray-500 bg-black/20 px-4 py-3 rounded-lg border border-white/5"
                      style={{ minHeight: `${estimatedHeight}px` }}
                    >
                      加载该月内容...
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
        
        <div className="text-center text-gray-500 mt-20 pb-10">
          - End of 2025 -
        </div>

        {/* Modal */}
        <TopicDetailModal 
          topic={selectedTopic} 
          users={users} 
          onClose={handleCloseModal} 
        />
      </div>
    </div>
  );
};

export default Timeline;
