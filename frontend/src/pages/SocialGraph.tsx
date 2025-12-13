import React, { useEffect, useMemo } from 'react';
import ReactECharts from 'echarts-for-react';
import { useData } from '../contexts/DataContext';
import { Link } from 'react-router-dom';

const SocialGraph: React.FC = () => {
  const { loadGraphData, graphData, isLoading } = useData();

  useEffect(() => {
    loadGraphData();
  }, []);

  const option = useMemo(() => {
    if (!graphData) return {};

    // 1. Calculate node weights (degree)
    const nodeWeights: Record<string, number> = {};
    graphData.nodes.forEach(n => { nodeWeights[n.id] = 0; });
    
    graphData.edges.forEach(edge => {
      const w = edge.value || edge.weight || 1;
      nodeWeights[edge.source] = (nodeWeights[edge.source] || 0) + w;
      nodeWeights[edge.target] = (nodeWeights[edge.target] || 0) + w;
    });

    // 2. Format nodes
    const nodes = graphData.nodes.map(node => {
      const val = nodeWeights[node.id] || 0;
      return {
        id: String(node.id),
        name: node.name || String(node.id),
        value: val, // Tooltip value
        symbolSize: Math.min(60, Math.max(5, Math.log(val + 1) * 8)),
        itemStyle: {
          color: `hsl(${Math.random() * 360}, 70%, 60%)`
        },
        label: {
          show: val > 20 // Only show labels for somewhat important nodes
        }
      };
    });

    // 3. Format edges
    const edges = graphData.edges.map(edge => ({
      source: String(edge.source),
      target: String(edge.target),
      value: edge.value || edge.weight,
      lineStyle: { 
        width: Math.min(5, Math.max(0.5, Math.log((edge.value || edge.weight || 1) + 1))) 
      }
    }));

    return {
      backgroundColor: '#000',
      title: {
        text: '群聊引力场',
        subtext: '基于回复关系构建',
        left: 'center',
        top: 20,
        textStyle: { color: '#fff' },
        subtextStyle: { color: '#888' }
      },
      tooltip: {},
      legend: { show: false },
      series: [
        {
          type: 'graph',
          layout: 'force',
          data: nodes,
          links: edges,
          roam: true,
          label: {
            position: 'right',
            formatter: '{b}',
            color: '#eee'
          },
          lineStyle: {
            color: 'source',
            curveness: 0.3,
            opacity: 0.3
          },
          force: {
            repulsion: 200,
            edgeLength: [30, 150],
            gravity: 0.1,
            layoutAnimation: true
          },
          emphasis: {
            focus: 'adjacency',
            label: { show: true },
            lineStyle: {
              width: 3,
              opacity: 1
            }
          }
        }
      ]
    };
  }, [graphData]);

  if (isLoading && !graphData) return <div className="min-h-screen bg-black flex items-center justify-center text-cyan-400">Loading Neural Network...</div>;

  return (
    <div className="min-h-screen bg-black relative">
       {/* Navbar Overlay */}
       <div className="absolute top-0 left-0 w-full z-10 p-4 flex justify-between pointer-events-none">
          <Link to="/" className="text-white font-bold pointer-events-auto px-4 py-2 bg-black/50 rounded-full backdrop-blur hover:bg-white/10 transition-colors">← 返回</Link>
          <div className="text-gray-500 text-sm px-4 py-2 bg-black/50 rounded-full backdrop-blur">
             Nodes: {graphData?.nodes.length || 0} | Edges: {graphData?.edges.length || 0}
          </div>
       </div>
       
       <ReactECharts 
         option={option} 
         style={{ height: '100vh', width: '100%' }}
       />
    </div>
  );
};

export default SocialGraph;
