import React, { useMemo } from 'react';
import { useData } from '../contexts/DataContext';
import { Link } from 'react-router-dom';
import TimelineItem from '../components/TimelineItem';
import type { Topic } from '../types/data';

const Timeline: React.FC = () => {
  const { timeline, users, isLoading } = useData();

  // Group by month
  const groupedTimeline = useMemo(() => {
    const groups: Record<string, Topic[]> = {};
    timeline.forEach(topic => {
      const date = new Date(topic.start_ts);
      const key = `${date.getFullYear()}年${date.getMonth() + 1}月`;
      if (!groups[key]) groups[key] = [];
      groups[key].push(topic);
    });
    return groups;
  }, [timeline]);

  if (isLoading) return <div className="min-h-screen bg-black text-cyan-400 flex items-center justify-center">Loading History...</div>;

  return (
    <div className="min-h-screen bg-slate-950 text-white">
      {/* Navbar */}
      <nav className="fixed top-0 left-0 w-full bg-black/50 backdrop-blur-md border-b border-white/5 z-50 px-6 py-4 flex justify-between items-center">
        <Link to="/" className="text-xl font-black tracking-tighter hover:text-cyan-400 transition-colors">
          2025 REWIND
        </Link>
        <div className="flex gap-4 text-sm font-medium text-gray-400">
          <Link to="/timeline" className="text-white">时间轴</Link>
          <Link to="/graph" className="hover:text-white transition-colors">关系网</Link>
          <Link to="/report" className="hover:text-white transition-colors">我的报告</Link>
        </div>
      </nav>

      <div className="container mx-auto px-4 pt-24 pb-20 max-w-4xl">
        <div className="space-y-16">
          {Object.entries(groupedTimeline).map(([month, topics]) => (
            <div key={month} className="relative">
              {/* Month Header - Sticky */}
              <div className="sticky top-20 z-30 mb-8">
                <div className="inline-block bg-cyan-950/80 backdrop-blur text-cyan-400 px-4 py-1 rounded-full text-sm font-mono border border-cyan-500/30 shadow-[0_0_15px_rgba(34,211,238,0.2)]">
                  {month}
                </div>
              </div>

              {/* Timeline Line */}
              <div className="absolute left-[23px] top-10 bottom-0 w-0.5 bg-gradient-to-b from-cyan-500/50 via-slate-800 to-transparent"></div>

              {/* Items */}
              <div className="space-y-8 pl-16">
                {topics.map((topic, idx) => (
                  <TimelineItem 
                    key={topic.topic_id} 
                    topic={topic} 
                    users={users} 
                    index={idx}
                  />
                ))}
              </div>
            </div>
          ))}
        </div>
        
        <div className="text-center text-gray-500 mt-20 pb-10">
          - End of 2025 -
        </div>
      </div>
    </div>
  );
};

export default Timeline;

