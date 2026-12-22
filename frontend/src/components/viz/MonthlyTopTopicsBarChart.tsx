import React, { useMemo } from 'react';
import ReactECharts from 'echarts-for-react';
import type { Topic } from '../../types/data';

interface MonthlyTopTopicsBarChartProps {
  topics: Topic[];
  onMonthClick: (monthStr: string) => void;
  topN?: number; // 每月显示top N的话题，默认5
}

const MonthlyTopTopicsBarChart: React.FC<MonthlyTopTopicsBarChartProps> = ({ 
  topics, 
  onMonthClick,
  topN = 5 
}) => {
  const option = useMemo(() => {
    if (topics.length === 0) return {};

    const getMessageCount = (t: Topic) => t.messages ?? t.message_count ?? 0;

    // 按月份分组话题
    const monthlyTopics: Record<string, Topic[]> = {};
    
    topics.forEach(topic => {
      const date = new Date(topic.start_ts);
      const monthKey = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`;
      if (!monthlyTopics[monthKey]) {
        monthlyTopics[monthKey] = [];
      }
      monthlyTopics[monthKey].push(topic);
    });

    // 对每个月的话题按消息数排序，取top N
    const months = Object.keys(monthlyTopics).sort();
    const monthLabels = months.map(m => {
      const [year, month] = m.split('-');
      return `${year}年${parseInt(month)}月`;
    });

    // 为每个话题创建一个系列（以便显示不同颜色）
    // 但这样可能会太多，所以我们采用另一种方式：
    // 每月显示top N的话题作为堆叠柱状图

    // 先找出所有出现过的top话题
    const allTopTopics = new Set<string>();
    const monthlyData: Record<string, Record<string, number>> = {};

    months.forEach(month => {
      const topicsInMonth = monthlyTopics[month]
        .sort((a, b) => getMessageCount(b) - getMessageCount(a))
        .slice(0, topN);
      
      monthlyData[month] = {};
      topicsInMonth.forEach(topic => {
        const topicKey = topic.title || `话题${topic.topic_id}`;
        allTopTopics.add(topicKey);
        monthlyData[month][topicKey] = getMessageCount(topic);
      });
    });

    // 生成颜色
    const colors = [
      '#22d3ee', // cyan
      '#a78bfa', // violet  
      '#f472b6', // pink
      '#fb923c', // orange
      '#34d399', // emerald
      '#fbbf24', // amber
      '#60a5fa', // blue
      '#f87171', // red
      '#4ade80', // green
      '#c084fc', // purple
    ];

    // 为每个话题创建系列（只显示在它出现的月份）
    const topTopicsList = Array.from(allTopTopics);
    const series = topTopicsList.map((topicName, idx) => ({
      name: topicName,
      type: 'bar',
      stack: 'total',
      emphasis: {
        focus: 'series'
      },
      itemStyle: {
        color: colors[idx % colors.length]
      },
      data: months.map(month => monthlyData[month][topicName] || 0)
    }));

    return {
      tooltip: {
        trigger: 'axis',
        axisPointer: {
          type: 'shadow',
          shadowStyle: { color: 'rgba(255,255,255,0.05)' }
        },
        backgroundColor: 'rgba(0,0,0,0.85)',
        borderColor: 'rgba(255,255,255,0.1)',
        borderRadius: 12,
        extraCssText: 'backdrop-filter: blur(12px);',
        textStyle: { color: '#fff' },
        formatter: (params: any) => {
          if (!params || params.length === 0) return '';
          const monthLabel = params[0].axisValue;
          let html = `<div style="margin-bottom:8px; font-weight:bold; font-size:14px">${monthLabel}</div>`;
          
          // 按值排序显示
          const sorted = [...params]
            .filter((p: any) => p.value > 0)
            .sort((a: any, b: any) => b.value - a.value);
          
          sorted.forEach((p: any) => {
            html += `<div style="display:flex; justify-content:space-between; gap:20px; font-size:12px; margin-bottom:4px">
              <span><span style="display:inline-block; width:10px; height:10px; border-radius:2px; background-color:${p.color}; margin-right:6px"></span>${p.seriesName}</span>
              <span style="font-weight:bold; font-family: ui-monospace, monospace">${p.value} 条</span>
            </div>`;
          });
          
          return html;
        }
      },
      legend: {
        show: false, // 话题太多，不显示图例
      },
      grid: {
        top: 20,
        bottom: 40,
        left: 40,
        right: 20,
        containLabel: true
      },
      xAxis: {
        type: 'category',
        data: monthLabels,
        axisLabel: {
          color: '#9ca3af',
          fontSize: 11,
          rotate: 45,
          interval: 0
        },
        axisLine: {
          lineStyle: {
            color: 'rgba(255,255,255,0.1)'
          }
        },
        axisTick: {
          show: false
        }
      },
      yAxis: {
        type: 'value',
        axisLabel: {
          color: '#6b7280',
          fontSize: 11,
          formatter: (value: number) => {
            if (value >= 1000) return `${(value / 1000).toFixed(1)}k`;
            return value.toString();
          }
        },
        splitLine: {
          lineStyle: {
            color: 'rgba(255,255,255,0.05)'
          }
        },
        axisLine: {
          show: false
        }
      },
      series: series
    };
  }, [topics, topN]);

  const handleChartClick = (params: any) => {
    if (params.name) {
      // params.name 是月份标签，如 "2025年1月"
      onMonthClick(params.name);
    }
  };

  return (
    <div className="w-full bg-white/5 rounded-xl border border-white/10 backdrop-blur-md overflow-hidden">
      <div className="px-4 md:px-6 pt-4 md:pt-5 flex flex-wrap justify-between items-baseline gap-x-4 gap-y-1">
        <h3 className="text-lg font-bold text-white">每月 Top {topN} 活跃话题</h3>
        <span className="text-xs text-gray-500">点击柱子跳转到对应月份</span>
      </div>
      <div className="p-2 md:p-4">
        <ReactECharts 
          option={option} 
          style={{ height: '320px', width: '100%' }}
          onEvents={{ 'click': handleChartClick }}
        />
      </div>
    </div>
  );
};

export default MonthlyTopTopicsBarChart;
