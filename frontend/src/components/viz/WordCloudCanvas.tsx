import { useEffect, useMemo, useRef, useState } from 'react';
import type { WordCloudItem } from '../../types/data';
import { TransformWrapper, TransformComponent } from "react-zoom-pan-pinch";
import { ZoomIn, ZoomOut, RotateCcw } from 'lucide-react';

const FONT_FAMILY =
  'system-ui, -apple-system, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif';

const padding = 6; // around each word, in virtual pixels

type PlacedWord = {
  term: string;
  count: number;
  fontSize: number;
  x: number;
  y: number;
  w: number;
  h: number;
  color: string;
};

function hashStringToUint32(input: string): number {
  let hash = 2166136261;
  for (let i = 0; i < input.length; i++) {
    hash ^= input.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  return hash >>> 0;
}

function makeRng(seed: number) {
  let state = seed >>> 0;
  return () => {
    state ^= state << 13;
    state ^= state >>> 17;
    state ^= state << 5;
    return (state >>> 0) / 4294967296;
  };
}

/** Width of a text at 100px. Extensions may forbid the canvas; then a guess has to do. */
function makeMeasure(): (text: string) => number {
  const ctx = document.createElement('canvas').getContext('2d');
  if (ctx) ctx.font = `100px ${FONT_FAMILY}`;
  return text => ctx?.measureText(text).width || [...text].reduce((sum, c) => sum + (c.charCodeAt(0) < 0x2e80 ? 60 : 100), 0);
}

function rectsOverlap(a: { x: number; y: number; w: number; h: number }, b: { x: number; y: number; w: number; h: number }) {
  return a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
}

export default function WordCloudCanvas({
  items,
  seed,
  maxWords = 800,
  still = false,
}: {
  items: WordCloudItem[];
  seed: string;
  maxWords?: number;
  still?: boolean; // for a picture: drawn at once, without zooming
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [width, setWidth] = useState(0);
  const [near, setNear] = useState(still);
  const [zoomed, setZoomed] = useState(false);
  const height = width < 640 ? 260 : 340;

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => {
      setWidth(el.clientWidth);
    });
    ro.observe(el);
    setWidth(el.clientWidth);
    if (still) return () => ro.disconnect();
    // A page may hold twelve clouds of 800 words: draw only those close to the screen.
    // Several notices may arrive at once; the last one is current.
    const io = new IntersectionObserver(entries => setNear(entries[entries.length - 1].isIntersecting), { rootMargin: '600px 0px' });
    io.observe(el);
    return () => {
      ro.disconnect();
      io.disconnect();
    };
  }, [still]);

  // Use a larger virtual coordinate system for dense packing
  const virtualScale = 4; // Compute at 4x resolution
  const virtualWidth = width * virtualScale;
  const virtualHeight = height * virtualScale;

  const placed = useMemo(() => {
    if (!near || !items?.length || width <= 0) return [];

    const prng = makeRng(hashStringToUint32(seed));
    const palette = ['#22d3ee', '#60a5fa', '#a78bfa', '#34d399', '#f472b6', '#fbbf24'];

    const sorted = items
      .map(w => ({ ...w, weight: w.weight ?? w.count }))
      .filter(w => w.term && w.weight > 0)
      .sort((a, b) => b.weight - a.weight)
      .slice(0, maxWords);

    const maxWeight = sorted[0]?.weight ?? 1;

    const measure = makeMeasure();

    // Size the words so that together they fill the box, whether there are 80 of them or 800.
    const sizeOf = (weight: number) => 0.2 + 0.8 * Math.sqrt(weight / maxWeight);
    const area = sorted.reduce((sum, w) => sum + measure(w.term) * 100 * sizeOf(w.weight) ** 2, 0);
    const maxFont = Math.min(virtualHeight / 4, 100 * Math.sqrt((virtualWidth * virtualHeight * 0.62) / area));

    const placedWords: PlacedWord[] = [];
    // Words by the 128px squares they touch, so that each is compared with its neighbours only
    const cells = new Map<number, PlacedWord[]>();
    const cellsOf = (r: { x: number; y: number; w: number; h: number }) => {
      const list: number[] = [];
      for (let cy = r.y >> 7; cy <= (r.y + r.h) >> 7; cy++) {
        for (let cx = r.x >> 7; cx <= (r.x + r.w) >> 7; cx++) list.push(cy * 1000 + cx);
      }
      return list;
    };
    const centerX = virtualWidth / 2;
    const centerY = virtualHeight / 2;

    for (let i = 0; i < sorted.length; i++) {
      const word = sorted[i];
      const fontSize = Math.max(16, Math.round(maxFont * sizeOf(word.weight)));

      const w = Math.ceil(measure(word.term) * fontSize / 100) + padding * 2;
      const h = Math.ceil(fontSize * 1.0) + padding * 2;

      const spin = (prng() * 2 - 1) * Math.PI;
      const maxAttempts = 1500;

      let placedOne: PlacedWord | null = null;
      for (let attempt = 0; attempt < maxAttempts; attempt++) {
        // A spiral as wide as the box, reaching past its corners at the end
        const r = Math.sqrt(attempt / maxAttempts) * 1.42;
        const angle = attempt * 2.4 + spin;

        const x = centerX + r * centerX * Math.cos(angle) - w / 2;
        const y = centerY + r * centerY * Math.sin(angle) - h / 2;

        if (x < 0 || y < 0 || x + w > virtualWidth || y + h > virtualHeight) continue;

        const rect = { x, y, w, h };

        const overlap = cellsOf(rect).some(c => cells.get(c)?.some(other => rectsOverlap(rect, other)));
        if (overlap) continue;

        placedOne = {
          term: word.term,
          count: word.count,
          fontSize,
          x,
          y,
          w,
          h,
          color: palette[Math.floor(prng() * palette.length)],
        };
        break;
      }

      if (placedOne) {
        const word = placedOne;
        placedWords.push(word);
        cellsOf(word).forEach(c => cells.set(c, [...(cells.get(c) ?? []), word]));
      }
    }

    return placedWords;
  }, [near, items, seed, width, maxWords, virtualWidth, virtualHeight]);

  // Only the shared picture is drawn on a canvas. On the page the words are SVG text: some browsers show an empty canvas.
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || width <= 0 || height <= 0) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    canvas.width = virtualWidth;
    canvas.height = virtualHeight;
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;

    ctx.clearRect(0, 0, virtualWidth, virtualHeight);

    // Dark background for the canvas itself
    ctx.fillStyle = 'rgba(0,0,0,0)';
    ctx.fillRect(0, 0, virtualWidth, virtualHeight);

    for (const w of placed) {
      ctx.font = `${w.fontSize}px ${FONT_FAMILY}`;
      ctx.fillStyle = w.color;
      ctx.globalAlpha = 0.9;
      ctx.textBaseline = 'top';
      ctx.fillText(w.term, w.x + 2, w.y + 2);
    }
    ctx.globalAlpha = 1;
  }, [placed, virtualWidth, virtualHeight, width, height]);

  const hasData = items && items.length > 0;

  return (
    <div ref={containerRef} className="w-full relative group" style={hasData ? { height } : undefined}>
      {hasData && still && <canvas ref={canvasRef} />}

      {hasData && !still && near && width > 0 && (
        <TransformWrapper
          initialScale={1}
          minScale={0.5}
          maxScale={16}
          centerOnInit={true}
          // At rest, scrolling and swiping belong to the page; pinch, Ctrl + wheel or the buttons zoom.
          wheel={{ step: 0.1, wheelDisabled: true }}
          panning={{ disabled: !zoomed }}
          onTransformed={(_, { scale }) => setZoomed(scale > 1.05)}
        >
          {({ zoomIn, zoomOut, resetTransform }) => (
            <>
              <div className="absolute top-2 right-2 z-10 flex flex-col gap-2 opacity-0 group-hover:opacity-100 transition-opacity duration-300">
                <button onClick={() => zoomIn()} className="p-1.5 bg-black/60 hover:bg-black/80 text-white rounded-md border border-white/10 backdrop-blur-sm" aria-label="放大">
                  <ZoomIn size={16} />
                </button>
                <button onClick={() => zoomOut()} className="p-1.5 bg-black/60 hover:bg-black/80 text-white rounded-md border border-white/10 backdrop-blur-sm" aria-label="缩小">
                  <ZoomOut size={16} />
                </button>
                <button onClick={() => resetTransform()} className="p-1.5 bg-black/60 hover:bg-black/80 text-white rounded-md border border-white/10 backdrop-blur-sm" aria-label="还原">
                  <RotateCcw size={16} />
                </button>
              </div>
              <div className={`w-full overflow-hidden ${zoomed ? 'cursor-grab active:cursor-grabbing' : ''}`} style={{ height: `${height}px` }}>
                <TransformComponent wrapperStyle={{ width: '100%', height: '100%' }}>
                  <svg
                    width={width} height={height} viewBox={`0 0 ${virtualWidth} ${virtualHeight}`}
                    role="img" aria-label={`词云：${items.slice(0, 20).map(w => w.term).join('、')}`}
                    fontFamily={FONT_FAMILY} fillOpacity={0.9} className="pointer-events-none select-none"
                  >
                    {placed.map(w => (
                      <text key={w.term} x={w.x + padding} y={w.y + padding + w.fontSize * 0.86} fontSize={w.fontSize} fill={w.color}>{w.term}</text>
                    ))}
                  </svg>
                </TransformComponent>
              </div>
            </>
          )}
        </TransformWrapper>
      )}

      {!hasData && (
        <div className="text-xs text-gray-500 text-center mt-2 h-[240px] flex items-center justify-center border border-white/5 rounded-2xl bg-black/30">
          暂无足够文本生成词云
        </div>
      )}
    </div>
  );
}
