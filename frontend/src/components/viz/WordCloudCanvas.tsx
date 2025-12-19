import { useEffect, useMemo, useRef, useState } from 'react';
import type { WordCloudItem } from '../../types/data';
import { TransformWrapper, TransformComponent } from "react-zoom-pan-pinch";
import { ZoomIn, ZoomOut, RotateCcw } from 'lucide-react';

const FONT_FAMILY =
  'system-ui, -apple-system, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif';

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

function rectsOverlap(a: { x: number; y: number; w: number; h: number }, b: { x: number; y: number; w: number; h: number }) {
  return a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
}

export default function WordCloudCanvas({
  items,
  seed,
  height = 360,
  maxWords = 800,
}: {
  items: WordCloudItem[];
  seed: string;
  height?: number;
  maxWords?: number;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [width, setWidth] = useState(0);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => {
      setWidth(el.clientWidth);
    });
    ro.observe(el);
    setWidth(el.clientWidth);
    return () => ro.disconnect();
  }, []);

  // Use a larger virtual coordinate system for dense packing
  const virtualScale = 4; // Compute at 4x resolution
  const virtualWidth = width * virtualScale;
  const virtualHeight = height * virtualScale;

  const placed = useMemo(() => {
    if (!items?.length || width <= 0 || height <= 0) return [];

    const prng = makeRng(hashStringToUint32(seed));
    const palette = ['#22d3ee', '#60a5fa', '#a78bfa', '#34d399', '#f472b6', '#fbbf24'];

    const sorted = [...items]
      .filter(w => w.term && w.count > 0)
      .sort((a, b) => b.count - a.count)
      .slice(0, maxWords);

    const maxCount = sorted[0]?.count ?? 1;

    // Adjusted font sizes for the larger virtual canvas
    // Effectively minFont=8, maxFont=48 on the visible canvas
    const minFont = 16;
    const maxFont = 96;
    const padding = 4; // Virtual padding

    const canvas = document.createElement('canvas');
    const ctx = canvas.getContext('2d');
    if (!ctx) return [];

    const placedWords: PlacedWord[] = [];
    const centerX = virtualWidth / 2;
    const centerY = virtualHeight / 2;

    for (let i = 0; i < sorted.length; i++) {
      const word = sorted[i];
      const weight = Math.sqrt(word.count / maxCount);
      const fontSize = Math.round(minFont + (maxFont - minFont) * weight);

      ctx.font = `${fontSize}px ${FONT_FAMILY}`;
      const metrics = ctx.measureText(word.term);
      const w = Math.ceil(metrics.width) + padding * 2;
      const h = Math.ceil(fontSize * 1.0) + padding * 2;

      const spin = (prng() * 2 - 1) * Math.PI;
      const maxAttempts = 500;

      let placedOne: PlacedWord | null = null;
      for (let attempt = 0; attempt < maxAttempts; attempt++) {
        const t = attempt / 4;
        const r = 5 * t;
        const angle = t + spin;

        const x = centerX + r * Math.cos(angle) - w / 2;
        const y = centerY + r * Math.sin(angle) - h / 2;

        if (x < 0 || y < 0 || x + w > virtualWidth || y + h > virtualHeight) continue;

        const rect = { x, y, w, h };

        let overlap = false;
        // Optimization: Check collisions from largest (first placed) to smallest
        for (let j = 0; j < placedWords.length; j++) {
          if (rectsOverlap(rect, placedWords[j])) {
            overlap = true;
            break;
          }
        }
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

      if (placedOne) placedWords.push(placedOne);
    }

    return placedWords;
  }, [items, seed, width, height, maxWords, virtualWidth, virtualHeight]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || width <= 0 || height <= 0) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    // Canvas size should match virtual size for high quality zoom
    canvas.width = virtualWidth;
    canvas.height = virtualHeight;
    // Display size is constrained by the container via CSS, but TransformComponent handles scale
    canvas.style.width = `${virtualWidth}px`;
    canvas.style.height = `${virtualHeight}px`;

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
    <div ref={containerRef} className="w-full relative group">
      {hasData && width > 0 && (
        <TransformWrapper
          initialScale={1 / virtualScale}
          minScale={0.5 / virtualScale}
          maxScale={4}
          centerOnInit={true}
          wheel={{ step: 0.1 }}
        >
          {({ zoomIn, zoomOut, resetTransform }) => (
            <>
              <div className="absolute top-2 right-2 z-10 flex flex-col gap-2 opacity-0 group-hover:opacity-100 transition-opacity duration-300">
                <button onClick={() => zoomIn()} className="p-1.5 bg-black/60 hover:bg-black/80 text-white rounded-md border border-white/10 backdrop-blur-sm" title="Zoom In">
                  <ZoomIn size={16} />
                </button>
                <button onClick={() => zoomOut()} className="p-1.5 bg-black/60 hover:bg-black/80 text-white rounded-md border border-white/10 backdrop-blur-sm" title="Zoom Out">
                  <ZoomOut size={16} />
                </button>
                <button onClick={() => resetTransform()} className="p-1.5 bg-black/60 hover:bg-black/80 text-white rounded-md border border-white/10 backdrop-blur-sm" title="Reset">
                  <RotateCcw size={16} />
                </button>
              </div>
              <div className="w-full overflow-hidden rounded-2xl border border-white/10 bg-black/30 cursor-grab active:cursor-grabbing" style={{ height: `${height}px` }}>
                <TransformComponent wrapperStyle={{ width: '100%', height: '100%' }}>
                  <canvas
                    ref={canvasRef}
                    role="img"
                    aria-label="Word cloud"
                  />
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
