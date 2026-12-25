import React, { useEffect, useMemo, useState, useRef } from 'react';
import ReactECharts from 'echarts-for-react';
import { useData } from '../contexts/DataContext';
import SiteNav from '../components/ui/SiteNav';
import UserAvatar from '../components/ui/UserAvatar';
import type { GraphLink } from '../types/data';

// Pairs who talk with each other this many times more than their activity explains stand out
const CLOSE = 1.5;
const LINE = '#6ea8c9';
const CLOSE_LINE = '#fbbf24';
const LISTED = 5;

// Long nicknames would run off the page around the circle
const shortName = (name: string, max: number) => ([...name].length > max ? `${[...name].slice(0, max - 1).join('')}…` : name);
const times = (affinity: number) => `${affinity.toFixed(1)}倍`;
const escapeHtml = (text: string) => text.replace(/[&<>"']/g, ch => `&#${ch.charCodeAt(0)};`);

const avatarUrl = (id: number) => `https://q1.qlogo.cn/g?b=qq&nk=${id}&s=100`;

/** The avatar once it has loaded, or null if it cannot be had in time. */
const loadAvatar = (url: string) => new Promise<HTMLImageElement | null>(resolve => {
  const img = new Image();
  img.onload = () => resolve(img);
  img.onerror = () => resolve(null);
  setTimeout(() => resolve(null), 6000);
  img.src = url;
});

/**
 * Fills a circle with an avatar; image symbols can only be square. The avatar host does not let
 * scripts read its pictures, so they cannot be cropped beforehand either. A symbol is drawn
 * from -1 to 1 and scaled to its size, hence the 2.
 */
const avatarFill = (img: HTMLImageElement) => ({
  image: img,
  repeat: 'no-repeat',
  x: -1,
  y: -1,
  scaleX: 2 / img.naturalWidth,
  scaleY: 2 / img.naturalHeight,
});

const SocialGraph: React.FC = () => {
  const { loadGraphData, graphData, isLoading, users } = useData();
  const [showStats, setShowStats] = useState(false);
  const [showHelp, setShowHelp] = useState(false);
  const [filterMinWeight, setFilterMinWeight] = useState(1);
  const [layoutMode, setLayoutMode] = useState<'force' | 'circular'>('circular');
  const [selected, setSelected] = useState<string[]>([]); // one member, or the two of a pair
  const [avatars, setAvatars] = useState<Map<number, HTMLImageElement>>(new Map());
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
  }, []);

  const network = useMemo(() => {
    if (!graphData) return null;
    const { nodes, edges } = graphData;
    const byWeight = [...edges].sort((a, b) => b.weight - a.weight);
    const byAffinity = edges
      .filter(e => (e.affinity ?? 0) >= CLOSE)
      .sort((a, b) => (b.affinity ?? 0) - (a.affinity ?? 0));
    return {
      nameOf: new Map(nodes.map(node => [node.id, users[node.id]?.nickname || node.name])),
      people: nodes
        .map(node => ({ ...node, total: node.sent + node.received }))
        .filter(node => node.total > 0)
        .sort((a, b) => b.total - a.total),
      byWeight,
      byAffinity,
      // At the far end of the slider, about a tenth of the pairs are left
      filterMax: Math.max(2, byWeight[Math.floor(byWeight.length * 0.1)]?.weight ?? 2),
    };
  }, [graphData, users]);

  // All at once, because every change to the chart restarts the force layout
  useEffect(() => {
    if (!network) return;
    let current = true;
    Promise.all(network.people.map(async ({ id }) => [id, await loadAvatar(users[id]?.avatar_data_url || avatarUrl(id))] as const))
      .then(loaded => {
        if (current) setAvatars(new Map(loaded.filter((entry): entry is [number, HTMLImageElement] => !!entry[1])));
      });
    return () => { current = false; };
  }, [network, users]);

  const option = useMemo(() => {
    if (!network) return {};

    const { nameOf, people, byWeight, byAffinity } = network;
    const shown = byWeight.filter(e => e.weight >= filterMinWeight);
    const linked = new Set(shown.flatMap(e => [e.source, e.target]));
    const maxTotal = people[0]?.total ?? 1;
    const maxWeight = byWeight[0]?.weight ?? 1;

    // With one member selected, their pairs stay lit; with two, only the pair they make
    const isLit = (e: GraphLink) => {
      const ends = [String(e.source), String(e.target)];
      return selected.length === 0 || selected.every(id => ends.includes(id));
    };
    const litNodes = new Set([...selected, ...shown.filter(isLit).flatMap(e => [String(e.source), String(e.target)])]);

    const partnerOf = (list: GraphLink[], id: number) => {
      const edge = list.find(e => e.source === id || e.target === id);
      return edge && nameOf.get(edge.source === id ? edge.target : edge.source);
    };

    const nodes = people.filter(node => linked.has(node.id)).map(node => {
      const id = String(node.id);
      const lit = selected.length === 0 || litNodes.has(id);
      const name = nameOf.get(node.id) ?? id;
      const avatar = avatars.get(node.id);
      return {
        id,
        name,
        value: node.total,
        sent: node.sent,
        received: node.received,
        most: partnerOf(byWeight, node.id),
        closest: partnerOf(byAffinity, node.id),
        symbol: 'circle',
        symbolSize: Math.max(isMobile ? 12 : 18, (isMobile ? 38 : 64) * Math.sqrt(node.total / maxTotal)),
        itemStyle: {
          color: avatar ? avatarFill(avatar) : '#0e7490',
          borderColor: selected.includes(id) ? '#fff' : 'rgba(255,255,255,0.35)',
          borderWidth: selected.includes(id) ? 2.5 : 1,
          opacity: lit ? 1 : 0.15,
        },
        tooltip: { show: lit },
        emphasis: { disabled: !lit },
        label: {
          show: true,
          fontSize: 11 + 4 * Math.sqrt(node.total / maxTotal),
          color: '#eee',
          textBorderColor: '#000',
          textBorderWidth: 2,
          opacity: lit ? 1 : 0.3,
        },
      };
    });

    const edges = shown.map(e => {
      const lit = isLit(e);
      const strength = Math.sqrt(e.weight / maxWeight);
      const close = (e.affinity ?? 0) >= CLOSE;
      return {
        source: String(e.source),
        target: String(e.target),
        value: e.weight,
        link: e,
        tooltip: { show: lit },
        emphasis: { disabled: !lit },
        lineStyle: {
          color: close ? CLOSE_LINE : LINE,
          width: 0.4 + 5 * strength,
          opacity: lit ? Math.min(0.9, 0.12 + 0.6 * strength + (close ? 0.2 : 0)) : 0.04,
        },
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
          const row = (label: string, value: string, color = '#fff') =>
            `<div style="margin: 4px 0;"><span style="color: #9ca3af;">${label}</span> <span style="color: ${color}; font-weight: bold;">${escapeHtml(value)}</span></div>`;
          if (params.dataType === 'node') {
            const node = params.data;
            return `
              <div style="padding: 12px; min-width: 180px;">
                <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 8px;">
                  <img src="${users[node.id]?.avatar_data_url || avatarUrl(node.id)}" style="width: 40px; height: 40px; border-radius: 50%; object-fit: cover;" onerror="this.style.display='none'"/>
                  <div style="font-weight: bold; font-size: 14px;">${escapeHtml(node.name)}</div>
                </div>
                ${row('回应别人', `${node.sent.toLocaleString()}次`, '#67e8f9')}
                ${row('被回应', `${node.received.toLocaleString()}次`, '#67e8f9')}
                ${node.most ? row('聊得最多', node.most) : ''}
                ${node.closest ? row('格外投缘', node.closest, CLOSE_LINE) : ''}
              </div>
            `;
          }
          if (params.dataType === 'edge') {
            const e: GraphLink = params.data.link;
            const a = nameOf.get(e.source) ?? '';
            const b = nameOf.get(e.target) ?? '';
            return `
              <div style="padding: 12px;">
                ${row('互动', `${e.weight.toLocaleString()}次`, '#67e8f9')}
                ${row(`${escapeHtml(a)} 回应 ${escapeHtml(b)}`, `${e.forward}次`)}
                ${row(`${escapeHtml(b)} 回应 ${escapeHtml(a)}`, `${e.back}次`)}
                ${(e.affinity ?? 0) >= CLOSE ? row('投缘程度', times(e.affinity ?? 0), CLOSE_LINE) : ''}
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
          top: isMobile ? 170 : 210,
          bottom: isMobile ? 200 : 250,
          left: isMobile ? 80 : 120,
          right: isMobile ? 80 : 120,
          data: nodes,
          links: edges,
          roam: true,
          draggable: true,
          label: {
            position: 'right',
            formatter: (params: { name: string }) => shortName(params.name, isMobile ? 5 : 9),
            color: '#eee',
            fontWeight: 'bold'
          },
          lineStyle: {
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
  }, [network, users, avatars, filterMinWeight, layoutMode, selected, isMobile]);


  // Handle node click: clicking the selected node again clears the highlight
  const onChartClick = (params: any) => {
    if (params.dataType === 'node') {
      const id = params.data.id;
      setSelected(selected.length === 1 && selected[0] === id ? [] : [id]);
    }
  };

  if (isLoading && !graphData) {
    return <div className="min-h-screen bg-black text-cyan-400 flex items-center justify-center animate-pulse">Loading Network...</div>;
  }

  const shownEdges = network?.byWeight.filter(e => e.weight >= filterMinWeight) ?? [];
  const nodeCount = new Set(shownEdges.flatMap(e => [e.source, e.target])).size;
  const filterMax = network?.filterMax ?? 2;
  const sliderPct = ((filterMinWeight - 1) / (filterMax - 1)) * 100;

  const pill = (active: boolean) => [
    'px-3 md:px-4 py-1.5 md:py-2 rounded-full text-xs md:text-sm border backdrop-blur-sm transition-colors',
    active
      ? 'bg-cyan-400/20 border-cyan-400/40 text-cyan-200'
      : 'bg-white/5 border-white/10 text-gray-400 hover:text-white hover:bg-white/10',
  ].join(' ');

  const pairRow = (e: GraphLink, value: string) => ({ ids: [e.source, e.target], value });
  const rankings = network ? [
    {
      key: 'partners',
      icon: '🤝',
      title: '最佳拍档',
      desc: '互动最多的两个人',
      titleClass: 'text-cyan-300',
      rows: network.byWeight.slice(0, LISTED).map(e => pairRow(e, `${e.weight.toLocaleString()}次`)),
    },
    {
      key: 'close',
      icon: '✨',
      title: '格外投缘',
      desc: '互动次数是按两人活跃程度估计的几倍',
      titleClass: 'text-amber-300',
      rows: network.byAffinity.slice(0, LISTED).map(e => pairRow(e, times(e.affinity ?? 0))),
    },
    {
      key: 'connected',
      icon: '💬',
      title: '互动之王',
      desc: '回应别人和被回应的总次数',
      titleClass: 'text-purple-300',
      rows: network.people.slice(0, LISTED).map(p => ({ ids: [p.id], value: `${p.total.toLocaleString()}次` })),
    },
  ].filter(r => r.rows.length > 0) : [];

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
          <p className="hidden md:block mt-1 text-sm text-gray-400 font-light">谁和谁常聊到一起；橙色的线是格外投缘的两个人</p>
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
              连接<span className="font-mono font-bold text-purple-300">{shownEdges.length}</span>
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
              <div className="text-xs text-gray-500 uppercase tracking-wider mb-1">连线</div>
              <div className="text-xs text-gray-300">越粗，互动越多；<span style={{ color: CLOSE_LINE }}>橙色</span>的两个人，比各自的活跃程度更亲近</div>
            </div>

            <div className="bg-white/5 border border-white/10 rounded-lg p-3">
              <div className="text-xs text-gray-500 uppercase tracking-wider mb-1">节点大小</div>
              <div className="text-xs text-gray-300">头像越大，回应别人和被回应的次数越多</div>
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
              <div className="text-xs text-gray-300">拖动下方滑块，只看互动较多的人</div>
            </div>
          </div>
        </div>
      )}

      {/* Filter Control */}
      <div className={`absolute bottom-4 md:bottom-8 left-1/2 -translate-x-1/2 w-[90vw] md:w-96 p-4 z-20 ${panelClass}`}>
        <div className="flex items-center justify-between mb-3">
          <span className="text-xs text-gray-500 uppercase tracking-wider">连接强度过滤</span>
          <span className="font-mono font-bold text-cyan-300">≥ {filterMinWeight}次</span>
        </div>
        <input
          type="range"
          min="1"
          max={filterMax}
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
      {showStats && network && (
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
                  {r.rows.map((row, idx) => {
                    const ids = row.ids.map(String);
                    const active = selected.length === ids.length && ids.every(id => selected.includes(id));
                    return (
                      <button
                        key={ids.join('-')}
                        onClick={() => {
                          setSelected(active ? [] : ids);
                          setFilterMinWeight(1); // a close pair may be below the filter
                        }}
                        className={[
                          'w-full flex items-center gap-2 px-2 py-1.5 rounded-lg text-left transition-colors',
                          active ? 'bg-cyan-400/15' : 'bg-black/20 hover:bg-white/10',
                        ].join(' ')}
                      >
                        <span className="w-5 text-center font-mono text-xs text-gray-500 shrink-0">{idx + 1}</span>
                        <span className="flex -space-x-2 shrink-0">
                          {row.ids.map(id => (
                            <UserAvatar key={id} userId={id} nickname={network.nameOf.get(id) ?? ''} avatarDataUrl={users[id]?.avatar_data_url} className="w-7 h-7 text-[10px]" />
                          ))}
                        </span>
                        <span className="flex-1 min-w-0 flex gap-1 text-sm text-gray-200">
                          {row.ids.map((id, i) => (
                            <React.Fragment key={id}>
                              {i > 0 && <span className="shrink-0 text-gray-500">和</span>}
                              <span className={(network.nameOf.get(id) ?? '').length <= 4 ? 'shrink-0' : 'truncate'}>{network.nameOf.get(id)}</span>
                            </React.Fragment>
                          ))}
                        </span>
                        <span className={`font-mono text-xs font-bold shrink-0 ${r.titleClass}`}>{row.value}</span>
                      </button>
                    );
                  })}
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
