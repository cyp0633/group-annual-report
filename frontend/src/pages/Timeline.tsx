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
import { GroupedVirtuoso, type VirtuosoHandle } from 'react-virtuoso';

type TimelineItemData =
  | { type: 'cloud'; month: string; monthId: string }
  | { type: 'topic'; topic: Topic; index: number }
  | { type: 'expand'; month: string; count: number }
  | { type: 'minor-topic'; topic: Topic; index: number };

const Timeline: React.FC = () => {
  const { timeline, users, isLoading, globalStats, loadGlobalStats, monthlyWordcloud, loadMonthlyWordcloud } = useData();
  const [expandedMonths, setExpandedMonths] = useState<Record<string, boolean>>({});
  const [selectedTopic, setSelectedTopic] = useState<Topic | null>(null);
  const [filteredDate, setFilteredDate] = useState<string | null>(null);
  const virtuosoRef = useRef<VirtuosoHandle>(null);

  const [searchParams, setSearchParams] = useSearchParams();

  // Load global stats
  useEffect(() => {
    loadGlobalStats();
    loadMonthlyWordcloud();
  }, [loadGlobalStats, loadMonthlyWordcloud]);

  const isMajorTopic = (t: Topic) => {
    const messageCount = t.messages ?? t.message_count ?? 0;
    return messageCount > 30 || t.participant_count > 5 || (t.intensity || 0) > 1.0;
  };

  const monthLabelToId = (label: string) => {
    const m = label.match(/^(\d{4})年(\d{1,2})月$/);
    if (!m) return null;
    const year = m[1];
    const month = String(Number(m[2])).padStart(2, '0');
    return `${year}-${month}`;
  };

  // Group by month
  const groupedTimeline = useMemo(() => {
    const groups: Record<string, Topic[]> = {};
    const sorted = [...timeline].sort((a, b) => new Date(a.start_ts).getTime() - new Date(b.start_ts).getTime());

    // Filter by date if filteredDate is set
    const filtered = filteredDate
      ? sorted.filter(topic => {
        const topicStart = topic.start_ts.split('T')[0];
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

  // Flatten data for Virtuoso
  const { flatItems, groupCounts, monthStartIndex } = useMemo(() => {
    const items: TimelineItemData[] = [];
    const counts: number[] = [];
    const startIndices: Record<string, number> = {};

    Object.entries(groupedTimeline).forEach(([month, topics]) => {
      startIndices[month] = items.length;
      let currentGroupCount = 0;

      // 1. Word Cloud
      const monthId = monthLabelToId(month);
      const cloudItems = monthId ? monthlyWordcloud?.[monthId] : null;
      if (cloudItems && cloudItems.length > 0) {
        items.push({ type: 'cloud', month, monthId: monthId! });
        currentGroupCount++;
      }

      // 2. Filter Topics
      const majorTopics = topics.filter(isMajorTopic);
      const minorTopics = topics.filter(t => !isMajorTopic(t));
      const displayTopics = (majorTopics.length > 0) ? majorTopics : topics.slice(0, 3);
      const hiddenCount = topics.length - displayTopics.length;

      // 3. Add Display Topics
      displayTopics.forEach((topic, idx) => {
        items.push({ type: 'topic', topic, index: idx });
        currentGroupCount++;
      });

      // 4. Expand Button or Minor Topics
      if (hiddenCount > 0) {
        if (!expandedMonths[month]) {
          items.push({ type: 'expand', month, count: hiddenCount });
          currentGroupCount++;
        } else {
          minorTopics.forEach((topic, idx) => {
            items.push({ type: 'minor-topic', topic, index: idx + 100 });
            currentGroupCount++;
          });
          // Add a "Collapse" button as the last item if needed, or we can just keep it expanded
          // Ideally we want a collapse button. Let's reuse 'expand' type but with special handling or just a new type.
          // For simplicity, let's treat the toggle logic in the item renderer. 
          // Actually, we can add a specific "collapse" item or just render it at the end of the list.
          // Let's add a collapse item for better UX
          items.push({ type: 'expand', month, count: -1 }); // count -1 indicates expanded/collapse
          currentGroupCount++;
        }
      }

      counts.push(currentGroupCount);
    });

    return { flatItems: items, groupCounts: counts, monthStartIndex: startIndices };
  }, [groupedTimeline, expandedMonths, monthlyWordcloud]);

  // Handle URL Query Params - Scroll to topic
  useEffect(() => {
    if (!isLoading && timeline.length > 0 && flatItems.length > 0) {
      const topicId = searchParams.get('topic_id');
      if (topicId) {
        const id = Number(topicId);
        // Find index in flatItems
        const index = flatItems.findIndex(item =>
          (item.type === 'topic' && item.topic.topic_id === id) ||
          (item.type === 'minor-topic' && item.topic.topic_id === id)
        );

        if (index !== -1) {
          // If it's a minor topic and not visible (i.e. month not expanded), we need to expand it first.
          // However, flatItems depends on expandedMonths. 
          // If the topic is hidden, it won't be in flatItems! 
          // We need to check the raw timeline to find the month, then expand it.

          const topic = timeline.find(t => t.topic_id === id);
          if (topic) {
            const date = new Date(topic.start_ts);
            const monthKey = `${date.getFullYear()}年${date.getMonth() + 1}月`;

            // Check if we need to expand
            const isHidden = !expandedMonths[monthKey] && !isMajorTopic(topic);

            if (isHidden) {
              setExpandedMonths(prev => ({ ...prev, [monthKey]: true }));
              // value will update in next render, effect will run again
              return;
            }

            // Scroll
            setTimeout(() => {
              virtuosoRef.current?.scrollToIndex({ index, align: 'center', offset: -100 });
              setTimeout(() => setSelectedTopic(topic), 300);
            }, 100);
          }
        }
      }
    }
  }, [searchParams, isLoading, timeline, flatItems, expandedMonths]);


  const handleCloseModal = () => {
    setSelectedTopic(null);
    setSearchParams({});
  };

  const handleSelectTopic = (topic: Topic) => {
    setSelectedTopic(topic);
    setSearchParams({ topic_id: String(topic.topic_id) });
  };

  const scrollToMonth = (month: string) => {
    const index = monthStartIndex[month];
    if (index !== undefined) {
      virtuosoRef.current?.scrollToIndex({ index, align: 'start', offset: -50 });
    }
  };

  const toggleMonth = (month: string) => {
    setExpandedMonths(prev => ({ ...prev, [month]: !prev[month] }));
  };

  if (isLoading) return <div className="min-h-screen bg-black text-cyan-400 flex items-center justify-center">Loading History...</div>;

  const monthList = Object.keys(groupedTimeline);

  return (
    <div className="bg-slate-950 text-white font-sans selection:bg-cyan-500/30 h-screen flex flex-col">
      {/* Navbar */}
      <nav className="fixed top-0 left-0 w-full bg-black/80 backdrop-blur-md border-b border-white/5 z-50 px-6 py-4 flex justify-between items-center shrink-0">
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

      {/* Main Content Area */}
      <div className="flex-1 w-full pt-20">
        <GroupedVirtuoso
          ref={virtuosoRef}
          groupCounts={groupCounts}
          className="h-full scrollbar-thin scrollbar-track-transparent scrollbar-thumb-white/10 hover:scrollbar-thumb-cyan-500/50"

          // Header: Charts (rendered as a simpler header component actually, or we can put it before the list)
          // Virtuoso has 'components' prop for Header.
          components={{
            Header: () => (
              <div className="container mx-auto px-4 pt-4 pb-12 max-w-4xl">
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
                <div className="absolute left-5.75 top-[600px] bottom-0 w-0.5 bg-linear-to-b from-cyan-500/50 via-slate-800 to-transparent pointer-events-none -z-10 hidden md:block"></div>
              </div>
            ),
            Footer: () => (
              <div className="text-center text-gray-500 py-10">
                - End of 2025 -
              </div>
            )
          }}

          groupContent={(index) => {
            const month = Object.keys(groupedTimeline)[index];
            return (
              <div className="pt-8 pb-4 bg-slate-950/95 backdrop-blur-sm z-30 container mx-auto max-w-4xl px-4 sticky top-0">
                <button
                  onClick={() => scrollToMonth(month)}
                  className="inline-block cursor-pointer bg-cyan-950/90 backdrop-blur text-cyan-400 px-4 py-1 rounded-full text-sm font-mono border border-cyan-500/30 shadow-[0_0_15px_rgba(34,211,238,0.2)] hover:bg-cyan-900/90 hover:shadow-[0_0_20px_rgba(34,211,238,0.4)] transition-all"
                >
                  {month}
                </button>
              </div>
            );
          }}

          itemContent={(index) => {
            const item = flatItems[index];
            if (!item) return null;

            return (
              <div className="container mx-auto max-w-4xl px-4 pl-8 md:pl-16 relative py-4">
                {/* Visual Vertical Line segment for this item */}
                <div className="absolute left-6 md:left-[23px] top-0 bottom-0 w-0.5 bg-slate-800/50 -z-10"></div>

                {item.type === 'cloud' && (
                  <div className="relative mb-4">
                    <div className="absolute -left-[27px] md:-left-[41px] top-8 w-4 h-4 rounded-full bg-slate-950 border-2 border-purple-500 shadow-[0_0_10px_rgba(168,85,247,0.5)] z-10" />
                    <div className="border rounded-2xl bg-white/5 border-white/10 p-6 backdrop-blur-sm">
                      <div className="flex items-center justify-between gap-4 mb-4">
                        <div className="text-sm font-mono text-purple-300 bg-purple-950/30 px-2 py-1 rounded">
                          本月词云
                        </div>
                      </div>
                      <WordCloudCanvas items={monthlyWordcloud?.[item.monthId] || []} seed={`month:${item.monthId}`} />
                    </div>
                  </div>
                )}

                {(item.type === 'topic' || item.type === 'minor-topic') && (
                  <div className={item.type === 'minor-topic' ? "opacity-60 hover:opacity-100 transition-opacity" : ""}>
                    <TimelineItem
                      topic={item.topic}
                      users={users}
                      index={item.index}
                      onClick={handleSelectTopic}
                      compact={item.type === 'minor-topic'}
                    />
                  </div>
                )}

                {item.type === 'expand' && (
                  <div className="pt-2">
                    <button
                      onClick={() => toggleMonth(item.month)}
                      className={`group flex items-center gap-2 text-xs text-gray-500 hover:text-cyan-400 transition-colors bg-black/20 px-4 py-2 rounded-lg border border-white/5 hover:border-cyan-500/20 w-full md:w-auto ${item.count === -1 ? "justify-center" : ""}`}
                    >
                      {item.count > 0 ? (
                        <>
                          <ChevronDown size={14} className="group-hover:animate-bounce" />
                          展开另外 {item.count} 个次要话题...
                        </>
                      ) : (
                        "收起列表"
                      )}
                    </button>
                  </div>
                )}
              </div>
            );
          }}
        />
      </div>

      {/* Modal */}
      <TopicDetailModal
        topic={selectedTopic}
        users={users}
        onClose={handleCloseModal}
      />
    </div>
  );
};

export default Timeline;
