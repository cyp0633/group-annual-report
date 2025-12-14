import React, { useMemo } from 'react';

interface DayData {
  date: string;
  message_count: number;
  active_users: number;
  active_topics: number;
}

interface YearCalendarHeatmapProps {
  data: DayData[];
  onDayClick?: (date: string) => void;
}

const YearCalendarHeatmap: React.FC<YearCalendarHeatmapProps> = ({ data, onDayClick }) => {
  const { weeks, maxCount } = useMemo(() => {
    if (!data || data.length === 0) return { weeks: [], maxCount: 0 };
    
    // Find max for normalization
    const max = Math.max(...data.map(d => d.message_count), 1);
    
    // Group by weeks
    const dateMap = new Map(data.map(d => [d.date, d]));
    const sortedDates = [...data].sort((a, b) => a.date.localeCompare(b.date));
    
    if (sortedDates.length === 0) return { weeks: [], maxCount: max };
    
    const firstDate = new Date(sortedDates[0].date);
    const lastDate = new Date(sortedDates[sortedDates.length - 1].date);
    
    // Start from the Sunday before first date
    const startDate = new Date(firstDate);
    startDate.setDate(startDate.getDate() - startDate.getDay());
    
    const weeksList: DayData[][] = [];
    let currentWeek: DayData[] = [];
    let currentDate = new Date(startDate);
    
    while (currentDate <= lastDate || currentWeek.length > 0) {
      const dateStr = currentDate.toISOString().split('T')[0];
      const dayData = dateMap.get(dateStr) || {
        date: dateStr,
        message_count: 0,
        active_users: 0,
        active_topics: 0,
      };
      
      currentWeek.push(dayData);
      
      if (currentWeek.length === 7) {
        weeksList.push(currentWeek);
        currentWeek = [];
      }
      
      currentDate.setDate(currentDate.getDate() + 1);
      
      if (currentDate > lastDate && currentWeek.length === 0) break;
    }
    
    return { weeks: weeksList, maxCount: max };
  }, [data]);
  
  const getColor = (count: number) => {
    if (count === 0) return 'bg-gray-900';
    const intensity = Math.min(count / maxCount, 1);
    if (intensity < 0.25) return 'bg-cyan-900/40';
    if (intensity < 0.5) return 'bg-cyan-700/60';
    if (intensity < 0.75) return 'bg-cyan-500/80';
    return 'bg-cyan-400';
  };
  
  if (weeks.length === 0) return null;
  
  return (
    <div className="overflow-x-auto pb-4">
      <div className="inline-flex gap-1">
        {weeks.map((week, weekIdx) => (
          <div key={weekIdx} className="flex flex-col gap-1">
            {week.map((day, dayIdx) => (
              <div
                key={dayIdx}
                onClick={() => day.message_count > 0 && onDayClick?.(day.date)}
                className={`
                  w-3 h-3 rounded-sm ${getColor(day.message_count)}
                  ${day.message_count > 0 ? 'cursor-pointer hover:ring-2 hover:ring-cyan-400' : ''}
                  transition-all
                `}
                title={`${day.date}: ${day.message_count} 条消息`}
              />
            ))}
          </div>
        ))}
      </div>
      <div className="flex gap-2 items-center mt-2 text-xs text-gray-500">
        <span>少</span>
        <div className="flex gap-1">
          <div className="w-3 h-3 rounded-sm bg-gray-900" />
          <div className="w-3 h-3 rounded-sm bg-cyan-900/40" />
          <div className="w-3 h-3 rounded-sm bg-cyan-700/60" />
          <div className="w-3 h-3 rounded-sm bg-cyan-500/80" />
          <div className="w-3 h-3 rounded-sm bg-cyan-400" />
        </div>
        <span>多</span>
      </div>
    </div>
  );
};

export default YearCalendarHeatmap;

