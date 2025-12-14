import React, { useEffect, useMemo, useState } from 'react';
import ReactECharts from 'echarts-for-react';
import { useData } from '../contexts/DataContext';
import { Link } from 'react-router-dom';

const SocialGraph: React.FC = () => {
  const { loadGraphData, graphData, isLoading, socialCentrality, loadSocialCentrality, users } = useData();
  const [showStats, setShowStats] = useState(false);

  useEffect(() => {
    loadGraphData();
    loadSocialCentrality();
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

    // 2. Format nodes with centrality-based coloring
    const nodes = graphData.nodes.map(node => {
      const val = nodeWeights[node.id] || 0;
      const centrality = socialCentrality?.[node.id];
      const pagerank = centrality?.pagerank || 0;
      
      // Color based on PageRank: high = yellow/bright, low = dark blue
      const hue = 60 - pagerank * 60; // 60 (yellow) to 0 (red) for high values
      const lightness = 50 + pagerank * 20; // Brighter for higher PageRank
      
      return {
        id: String(node.id),
        name: node.name || String(node.id),
        value: val,
        centrality: centrality,
        symbolSize: Math.min(60, Math.max(5, Math.log(val + 1) * 8)),
        itemStyle: {
          color: `hsl(${Math.max(0, hue)}, 70%, ${lightness}%)`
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
        subtext: '基于回复关系构建 · 颜色越亮影响力越大',
        left: 'center',
        top: 20,
        textStyle: { color: '#fff' },
        subtextStyle: { color: '#888' }
      },
      tooltip: {
        formatter: (params: any) => {
          if (params.dataType === 'node') {
            const node = params.data;
            const centrality = node.centrality;
            if (centrality) {
              return `
                <div style="padding: 8px;">
                  <div style="font-weight: bold; margin-bottom: 4px;">${node.name}</div>
                  <div style="font-size: 12px; color: #999;">连接数: ${centrality.degree}</div>
                  <div style="font-size: 12px; color: #999;">影响力: ${centrality.pagerank.toFixed(3)}</div>
                  <div style="font-size: 12px; color: #999;">桥梁分数: ${centrality.betweenness_centrality.toFixed(3)}</div>
                </div>
              `;
            }
            return node.name;
          }
          return '';
        }
      },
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

  // Top stats for display
  const topStats = useMemo(() => {
    if (!socialCentrality || !users) return null;
    
    const centralities = Object.values(socialCentrality);
    const sortedByPageRank = [...centralities].sort((a, b) => b.pagerank - a.pagerank);
    const sortedByBetweenness = [...centralities].sort((a, b) => b.betweenness_centrality - a.betweenness_centrality);
    const sortedByDegree = [...centralities].sort((a, b) => b.degree - a.degree);
    
    return {
      topInfluential: sortedByPageRank.slice(0, 5).map(c => ({
        ...c,
        nickname: users[c.user_id]?.nickname || String(c.user_id)
      })),
      topBridge: sortedByBetweenness.slice(0, 5).map(c => ({
        ...c,
        nickname: users[c.user_id]?.nickname || String(c.user_id)
      })),
      topConnected: sortedByDegree.slice(0, 5).map(c => ({
        ...c,
        nickname: users[c.user_id]?.nickname || String(c.user_id)
      })),
    };
  }, [socialCentrality, users]);

  return (
    <div className="min-h-screen bg-black relative">
       {/* Navbar Overlay */}
       <div className="absolute top-0 left-0 w-full z-10 p-4 flex justify-between pointer-events-none">
          <Link to="/" className="text-white font-bold pointer-events-auto px-4 py-2 bg-black/50 rounded-full backdrop-blur hover:bg-white/10 transition-colors">← 返回</Link>
          <div className="flex gap-2 pointer-events-auto">
            <button
              onClick={() => setShowStats(!showStats)}
              className="text-white text-sm px-4 py-2 bg-black/50 rounded-full backdrop-blur hover:bg-white/10 transition-colors"
            >
              {showStats ? '隐藏' : '显示'} 排行榜
            </button>
            <div className="text-gray-500 text-sm px-4 py-2 bg-black/50 rounded-full backdrop-blur">
               节点: {graphData?.nodes.length || 0} | 边: {graphData?.edges.length || 0}
            </div>
          </div>
       </div>

       {/* Stats Panel */}
       {showStats && topStats && (
         <div className="absolute top-20 right-4 w-80 bg-black/90 backdrop-blur-lg border border-white/10 rounded-xl p-4 z-10 max-h-[80vh] overflow-y-auto">
           <h3 className="text-lg font-bold text-cyan-400 mb-4">📊 网络排行榜</h3>
           
           <div className="space-y-4">
             {/* Most Influential */}
             <div>
               <h4 className="text-sm font-bold text-gray-400 mb-2 uppercase tracking-wider">👑 最具影响力</h4>
               <div className="space-y-1">
                 {topStats.topInfluential.map((u, idx) => (
                   <div key={u.user_id} className="text-xs flex items-center justify-between bg-white/5 p-2 rounded">
                     <span className="text-gray-300">#{idx + 1} {u.nickname}</span>
                     <span className="text-yellow-400 font-mono">{u.pagerank.toFixed(3)}</span>
                   </div>
                 ))}
               </div>
             </div>
             
             {/* Best Bridge */}
             <div>
               <h4 className="text-sm font-bold text-gray-400 mb-2 uppercase tracking-wider">🌉 最佳桥梁</h4>
               <div className="space-y-1">
                 {topStats.topBridge.map((u, idx) => (
                   <div key={u.user_id} className="text-xs flex items-center justify-between bg-white/5 p-2 rounded">
                     <span className="text-gray-300">#{idx + 1} {u.nickname}</span>
                     <span className="text-purple-400 font-mono">{u.betweenness_centrality.toFixed(3)}</span>
                   </div>
                 ))}
               </div>
             </div>
             
             {/* Most Connected */}
             <div>
               <h4 className="text-sm font-bold text-gray-400 mb-2 uppercase tracking-wider">🔗 连接之王</h4>
               <div className="space-y-1">
                 {topStats.topConnected.map((u, idx) => (
                   <div key={u.user_id} className="text-xs flex items-center justify-between bg-white/5 p-2 rounded">
                     <span className="text-gray-300">#{idx + 1} {u.nickname}</span>
                     <span className="text-cyan-400 font-mono">{u.degree}</span>
                   </div>
                 ))}
               </div>
             </div>
           </div>
         </div>
       )}
       
       <ReactECharts 
         option={option} 
         style={{ height: '100vh', width: '100%' }}
       />
    </div>
  );
};

export default SocialGraph;
