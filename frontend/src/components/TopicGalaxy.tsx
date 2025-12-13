import React, { useMemo } from 'react';
import ReactECharts from 'echarts-for-react';
import type { Topic } from '../types/data';
import { useNavigate } from 'react-router-dom';

interface TopicGalaxyProps {
  topics: Topic[];
}

const TopicGalaxy: React.FC<TopicGalaxyProps> = ({ topics }) => {
  const navigate = useNavigate();

  const option = useMemo(() => {
    // Filter tiny topics
    const validTopics = topics.filter(t => t.message_count > 5);

    const data = validTopics.map(t => {
      const date = new Date(t.start_ts);
      return {
        name: t.title,
        value: [
          date.getTime(), // X: Time
          Math.random() * 100, // Y: Random for cloud effect
          t.message_count, // Size dimension
          t.summary, // Tooltip
          t.topic_id // For click
        ],
        itemStyle: {
          color: `hsl(${date.getMonth() * 30}, 70%, 60%)`, // Color by month
          shadowBlur: 10,
          shadowColor: `hsl(${date.getMonth() * 30}, 70%, 60%)`
        }
      };
    });

    return {
      backgroundColor: 'transparent',
      tooltip: {
        trigger: 'item',
        backgroundColor: 'rgba(10,10,10,0.9)',
        borderColor: '#333',
        textStyle: { color: '#fff' },
        padding: 15,
        formatter: (params: any) => {
          const raw = params.data;
          return `
            <div style="font-weight:bold; font-size:16px; margin-bottom:5px; color:#fff">${raw.name}</div>
            <div style="font-size:12px; color:#aaa; margin-bottom:10px">${new Date(raw.value[0]).toLocaleDateString()}</div>
            <div style="max-width:250px; white-space:normal; font-size:13px; line-height:1.4">${raw.value[3]}</div>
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
          animationDelay: (idx: number) => idx * 5,
          itemStyle: {
            opacity: 0.8
          },
          emphasis: {
            focus: 'self',
            scale: true,
            itemStyle: { opacity: 1, borderColor: '#fff', borderWidth: 2 }
          }
        }
      ]
    };
  }, [topics]);

  const onChartClick = (_params: any) => {
    // Navigate to timeline with topic ID param (future work: scroll to topic)
    // navigate(`/timeline?topic=${params.data.value[4]}`);
    navigate('/timeline');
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

