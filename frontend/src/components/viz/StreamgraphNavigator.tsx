import React, { useMemo } from 'react';
import ReactECharts from 'echarts-for-react';
import type { Topic } from '../../types/data';

interface StreamgraphNavigatorProps {
  topics: Topic[];
  onMonthClick: (monthStr: string) => void;
}

const StreamgraphNavigator: React.FC<StreamgraphNavigatorProps> = ({ topics, onMonthClick }) => {
  const option = useMemo(() => {
    const getMessageCount = (t: Topic) => t.messages ?? t.message_count ?? 0;
    // 1. Prepare Data for Stacked Area (more robust than ThemeRiver)
    
    // Sort and pick Top 20 topics to avoid clutter
    const sortedTopics = [...topics].sort((a, b) => getMessageCount(b) - getMessageCount(a));
    const topTopics = sortedTopics.slice(0, 20); // Top 20
    
    // Determine Time Range (Global)
    if (topics.length === 0) return {};
    
    let minTime = Math.min(...topics.map(t => new Date(t.start_ts).getTime()));
    let maxTime = Math.max(...topics.map(t => new Date(t.end_ts).getTime()));
    const oneDay = 24 * 3600 * 1000;
    
    // Ensure at least 30 days window to avoid flat lines
    if (maxTime - minTime < oneDay * 30) {
       maxTime = minTime + oneDay * 30;
    }

    // Generate Time Axis (X-Axis)
    const timePoints: number[] = [];
    const steps = 100; // Fixed resolution
    const stepSize = (maxTime - minTime) / steps;
    
    for (let i = 0; i <= steps; i++) {
      timePoints.push(minTime + i * stepSize);
    }
    
    // Build Series Data
    const series = topTopics.map(topic => {
      const start = new Date(topic.start_ts).getTime();
      const end = new Date(topic.end_ts).getTime();
      const mid = (start + end) / 2;
      // Duration minimum 1 day
      const duration = Math.max(end - start, oneDay * 2); 
      const sigma = duration / 2.5; // Controls width
      const peak = getMessageCount(topic);

      const dataPoints = timePoints.map(tp => {
        // Gaussian bell curve
        if (tp < start - duration || tp > end + duration) return 0;
        const val = peak * Math.exp(-Math.pow(tp - mid, 2) / (2 * Math.pow(sigma, 2)));
        return val > 0.5 ? Number(val.toFixed(2)) : 0;
      });

      return {
        name: topic.title,
        type: 'line',
        stack: 'Total', // Stack them
        areaStyle: { opacity: 0.8 }, // Fill area
        showSymbol: false,
        lineStyle: { width: 0 }, // Hide line, just show area
        smooth: true,
        emphasis: { focus: 'series' },
        data: dataPoints.map((val, idx) => [timePoints[idx], val])
      };
    });

    return {
      tooltip: {
        trigger: 'axis',
        axisPointer: {
          type: 'line',
          lineStyle: { color: 'rgba(255,255,255,0.2)' }
        },
        formatter: (params: any) => {
          if (!params || params.length === 0) return '';
          const date = new Date(params[0].data[0]);
          let html = `<div style="margin-bottom:5px; font-weight:bold">${date.toLocaleDateString()}</div>`;
          // Show top 5 topics at this point
          const sorted = [...params].sort((a: any, b: any) => b.data[1] - a.data[1]);
          sorted.slice(0, 5).forEach((p: any) => {
             if (p.data[1] > 0.1) {
               html += `<div style="display:flex; justify-content:space-between; width:150px; font-size:12px">
                 <span style="color:${p.color}">● ${p.seriesName}</span>
                 <span>${Math.round(p.data[1])}</span>
               </div>`;
             }
          });
          return html;
        }
      },
      grid: {
        top: 10,
        bottom: 20,
        left: 0,
        right: 0,
        containLabel: false
      },
      xAxis: {
        type: 'time',
        boundaryGap: false,
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { show: false },
        axisLabel: { show: false } // Minimalist
      },
      yAxis: {
        type: 'value',
        show: false
      },
      series: series
    };
  }, [topics]);

  const handleChartClick = (params: any) => {
    if (params.value && params.value[0]) {
       const date = new Date(params.value[0]);
       const monthStr = `${date.getFullYear()}年${date.getMonth() + 1}月`;
       onMonthClick(monthStr);
    }
  };

  return (
    <div className="w-full h-48 bg-slate-900/50 rounded-xl border border-white/5 backdrop-blur overflow-hidden mb-8">
       <div className="p-4 border-b border-white/5 flex justify-between items-center">
          <h3 className="text-cyan-400 text-sm font-mono tracking-widest uppercase">年度话题流量</h3>
          <span className="text-xs text-gray-500">Top 20 活跃话题</span>
       </div>
       <ReactECharts 
         option={option} 
         style={{ height: '160px', width: '100%' }}
         onEvents={{ 'click': handleChartClick }}
       />
    </div>
  );
};

export default StreamgraphNavigator;
