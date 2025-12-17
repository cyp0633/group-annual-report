import { useEffect, useMemo, useRef, useState } from 'react';
import type { WordCloudItem } from '../../types/data';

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
  height = 240,
  maxWords = 70,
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

  const placed = useMemo(() => {
    if (!items?.length || width <= 0 || height <= 0) return [];

    const prng = makeRng(hashStringToUint32(seed));
    const palette = ['#22d3ee', '#60a5fa', '#a78bfa', '#34d399', '#f472b6', '#fbbf24'];

    const sorted = [...items]
      .filter(w => w.term && w.count > 0)
      .sort((a, b) => b.count - a.count)
      .slice(0, maxWords);

    const maxCount = sorted[0]?.count ?? 1;
    const minFont = 12;
    const maxFont = 56;
    const padding = 6;

    const canvas = document.createElement('canvas');
    const ctx = canvas.getContext('2d');
    if (!ctx) return [];

    const placedWords: PlacedWord[] = [];
    const centerX = width / 2;
    const centerY = height / 2;

    for (let i = 0; i < sorted.length; i++) {
      const word = sorted[i];
      const weight = Math.sqrt(word.count / maxCount);
      const fontSize = Math.round(minFont + (maxFont - minFont) * weight);

      ctx.font = `${fontSize}px ${FONT_FAMILY}`;
      const metrics = ctx.measureText(word.term);
      const w = Math.ceil(metrics.width) + padding * 2;
      const h = Math.ceil(fontSize * 1.15) + padding * 2;

      const spin = (prng() * 2 - 1) * Math.PI;
      const maxAttempts = 500;

      let placedOne: PlacedWord | null = null;
      for (let attempt = 0; attempt < maxAttempts; attempt++) {
        const t = attempt / 6;
        const r = 2 + 6 * t;
        const angle = t + spin;
        const x = centerX + r * Math.cos(angle) - w / 2;
        const y = centerY + r * Math.sin(angle) - h / 2;

        if (x < 0 || y < 0 || x + w > width || y + h > height) continue;

        const rect = { x, y, w, h };
        if (placedWords.some(p => rectsOverlap(rect, p))) continue;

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
  }, [items, seed, width, height, maxWords]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || width <= 0 || height <= 0) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.floor(width * dpr);
    canvas.height = Math.floor(height * dpr);
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    ctx.clearRect(0, 0, width, height);

    ctx.fillStyle = 'rgba(255,255,255,0.02)';
    ctx.fillRect(0, 0, width, height);

    for (const w of placed) {
      ctx.font = `${w.fontSize}px ${FONT_FAMILY}`;
      ctx.fillStyle = w.color;
      ctx.globalAlpha = 0.9;
      ctx.textBaseline = 'top';
      ctx.fillText(w.term, w.x + 6, w.y + 6);
    }
    ctx.globalAlpha = 1;
  }, [placed, width, height]);

  const hasData = items && items.length > 0;

  return (
    <div ref={containerRef} className="w-full">
      <canvas
        ref={canvasRef}
        className="w-full rounded-2xl border border-white/10 bg-black/30"
        role="img"
        aria-label="Word cloud"
      />
      {!hasData && (
        <div className="text-xs text-gray-500 text-center mt-2">暂无足够文本生成词云</div>
      )}
    </div>
  );
}
