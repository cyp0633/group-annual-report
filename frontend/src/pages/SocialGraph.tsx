import React, { useEffect, useMemo, useState, useRef } from 'react';
import ReactECharts from 'echarts-for-react';
import { useData } from '../contexts/DataContext';
import SiteNav from '../components/ui/SiteNav';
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
      backgroundColor: 'transparent',
      tooltip: {
        trigger: 'item',
        backgroundColor: 'rgba(0,0,0,0.85)',
        borderColor: 'rgba(255,255,255,0.1)',
        borderRadius: 12,
        padding: 0,
        extraCssText: 'backdrop-filter: blur(12px);',
        textStyle: { color: '#fff' },
        formatter: (params: any) => {
          if (params.dataType === 'node') {
            const node = params.data;
            const centrality = node.centrality;
            const avatarUrl = `https://q1.qlogo.cn/g?b=qq&nk=${node.id}&s=100`;
            
            if (centrality) {
              return `
                <div style="padding: 12px; min-width: 200px;">
                  <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 8px;">
                    <img src="${avatarUrl}" style="width: 40px; height: 40px; border-radius: 50%; object-fit: cover; border: 1px solid rgba(255,255,255,0.2);" onerror="this.style.display='none'"/>
                    <div style="font-weight: bold; font-size: 14px; color: #fff;">${node.name}</div>
                  </div>
                  <div style="border-top: 1px solid rgba(255,255,255,0.1); padding-top: 8px; margin-top: 4px;">
                    <div style="margin: 4px 0;"><span style="color: #9ca3af;">互动权重</span> <span style="color: #67e8f9; font-weight: bold; font-family: ui-monospace, monospace;">${centrality.degree.toLocaleString()}</span></div>
                    <div style="margin: 4px 0;"><span style="color: #9ca3af;">影响力</span> <span style="color: #fcd34d; font-weight: bold; font-family: ui-monospace, monospace;">${centrality.pagerank.toFixed(4)}</span></div>
                    <div style="margin: 4px 0;"><span style="color: #9ca3af;">桥梁分数</span> <span style="color: #d8b4fe; font-weight: bold; font-family: ui-monospace, monospace;">${centrality.betweenness_centrality.toFixed(4)}</span></div>
                  </div>
                  <div style="margin-top: 8px; padding-top: 8px; border-top: 1px solid rgba(255,255,255,0.1); font-size: 11px; color: #6b7280;">
                    点击节点高亮其关系网络
                  </div>
                </div>
              `;
            }
            return node.name;
          } else if (params.dataType === 'edge') {
            const edge = params.data;
            return `
              <div style="padding: 8px;">
                <div style="font-size: 12px; color: #9ca3af;">互动强度</div>
                <div style="font-size: 16px; font-weight: bold; color: #67e8f9; font-family: ui-monospace, monospace;">${edge.value}</div>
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
          // Keep the graph clear of the header and the filter panel
          top: isMobile ? 170 : 190,
          bottom: isMobile ? 160 : 170,
          left: isMobile ? 40 : 120,
          right: isMobile ? 40 : 120,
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
  }, [graphData, nodeStats, filterMinWeight, layoutMode, selectedNode, isMobile]);


  // Top stats for display
  const topStats = useMemo(() => {
    if (!socialCentrality || !users) return null;

    const centralities = Object.values(socialCentrality);
    const withName = (c: typeof centralities[number]) => ({
      ...c,
      nickname: users[c.user_id]?.nickname || String(c.user_id),
    });

    return {
      topInfluential: [...centralities].sort((a, b) => b.pagerank - a.pagerank).slice(0, 5).map(withName),
      topBridge: [...centralities].sort((a, b) => b.betweenness_centrality - a.betweenness_centrality).slice(0, 5).map(withName),
      topConnected: [...centralities].sort((a, b) => b.degree - a.degree).slice(0, 5).map(withName),
    };
  }, [socialCentrality, users]);

  // Handle node click: clicking the selected node again clears the highlight
  const onChartClick = (params: any) => {
    if (params.dataType === 'node') {
      const clickedNodeId = params.data.id;
      setSelectedNode(clickedNodeId === selectedNode ? null : clickedNodeId);
    }
  };

  if (isLoading && !graphData) {
    return <div className="min-h-screen bg-black text-cyan-400 flex items-center justify-center animate-pulse">Loading Network...</div>;
  }

  const nodeCount = graphData?.nodes.filter(n => nodeStats?.nodeWeights[n.id]).length || 0;
  const edgeCount = graphData?.edges.filter(e => (e.value || e.weight || 1) >= filterMinWeight).length || 0;
  const sliderPct = ((filterMinWeight - 1) / 19) * 100;

  const pill = (active: boolean) => [
    'px-3 md:px-4 py-1.5 md:py-2 rounded-full text-xs md:text-sm border backdrop-blur-sm transition-colors',
    active
      ? 'bg-cyan-400/20 border-cyan-400/40 text-cyan-200'
      : 'bg-white/5 border-white/10 text-gray-400 hover:text-white hover:bg-white/10',
  ].join(' ');

  const rankings = topStats ? [
    {
      key: 'influential',
      icon: '👑',
      title: '最具影响力',
      desc: '基于PageRank算法，综合考虑连接数量与质量',
      titleClass: 'text-yellow-300',
      rows: topStats.topInfluential.map(u => ({ id: u.user_id, nickname: u.nickname, value: u.pagerank.toFixed(4), unit: '' })),
    },
    {
      key: 'bridge',
      icon: '🌉',
      title: '最佳桥梁',
      desc: '连接不同圈子的关键人物，促进信息跨群体传播',
      titleClass: 'text-purple-300',
      rows: topStats.topBridge.map(u => ({ id: u.user_id, nickname: u.nickname, value: u.betweenness_centrality.toFixed(4), unit: '' })),
    },
    {
      key: 'connected',
      icon: '💬',
      title: '互动之王',
      desc: '互动消息总量最多的活跃成员',
      titleClass: 'text-cyan-300',
      rows: topStats.topConnected.map(u => ({ id: u.user_id, nickname: u.nickname, value: u.degree.toLocaleString(), unit: '条' })),
    },
  ] : [];

  const panelClass = 'bg-black/70 backdrop-blur-md border border-white/10 rounded-xl';

  return (
    <div className="h-screen bg-black text-white relative overflow-hidden">
      {/* Background, same as the landing page */}
      <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_center,var(--tw-gradient-stops))] from-slate-900 via-black to-black"></div>

      {/* Site nav */}
      <SiteNav className="absolute top-0 left-0 z-30" />

      {/* Page title and graph controls, under the nav */}
      <div className="absolute top-14 left-0 w-full z-20 px-3 md:px-6 pt-3 md:pt-4 flex justify-between items-start gap-3 pointer-events-none">
        <div className="min-w-0">
          <h1 className="text-xl md:text-3xl font-black tracking-tighter text-white">群聊引力场</h1>
          <p className="hidden md:block mt-1 text-sm text-gray-400 font-light">基于回复关系构建，节点大小代表连接数，颜色表示影响力</p>
        </div>

        <div className="flex flex-col gap-2 items-end pointer-events-auto shrink-0">
          <div className="flex gap-2 flex-wrap justify-end">
            {!isMobile && (
              <button onClick={() => setShowHelp(!showHelp)} className={pill(showHelp)}>
                帮助
              </button>
            )}
            <button onClick={() => setShowStats(!showStats)} className={pill(showStats)}>
              排行榜
            </button>
            <div className="flex rounded-full border border-white/10 bg-white/5 backdrop-blur-sm p-0.5" role="tablist" aria-label="布局">
              {([['circular', '圆形'], ['force', '力导向']] as const).map(([mode, label]) => (
                <button
                  key={mode}
                  role="tab"
                  aria-selected={layoutMode === mode}
                  onClick={() => setLayoutMode(mode)}
                  className={[
                    'px-3 py-1 md:py-1.5 rounded-full text-xs md:text-sm transition-colors',
                    layoutMode === mode ? 'bg-cyan-400/20 text-cyan-200' : 'text-gray-400 hover:text-white',
                  ].join(' ')}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
          <div className="flex gap-2 text-[11px] md:text-xs text-gray-500">
            <span className="px-3 py-1 bg-white/5 border border-white/10 rounded-full backdrop-blur-sm">
              节点<span className="font-mono font-bold text-cyan-300">{nodeCount}</span>
            </span>
            <span className="px-3 py-1 bg-white/5 border border-white/10 rounded-full backdrop-blur-sm">
              连接<span className="font-mono font-bold text-purple-300">{edgeCount}</span>
            </span>
          </div>
        </div>
      </div>

      {/* Mobile Notice */}
      {isMobile && showMobileNotice && (
        <div className={`absolute top-40 left-1/2 -translate-x-1/2 w-[90vw] max-w-sm p-4 z-30 ${panelClass}`}>
          <div className="flex items-start gap-3">
            <span className="text-2xl shrink-0">📱</span>
            <div className="flex-1 text-left">
              <h4 className="font-bold text-white mb-1">移动设备提示</h4>
              <p className="text-sm text-gray-400 leading-relaxed mb-3">
                此页面在大屏幕设备上体验更佳。移动端可用双指缩放和拖动操作。
              </p>
              <button
                onClick={() => setShowMobileNotice(false)}
                className="text-xs px-4 py-1.5 bg-white text-black rounded-full font-bold"
              >
                知道了
              </button>
            </div>
            <button
              onClick={() => setShowMobileNotice(false)}
              aria-label="关闭"
              className="text-gray-500 hover:text-white transition-colors text-xl leading-none"
            >
              ×
            </button>
          </div>
        </div>
      )}

      {/* Help Panel */}
      {showHelp && !isMobile && (
        <div className={`absolute top-44 left-6 w-80 p-5 z-20 ${panelClass}`}>
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-lg font-bold text-white">
              <span aria-hidden="true" className="mr-2">💡</span>使用指南
            </h3>
            <button onClick={() => setShowHelp(false)} aria-label="关闭" className="text-gray-500 hover:text-white transition-colors">✕</button>
          </div>

          <div className="space-y-3 text-sm">
            <div className="bg-white/5 border border-white/10 rounded-lg p-3">
              <div className="text-xs text-gray-500 uppercase tracking-wider mb-2">节点颜色（影响力）</div>
              <div className="h-2 rounded-full bg-linear-to-r from-[rgb(30,50,100)] via-[rgb(200,200,150)] to-[rgb(255,80,0)]"></div>
              <div className="flex justify-between mt-1.5 text-xs text-gray-400">
                <span>低</span><span>中</span><span>高</span>
              </div>
            </div>

            <div className="bg-white/5 border border-white/10 rounded-lg p-3">
              <div className="text-xs text-gray-500 uppercase tracking-wider mb-1">节点大小</div>
              <div className="text-xs text-gray-300">节点越大，说明该成员的互动连接越多</div>
            </div>

            <div className="bg-white/5 border border-white/10 rounded-lg p-3">
              <div className="text-xs text-gray-500 uppercase tracking-wider mb-1">交互操作</div>
              <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-xs text-gray-300">
                <span><span className="text-gray-500">拖动</span>移动视图</span>
                <span><span className="text-gray-500">滚轮</span>缩放</span>
                <span><span className="text-gray-500">悬停</span>查看详情</span>
                <span><span className="text-gray-500">点击</span>高亮关系网</span>
              </div>
            </div>

            <div className="bg-white/5 border border-white/10 rounded-lg p-3">
              <div className="text-xs text-gray-500 uppercase tracking-wider mb-1">过滤</div>
              <div className="text-xs text-gray-300">调整下方滑块可过滤弱连接，使图表更清晰</div>
            </div>
          </div>
        </div>
      )}

      {/* Filter Control */}
      <div className={`absolute bottom-4 md:bottom-8 left-1/2 -translate-x-1/2 w-[90vw] md:w-96 p-4 z-20 ${panelClass}`}>
        <div className="flex items-center justify-between mb-3">
          <span className="text-xs text-gray-500 uppercase tracking-wider">连接强度过滤</span>
          <span className="font-mono font-bold text-cyan-300">≥ {filterMinWeight}</span>
        </div>
        <input
          type="range"
          min="1"
          max="20"
          value={filterMinWeight}
          onChange={(e) => setFilterMinWeight(Number(e.target.value))}
          aria-label="连接强度过滤"
          className="graph-slider w-full h-1.5 rounded-full appearance-none cursor-pointer"
          style={{
            background: `linear-gradient(to right, #22d3ee 0%, #22d3ee ${sliderPct}%, rgba(255,255,255,0.1) ${sliderPct}%, rgba(255,255,255,0.1) 100%)`
          }}
        />
        <div className="flex justify-between mt-2 text-xs text-gray-500">
          <span>显示全部</span>
          <span>仅强连接</span>
        </div>
      </div>

      {/* Stats Panel */}
      {showStats && topStats && (
        <div className={`absolute top-36 md:top-44 right-3 md:right-6 w-[calc(100vw-1.5rem)] max-w-sm md:w-96 p-4 md:p-5 z-20 max-h-[calc(100vh-16rem)] md:max-h-[calc(100vh-20rem)] overflow-y-auto ${panelClass}`}>
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-lg font-bold text-white">
              <span aria-hidden="true" className="mr-2">📊</span>网络排行榜
            </h3>
            <button onClick={() => setShowStats(false)} aria-label="关闭" className="text-gray-500 hover:text-white transition-colors">✕</button>
          </div>

          <div className="space-y-4">
            {rankings.map(r => (
              <div key={r.key} className="bg-white/5 border border-white/10 rounded-xl p-3">
                <h4 className={`text-sm font-bold ${r.titleClass}`}>
                  <span aria-hidden="true" className="mr-1.5">{r.icon}</span>{r.title}
                </h4>
                <div className="text-xs text-gray-500 mt-0.5 mb-3">{r.desc}</div>
                <div className="space-y-1.5">
                  {r.rows.map((u, idx) => (
                    <button
                      key={u.id}
                      onClick={() => setSelectedNode(String(u.id))}
                      className={[
                        'w-full flex items-center gap-2 px-2 py-1.5 rounded-lg text-left transition-colors',
                        selectedNode === String(u.id) ? 'bg-cyan-400/15' : 'bg-black/20 hover:bg-white/10',
                      ].join(' ')}
                    >
                      <span className="w-5 text-center font-mono text-xs text-gray-500 shrink-0">{idx + 1}</span>
                      <UserAvatar userId={u.id} nickname={u.nickname} className="w-7 h-7 text-[10px]" />
                      <span className="flex-1 min-w-0 text-sm text-gray-200 truncate">{u.nickname}</span>
                      <span className={`font-mono text-xs font-bold shrink-0 ${r.titleClass}`}>
                        {u.value}{u.unit && <span className="ml-0.5 text-gray-500 font-normal">{u.unit}</span>}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            ))}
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

      <style>{`
        .graph-slider::-webkit-slider-thumb {
          appearance: none;
          width: 16px;
          height: 16px;
          background: #fff;
          border: 2px solid #22d3ee;
          border-radius: 50%;
          cursor: pointer;
        }
        .graph-slider::-moz-range-thumb {
          width: 14px;
          height: 14px;
          background: #fff;
          border: 2px solid #22d3ee;
          border-radius: 50%;
          cursor: pointer;
        }
      `}</style>
    </div>
  );
};

export default SocialGraph;
