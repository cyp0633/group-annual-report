import React, { useMemo } from 'react';
import ReactECharts from 'echarts-for-react';
import type { GalaxySegment } from '../types/data';
import { useNavigate } from 'react-router-dom';

interface TopicGalaxyProps {
  segments: GalaxySegment[];
}

const TopicGalaxy: React.FC<TopicGalaxyProps> = ({ segments }) => {
  const navigate = useNavigate();

  const isTouchDevice = useMemo(
    () => typeof window !== 'undefined' && (('ontouchstart' in window) || (navigator?.maxTouchPoints ?? 0) > 0),
    []
  );

  const hashToUnit = (key: string) => {
    let h = 0;
    for (let i = 0; i < key.length; i += 1) {
      h = (h * 31 + key.charCodeAt(i)) >>> 0;
    }
    return (h % 10000) / 10000; // [0,1)
  };

  const option = useMemo(() => {
    const validSegments = segments.filter(s => (s?.message_count ?? 0) > 0);

    const data = validSegments.map(s => {
      const date = new Date(s.ts);
      const y = hashToUnit(`${s.topic_id}-${s.ts}`) * 100;
      return {
        name: s.title,
        value: [
          date.getTime(), // X: Time
          y, // Y: deterministic pseudo-random for cloud effect
          s.message_count, // Size dimension
          s.summary, // Tooltip
          s.topic_id // For click
        ],
        itemStyle: {
          color: `hsl(${date.getMonth() * 30}, 70%, 60%)`, // Color by month
          shadowBlur: 4,
          shadowColor: `hsl(${date.getMonth() * 30}, 70%, 60%)`
        }
      };
    });

    return {
      backgroundColor: 'transparent',
      tooltip: isTouchDevice
        ? { show: false }
        : {
            trigger: 'item',
            backgroundColor: 'rgba(10,10,10,0.9)',
            borderColor: '#333',
            textStyle: { color: '#fff' },
            padding: 15,
            formatter: (params: any) => {
              const raw = params.data;
              return `
                <div style="font-weight:bold; font-size:16px; margin-bottom:5px; color:#fff">${raw.name || '未命名话题'}</div>
                <div style="font-size:12px; color:#aaa; margin-bottom:10px">${new Date(raw.value[0]).toLocaleDateString()}</div>
                <div style="max-width:250px; white-space:normal; font-size:13px; line-height:1.4">${raw.value[3] || ''}</div>
              `;
            }
          },
      grid: {
        top: 20,
        bottom: 20,
        left: 20,
        right: 20,
        containLabel: false
      },
      xAxis: {
        type: 'time',
        splitLine: { show: false },
        axisLabel: { show: false },
        axisLine: { show: false }
      },
      yAxis: {
        type: 'value',
        show: false,
        splitLine: { show: false },
        min: 0,
        max: 100
      },
      series: [
        {
          type: 'scatter',
          symbolSize: (val: any[]) => Math.max(5, Math.log(val[2] + 1) * 8), // Log scale size
          data: data,
            progressive: 300,
            progressiveThreshold: 3000,
          animationDelay: (idx: number) => idx * 5,
          itemStyle: {
            opacity: 0.8
          },
            emphasis: isTouchDevice
              ? { disabled: true }
              : {
                  focus: 'self',
                  scale: true,
                  itemStyle: { opacity: 1, borderColor: '#fff', borderWidth: 2 }
                }
        }
      ]
    };
  }, [segments, isTouchDevice]);

  const onChartClick = (params: any) => {
    // Navigate to timeline with topic ID to scroll to that topic
    const topicId = params.data.value[4];
    navigate(`/timeline?topic_id=${topicId}`);
  };

  return (
    <ReactECharts 
      option={option} 
      style={{ height: '100%', width: '100%' }} 
      onEvents={{ 'click': onChartClick }}
    />
  );
};

export default TopicGalaxy;

