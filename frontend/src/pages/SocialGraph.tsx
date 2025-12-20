import React, { useEffect, useMemo, useState, useRef } from 'react';
import ReactECharts from 'echarts-for-react';
import { useData } from '../contexts/DataContext';
import { Link } from 'react-router-dom';
import UserAvatar from '../components/ui/UserAvatar';

const SocialGraph: React.FC = () => {
  const { loadGraphData, graphData, isLoading, socialCentrality, loadSocialCentrality, users } = useData();
  const [showStats, setShowStats] = useState(false);
  const [showHelp, setShowHelp] = useState(false);
  const [filterMinWeight, setFilterMinWeight] = useState(1);
  const [layoutMode, setLayoutMode] = useState<'force' | 'circular'>('circular');
  const [selectedNode, setSelectedNode] = useState<string | null>(null);
  const [showMobileNotice, setShowMobileNotice] = useState(true);
  const chartRef = useRef<any>(null);
  const [isMobile, setIsMobile] = useState(false);

  // Detect mobile devices
  useEffect(() => {
    const checkMobile = () => {
      setIsMobile(window.innerWidth < 768);
    };
    checkMobile();
    window.addEventListener('resize', checkMobile);
    return () => window.removeEventListener('resize', checkMobile);
  }, []);

  useEffect(() => {
    loadGraphData();
    loadSocialCentrality();
  }, []);

  // Calculate stats for all nodes
  const nodeStats = useMemo(() => {
    if (!graphData || !socialCentrality) return null;

    const nodeWeights: Record<string, number> = {};
    graphData.nodes.forEach(n => { nodeWeights[n.id] = 0; });
    
    graphData.edges.forEach(edge => {
      const w = edge.value || edge.weight || 1;
      nodeWeights[edge.source] = (nodeWeights[edge.source] || 0) + w;
      nodeWeights[edge.target] = (nodeWeights[edge.target] || 0) + w;
    });

    const allPageranks = Object.values(socialCentrality).map(c => c.pagerank);
    const maxPagerank = Math.max(...allPageranks);
    const minPagerank = Math.min(...allPageranks);

    return { nodeWeights, maxPagerank, minPagerank };
  }, [graphData, socialCentrality]);

  const option = useMemo(() => {
    if (!graphData || !nodeStats) return {};

    const { nodeWeights, maxPagerank, minPagerank } = nodeStats;

    // Filter edges by minimum weight
    const filteredEdges = graphData.edges.filter(e => 
      (e.value || e.weight || 1) >= filterMinWeight
    );

    // Get nodes that have at least one edge
    const activeNodeIds = new Set<number>();
    filteredEdges.forEach(edge => {
      activeNodeIds.add(Number(edge.source));
      activeNodeIds.add(Number(edge.target));
    });

    // Get adjacent nodes and edges for selected node
    const adjacentNodeIds = new Set<string>();
    const adjacentEdgeKeys = new Set<string>();
    if (selectedNode) {
      adjacentNodeIds.add(selectedNode);
      filteredEdges.forEach(edge => {
        const sourceId = String(edge.source);
        const targetId = String(edge.target);
        if (sourceId === selectedNode || targetId === selectedNode) {
          adjacentNodeIds.add(sourceId);
          adjacentNodeIds.add(targetId);
          adjacentEdgeKeys.add(`${sourceId}-${targetId}`);
        }
      });
    }

    // Format nodes with improved coloring and sizing
    const nodes = graphData.nodes
      .filter(node => activeNodeIds.has(Number(node.id)))
      .map(node => {
        const val = nodeWeights[node.id] || 0;
        const centrality = socialCentrality?.[node.id];
        const pagerank = centrality?.pagerank || 0;
        
        // Normalize PageRank to 0-1 range for better color distribution
        const normalizedPagerank = maxPagerank > minPagerank 
          ? (pagerank - minPagerank) / (maxPagerank - minPagerank)
          : 0;
        
        // Color scheme: Blue (low influence) -> Cyan -> Yellow -> Orange (high influence)
        let color: string;
        if (normalizedPagerank < 0.25) {
          const t = normalizedPagerank / 0.25;
          color = `rgb(${30 + t * 30}, ${50 + t * 100}, ${100 + t * 100})`;
        } else if (normalizedPagerank < 0.5) {
          const t = (normalizedPagerank - 0.25) / 0.25;
          color = `rgb(${60 + t * 140}, ${150 + t * 50}, ${200 - t * 50})`;
        } else if (normalizedPagerank < 0.75) {
          const t = (normalizedPagerank - 0.5) / 0.25;
          color = `rgb(${200 + t * 55}, ${200 - t * 50}, ${150 - t * 100})`;
        } else {
          const t = (normalizedPagerank - 0.75) / 0.25;
          color = `rgb(${255}, ${150 - t * 70}, ${50 - t * 50})`;
        }
        
        const avatarUrl = `https://q1.qlogo.cn/g?b=qq&nk=${node.id}&s=100`;

        const nodeId = String(node.id);
        const isAdjacent = !selectedNode || adjacentNodeIds.has(nodeId);
        const isSelected = selectedNode === nodeId;
        
        return {
          id: nodeId,
          name: node.name || String(node.id),
          value: val,
          centrality: centrality,
          symbol: `image://${avatarUrl}`,
          symbolSize: Math.min(60, Math.max(20, Math.sqrt(val) * 3 + normalizedPagerank * 25)),
          itemStyle: {
            color: color,
            borderColor: color,
            borderWidth: isSelected ? 4 : 2,
            shadowBlur: isSelected ? 20 : 5,
            shadowColor: color,
            opacity: isAdjacent ? 1 : 0.15
          },
          tooltip: { show: isAdjacent },
          emphasis: { disabled: !isAdjacent },
          label: {
            show: normalizedPagerank > 0.6 || val > 30,
            fontSize: 10 + normalizedPagerank * 6,
            color: '#eee',
            textBorderColor: '#000',
            textBorderWidth: 2,
            opacity: isAdjacent ? 1 : 0.3
          }
        };
      });

    // Format edges with better visibility
    const edges = filteredEdges.map(edge => {
      const weight = edge.value || edge.weight || 1;
      const sourceId = String(edge.source);
      const targetId = String(edge.target);
      const edgeKey = `${sourceId}-${targetId}`;
      const isAdjacent = !selectedNode || adjacentEdgeKeys.has(edgeKey);
      
      return {
        source: sourceId,
        target: targetId,
        value: weight,
        tooltip: { show: isAdjacent },
        emphasis: { disabled: !isAdjacent },
        lineStyle: { 
          width: Math.min(4, Math.max(0.3, Math.log(weight + 1) * 0.8)),
          opacity: isAdjacent 
            ? Math.min(0.8, 0.2 + Math.log(weight) * 0.2)
            : 0.05
        }
      };
    });

    return {
      backgroundColor: '#0a0a0a',
      title: {
        text: '群聊引力场',
        subtext: '基于回复关系构建 · 节点大小代表连接数 · 颜色表示影响力',
        left: 'center',
        top: 20,
        textStyle: { 
          color: '#fff',
          fontSize: 24,
          fontWeight: 'bold'
        },
        subtextStyle: { 
          color: '#888',
          fontSize: 13
        }
      },
      tooltip: {
        trigger: 'item',
        backgroundColor: 'rgba(0,0,0,0.9)',
        borderColor: '#333',
        textStyle: { color: '#fff' },
        formatter: (params: any) => {
          if (params.dataType === 'node') {
            const node = params.data;
            const centrality = node.centrality;
            const avatarUrl = `https://q1.qlogo.cn/g?b=qq&nk=${node.id}&s=100`;
            
            if (centrality) {
              const influence = centrality.pagerank > 0.01 ? '⭐'.repeat(Math.min(5, Math.ceil(centrality.pagerank * 200))) : '☆';
              return `
                <div style="padding: 12px; min-width: 200px;">
                  <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 8px;">
                    <img src="${avatarUrl}" style="width: 40px; height: 40px; border-radius: 50%; object-fit: cover; border: 2px solid #4FC3F7;" onerror="this.style.display='none'"/>
                    <div style="font-weight: bold; font-size: 14px; color: #4FC3F7;">${node.name}</div>
                  </div>
                  <div style="border-top: 1px solid #333; padding-top: 8px; margin-top: 4px;">
                    <div style="margin: 4px 0;"><span style="color: #888;">互动权重:</span> <span style="color: #4FC3F7; font-weight: bold;">${centrality.degree.toLocaleString()}</span></div>
                    <div style="margin: 4px 0;"><span style="color: #888;">影响力:</span> ${influence} <span style="color: #FFB74D; font-weight: bold;">${centrality.pagerank.toFixed(4)}</span></div>
                    <div style="margin: 4px 0;"><span style="color: #888;">桥梁分数:</span> <span style="color: #BA68C8; font-weight: bold;">${centrality.betweenness_centrality.toFixed(4)}</span></div>
                  </div>
                  <div style="margin-top: 8px; padding-top: 8px; border-top: 1px solid #333; font-size: 11px; color: #666;">
                    💡 点击节点高亮其关系网络
                  </div>
                </div>
              `;
            }
            return node.name;
          } else if (params.dataType === 'edge') {
            const edge = params.data;
            return `
              <div style="padding: 8px;">
                <div style="font-size: 12px; color: #888;">互动强度</div>
                <div style="font-size: 16px; font-weight: bold; color: #4FC3F7;">${edge.value}</div>
              </div>
            `;
          }
          return '';
        }
      },
      legend: { show: false },
      series: [
        {
          type: 'graph',
          layout: layoutMode,
          data: nodes,
          links: edges,
          roam: true,
          draggable: true,
          label: {
            position: 'right',
            formatter: '{b}',
            color: '#eee',
            fontWeight: 'bold'
          },
          lineStyle: {
            color: 'source',
            curveness: layoutMode === 'force' ? 0.2 : 0,
          },
          force: layoutMode === 'force' ? {
            repulsion: [100, 300],
            edgeLength: [50, 200],
            gravity: 0.05,
            friction: 0.6,
            layoutAnimation: true
          } : undefined,
          circular: layoutMode === 'circular' ? {
            rotateLabel: true
          } : undefined,
          emphasis: {
            focus: 'adjacency',
            scale: 1.2,
            blurScope: 'coordinateSystem',
            label: { 
              show: true,
              fontSize: 14,
              fontWeight: 'bold'
            },
            lineStyle: {
              width: 4,
              opacity: 0.9
            }
          },
          blur: {
            itemStyle: {
              opacity: 0.2
            },
            lineStyle: {
              opacity: 0.05
            }
          },
          select: {
            itemStyle: {
              borderColor: '#fff',
              borderWidth: 3
            }
          }
        }
      ],
      animationDuration: 1000,
      animationEasingUpdate: 'quinticInOut'
    };
  }, [graphData, nodeStats, filterMinWeight, layoutMode, selectedNode]);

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

  // Handle node click
  const onChartClick = (params: any) => {
    if (params.dataType === 'node') {
      const clickedNodeId = params.data.id;
      if (clickedNodeId === selectedNode) {
        // Deselect - restore normal view
        setSelectedNode(null);
      } else {
        // Select new node
        setSelectedNode(clickedNodeId);
      }
    }
  };



  return (
    <div className="min-h-screen bg-linear-to-brom-slate-950 via-slate-900 to-black relative overflow-hidden">
       {/* Animated background */}
       <div className="absolute inset-0 opacity-20">
         <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_center,var(--tw-gradient-stops))] from-cyan-900/20 via-transparent to-transparent"></div>
       </div>

       {/* Mobile Notice */}
       {isMobile && showMobileNotice && (
         <div className="absolute top-16 left-1/2 -translate-x-1/2 w-[90vw] max-w-sm bg-linear-to-r from-orange-600/95 to-red-600/95 backdrop-blur-xl border border-orange-400/30 rounded-2xl p-4 z-30 shadow-2xl">
           <div className="flex items-start gap-3">
             <span className="text-3xl shrink-0">📱</span>
             <div className="flex-1">
               <h4 className="font-bold text-white mb-2">移动设备提示</h4>
               <p className="text-sm text-white/90 leading-relaxed mb-3">
                 此页面在大屏幕设备上体验更佳。移动端可用双指缩放和拖动操作。
               </p>
               <button
                 onClick={() => setShowMobileNotice(false)}
                 className="text-xs px-3 py-1.5 bg-white/20 rounded-full hover:bg-white/30 transition-colors text-white font-semibold"
               >
                 知道了
               </button>
             </div>
             <button
               onClick={() => setShowMobileNotice(false)}
               className="text-white/70 hover:text-white transition-colors text-xl leading-none"
             >
               ×
             </button>
           </div>
         </div>
       )}

       {/* Navbar Overlay */}
       <div className="absolute top-0 left-0 w-full z-20 p-2 md:p-4 flex justify-between items-start pointer-events-none">
          <Link to="/" className="text-white font-bold pointer-events-auto px-3 md:px-5 py-2 md:py-2.5 text-sm md:text-base bg-linear-to-r from-slate-800/80 to-slate-900/80 rounded-full backdrop-blur-xl hover:from-cyan-600/80 hover:to-blue-600/80 transition-all duration-300 shadow-lg border border-white/10">
            ← 返回
          </Link>
          <div className="flex flex-col gap-2 pointer-events-auto max-w-md">
            {/* Control buttons */}
            <div className="flex gap-1 md:gap-2 justify-end flex-wrap">
              {!isMobile && (
                <button
                  onClick={() => setShowHelp(!showHelp)}
                  className="text-white text-xs md:text-sm px-2 md:px-4 py-1.5 md:py-2 bg-linear-to-r from-purple-600/80 to-pink-600/80 rounded-full backdrop-blur-xl hover:from-purple-500/80 hover:to-pink-500/80 transition-all duration-300 shadow-lg border border-white/10"
                >
                  {showHelp ? '📖' : '💡'}
                  <span className="hidden sm:inline ml-1">{showHelp ? '隐藏' : '显示'} 帮助</span>
                </button>
              )}
              <button
                onClick={() => setShowStats(!showStats)}
                className="text-white text-xs md:text-sm px-2 md:px-4 py-1.5 md:py-2 bg-linear-to-r from-cyan-600/80 to-blue-600/80 rounded-full backdrop-blur-xl hover:from-cyan-500/80 hover:to-blue-500/80 transition-all duration-300 shadow-lg border border-white/10"
              >
                {showStats ? '📊' : '📈'}
                <span className="hidden sm:inline ml-1">{showStats ? '隐藏' : '显示'} 排行榜</span>
              </button>
              <button
                onClick={() => setLayoutMode(layoutMode === 'force' ? 'circular' : 'force')}
                className="text-white text-xs md:text-sm px-2 md:px-4 py-1.5 md:py-2 bg-linear-to-r from-orange-600/80 to-red-600/80 rounded-full backdrop-blur-xl hover:from-orange-500/80 hover:to-red-500/80 transition-all duration-300 shadow-lg border border-white/10"
              >
                {layoutMode === 'force' ? '🔄' : '⚡'}
                <span className="hidden sm:inline ml-1">{layoutMode === 'force' ? '圆形' : '力导向'}</span>
              </button>
            </div>
            {/* Stats display */}
            <div className="flex gap-1 md:gap-2 justify-end text-[10px] md:text-xs">
              <div className="text-gray-300 px-2 md:px-4 py-1.5 md:py-2 bg-black/60 rounded-full backdrop-blur-xl border border-white/10 shadow-lg">
                 节点: <span className="font-bold text-cyan-400">{graphData?.nodes.filter(n => nodeStats?.nodeWeights[n.id]).length || 0}</span>
              </div>
              <div className="text-gray-300 px-2 md:px-4 py-1.5 md:py-2 bg-black/60 rounded-full backdrop-blur-xl border border-white/10 shadow-lg">
                 连接: <span className="font-bold text-blue-400">{graphData?.edges.filter(e => (e.value || e.weight || 1) >= filterMinWeight).length || 0}</span>
              </div>
            </div>
          </div>
       </div>

       {/* Help Panel */}
       {showHelp && !isMobile && (
         <div className="absolute top-24 left-4 w-80 bg-linear-to-br from-slate-900/95 to-slate-800/95 backdrop-blur-xl border border-cyan-500/30 rounded-2xl p-6 z-20 shadow-2xl">
           <div className="flex items-center justify-between mb-4">
             <h3 className="text-xl font-bold bg-linear-to-r from-cyan-400 to-blue-400 bg-clip-text text-transparent">
               💡 使用指南
             </h3>
             <button onClick={() => setShowHelp(false)} className="text-gray-400 hover:text-white transition-colors">✕</button>
           </div>
           
           <div className="space-y-4 text-sm text-gray-300">
             <div className="flex items-start gap-3 p-3 bg-white/5 rounded-lg">
               <span className="text-2xl">🎨</span>
               <div>
                 <div className="font-semibold text-white mb-1">节点颜色</div>
                 <div className="text-xs leading-relaxed">
                   <span className="inline-block w-3 h-3 rounded-full bg-blue-500 mr-1"></span>蓝色 = 影响力低<br/>
                   <span className="inline-block w-3 h-3 rounded-full bg-cyan-400 mr-1"></span>青色 = 影响力中等<br/>
                   <span className="inline-block w-3 h-3 rounded-full bg-yellow-400 mr-1"></span>黄色 = 影响力高<br/>
                   <span className="inline-block w-3 h-3 rounded-full bg-orange-500 mr-1"></span>橙色 = 超高影响力
                 </div>
               </div>
             </div>

             <div className="flex items-start gap-3 p-3 bg-white/5 rounded-lg">
               <span className="text-2xl">📏</span>
               <div>
                 <div className="font-semibold text-white mb-1">节点大小</div>
                 <div className="text-xs">节点越大，说明该成员的互动连接越多</div>
               </div>
             </div>

             <div className="flex items-start gap-3 p-3 bg-white/5 rounded-lg">
               <span className="text-2xl">🖱️</span>
               <div>
                 <div className="font-semibold text-white mb-1">交互操作</div>
                 <div className="text-xs leading-relaxed">
                   • 拖动画布 = 移动视图<br/>
                   • 滚轮 = 缩放<br/>
                   • 悬停节点 = 查看详情<br/>
                   • 点击节点 = 高亮关系网
                 </div>
               </div>
             </div>

             <div className="flex items-start gap-3 p-3 bg-white/5 rounded-lg">
               <span className="text-2xl">🔧</span>
               <div>
                 <div className="font-semibold text-white mb-1">过滤选项</div>
                 <div className="text-xs">调整下方滑块可过滤弱连接，使图表更清晰</div>
               </div>
             </div>
           </div>
         </div>
       )}

       {/* Filter Control */}
       <div className="absolute bottom-4 md:bottom-8 left-1/2 -translate-x-1/2 w-[90vw] md:w-96 bg-linear-to-r from-slate-900/95 to-slate-800/95 backdrop-blur-xl border border-white/20 rounded-2xl p-3 md:p-5 z-20 shadow-2xl">
         <div className="flex items-center justify-between mb-2 md:mb-3">
           <span className="text-xs md:text-sm font-semibold text-gray-300">连接强度过滤</span>
           <span className="text-base md:text-lg font-bold text-cyan-400">≥ {filterMinWeight}</span>
         </div>
         <input
           type="range"
           min="1"
           max="20"
           value={filterMinWeight}
           onChange={(e) => setFilterMinWeight(Number(e.target.value))}
           className="w-full h-2 bg-linear-to-r from-blue-900 to-cyan-600 rounded-lg appearance-none cursor-pointer slider"
           style={{
             background: `linear-gradient(to right, #0ea5e9 0%, #06b6d4 ${((filterMinWeight - 1) / 19) * 100}%, #1e293b ${((filterMinWeight - 1) / 19) * 100}%, #1e293b 100%)`
           }}
         />
         <div className="flex justify-between mt-2 text-xs text-gray-500">
           <span>显示全部</span>
           <span>仅强连接</span>
         </div>
       </div>

       {/* Stats Panel */}
       {showStats && topStats && (
         <div className="absolute top-16 md:top-24 right-2 md:right-4 w-[90vw] max-w-sm md:w-96 bg-linear-to-br from-slate-900/95 to-slate-800/95 backdrop-blur-xl border border-cyan-500/30 rounded-2xl p-4 md:p-6 z-20 max-h-[70vh] md:max-h-[80vh] overflow-y-auto shadow-2xl custom-scrollbar">
           <div className="flex items-center justify-between mb-5">
             <h3 className="text-xl font-bold bg-linear-to-r from-cyan-400 to-blue-400 bg-clip-text text-transparent">
               📊 网络排行榜
             </h3>
             <button onClick={() => setShowStats(false)} className="text-gray-400 hover:text-white transition-colors">✕</button>
           </div>
           
           <div className="space-y-5">
             {/* Most Influential */}
             <div className="bg-linear-to-br from-yellow-900/20 to-orange-900/20 rounded-xl p-4 border border-yellow-500/20">
               <div className="flex items-center gap-2 mb-3">
                 <span className="text-2xl">👑</span>
                 <h4 className="text-sm font-bold text-yellow-400 uppercase tracking-wider">最具影响力</h4>
               </div>
               <div className="text-xs text-gray-400 mb-3 leading-relaxed">
                 基于 PageRank 算法计算，综合考虑连接数量与质量
               </div>
               <div className="space-y-2">
                 {topStats.topInfluential.map((u, idx) => (
                   <div 
                     key={u.user_id} 
                     className="flex items-center justify-between bg-black/30 p-3 rounded-lg hover:bg-black/50 transition-all cursor-pointer group"
                     onClick={() => setSelectedNode(String(u.user_id))}
                   >
                     <div className="flex items-center gap-2 flex-1 min-w-0">
                       <span className="text-yellow-400 font-bold text-sm shrink-0">#{idx + 1}</span>
                       <UserAvatar userId={u.user_id} nickname={u.nickname} className="w-6 h-6 text-[10px]" />
                       <span className="text-gray-200 text-sm truncate group-hover:text-white transition-colors">
                         {u.nickname}
                       </span>
                     </div>
                     <div className="flex items-center gap-2 shrink-0">
                       <span className="text-yellow-400 font-mono text-xs font-bold">{u.pagerank.toFixed(4)}</span>
                       <span className="text-yellow-400">{'⭐'.repeat(Math.min(3, idx === 0 ? 3 : idx === 1 ? 2 : 1))}</span>
                     </div>
                   </div>
                 ))}
               </div>
             </div>
             
             {/* Best Bridge */}
             <div className="bg-linear-to-br from-purple-900/20 to-pink-900/20 rounded-xl p-4 border border-purple-500/20">
               <div className="flex items-center gap-2 mb-3">
                 <span className="text-2xl">🌉</span>
                 <h4 className="text-sm font-bold text-purple-400 uppercase tracking-wider">最佳桥梁</h4>
               </div>
               <div className="text-xs text-gray-400 mb-3 leading-relaxed">
                 连接不同圈子的关键人物，促进信息跨群体传播
               </div>
               <div className="space-y-2">
                 {topStats.topBridge.map((u, idx) => (
                   <div 
                     key={u.user_id} 
                     className="flex items-center justify-between bg-black/30 p-3 rounded-lg hover:bg-black/50 transition-all cursor-pointer group"
                     onClick={() => setSelectedNode(String(u.user_id))}
                   >
                     <div className="flex items-center gap-2 flex-1 min-w-0">
                       <span className="text-purple-400 font-bold text-sm shrink-0">#{idx + 1}</span>
                       <UserAvatar userId={u.user_id} nickname={u.nickname} className="w-6 h-6 text-[10px]" />
                       <span className="text-gray-200 text-sm truncate group-hover:text-white transition-colors">
                         {u.nickname}
                       </span>
                     </div>
                     <span className="text-purple-400 font-mono text-xs font-bold shrink-0">{u.betweenness_centrality.toFixed(4)}</span>
                   </div>
                 ))}
               </div>
             </div>
             
             {/* Most Active Interactions */}
             <div className="bg-linear-to-br from-cyan-900/20 to-blue-900/20 rounded-xl p-4 border border-cyan-500/20">
               <div className="flex items-center gap-2 mb-3">
                 <span className="text-2xl">💬</span>
                 <h4 className="text-sm font-bold text-cyan-400 uppercase tracking-wider">互动之王</h4>
               </div>
               <div className="text-xs text-gray-400 mb-3 leading-relaxed">
                 互动消息总量最多的活跃成员
               </div>
               <div className="space-y-2">
                 {topStats.topConnected.map((u, idx) => (
                   <div 
                     key={u.user_id} 
                     className="flex items-center justify-between bg-black/30 p-3 rounded-lg hover:bg-black/50 transition-all cursor-pointer group"
                     onClick={() => setSelectedNode(String(u.user_id))}
                   >
                     <div className="flex items-center gap-2 flex-1 min-w-0">
                       <span className="text-cyan-400 font-bold text-sm shrink-0">#{idx + 1}</span>
                       <UserAvatar userId={u.user_id} nickname={u.nickname} className="w-6 h-6 text-[10px]" />
                       <span className="text-gray-200 text-sm truncate group-hover:text-white transition-colors">
                         {u.nickname}
                       </span>
                     </div>
                     <div className="flex items-center gap-2 shrink-0">
                       <span className="text-cyan-400 font-mono text-sm font-bold">{u.degree.toLocaleString()}</span>
                       <span className="text-gray-500 text-xs">条</span>
                     </div>
                   </div>
                 ))}
               </div>
             </div>
           </div>
         </div>
       )}
       
       <ReactECharts 
         ref={chartRef}
         option={option} 
         style={{ height: '100vh', width: '100%' }}
         onEvents={{ click: onChartClick }}
         opts={{ renderer: 'canvas' }}
       />

       {/* Custom CSS for scrollbar */}
       <style>{`
         .custom-scrollbar::-webkit-scrollbar {
           width: 8px;
         }
         .custom-scrollbar::-webkit-scrollbar-track {
           background: rgba(0, 0, 0, 0.2);
           border-radius: 10px;
         }
         .custom-scrollbar::-webkit-scrollbar-thumb {
           background: rgba(6, 182, 212, 0.5);
           border-radius: 10px;
         }
         .custom-scrollbar::-webkit-scrollbar-thumb:hover {
           background: rgba(6, 182, 212, 0.8);
         }
         .slider::-webkit-slider-thumb {
           appearance: none;
           width: 20px;
           height: 20px;
           background: linear-gradient(135deg, #06b6d4, #0ea5e9);
           border-radius: 50%;
           cursor: pointer;
           box-shadow: 0 0 10px rgba(6, 182, 212, 0.8);
           transition: all 0.3s;
         }
         .slider::-webkit-slider-thumb:hover {
           transform: scale(1.2);
           box-shadow: 0 0 20px rgba(6, 182, 212, 1);
         }
       `}</style>
    </div>
  );
};

export default SocialGraph;
