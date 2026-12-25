import { createContext, useEffect, useMemo, useState } from 'react';
import type { HomeTopics, TopicStar } from '../types/topics';

const EDGE = 20;
const TRIES = 80;
const GAP = 26; // px at least between two constellations
const LABEL = 26;

export interface StarPoint {
  star: TopicStar;
  x: number;
  y: number;
  r: number;
  bright: boolean; // belongs to a constellation or is a highlight
}

export interface Figure { id: string; title: string; box: Box; lines: Array<[Point, Point]> }

interface Box { left: number; top: number; width: number; height: number }

export const hashToUnit = (key: string) => {
  let h = 2166136261;
  for (let i = 0; i < key.length; i += 1) h = Math.imul(h ^ key.charCodeAt(i), 16777619);
  // Without the mixing, ids that differ in the last digit end up side by side
  h = Math.imul(h ^ (h >>> 16), 2246822507);
  h = Math.imul(h ^ (h >>> 13), 3266489909);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296; // [0,1)
};

type Point = [number, number];
const apart = (a: Point, b: Point) => Math.hypot(a[0] - b[0], a[1] - b[1]);

/** Spread one star per key over the box, each as far from the others as a few tries allow. */
const scatter = (keys: string[], box: Box): Point[] => {
  const placed: Point[] = [];
  keys.forEach(key => {
    const tries = Array.from({ length: 8 }, (_, i): Point => [box.left + hashToUnit(`${key}x${i}`) * box.width, box.top + hashToUnit(`${key}y${i}`) * box.height]);
    const room = (p: Point) => Math.min(Infinity, ...placed.map(q => apart(p, q)));
    placed.push(tries.reduce((best, p) => (room(p) > room(best) ? p : best)));
  });
  return placed;
};

/** The shortest lines that join all the stars. */
const join = (points: Point[]): Array<[Point, Point]> => {
  const lines: Array<[Point, Point]> = [];
  const open = points.slice(1);
  const joined = points.slice(0, 1);
  while (open.length) {
    const [from, to] = joined.flatMap(a => open.map((b): [Point, Point] => [a, b])).reduce((best, l) => (apart(...l) < apart(...best) ? l : best));
    lines.push([from, to]);
    joined.push(to);
    open.splice(open.indexOf(to), 1);
  }
  return lines;
};

/**
 * Strew the constellations over the sky, in all sizes and with no pattern, only not on top of
 * each other. The first of `ids` tend to the top; one that finds no room is left out.
 */
const placeBoxes = (ids: string[], width: number, height: number): Map<string, Box> => {
  const placed = new Map<string, Box>();
  const turn = (n: number) => height * ((n + 0.5) / ids.length) ** 1.4; // closer together at the top
  ids.forEach((id, n) => {
    const reach = Math.max((turn(n + 1) - turn(n)) * 1.3, 420); // how far from its turn it may end up
    const w = Math.min(150 + hashToUnit(`${id}w`) ** 1.5 * 240, width * 0.62);
    const h = w * (0.45 + hashToUnit(`${id}h`) * 0.65);
    for (let i = 0; i < TRIES; i += 1) {
      const top = turn(n) - h / 2 + (hashToUnit(`${id}top${i}`) - 0.5) * 2 * reach;
      const left = EDGE + hashToUnit(`${id}left${i}`) * (width - w - 2 * EDGE);
      const free = [...placed.values()].every(b => (
        left > b.left + b.width + GAP || left + w + GAP < b.left || top > b.top + b.height + LABEL + GAP || top + h + LABEL + GAP < b.top
      ));
      if (free && top > EDGE && top + h + LABEL < height - EDGE) {
        placed.set(id, { left, top, width: w, height: h });
        return;
      }
    }
  });
  return placed;
};

const radiusOf = ({ messages, storyline }: TopicStar) => {
  const size = Math.sqrt(messages) * 1.6;
  return (storyline ? Math.min(Math.max(size, 6), 16) : Math.min(Math.max(size, 4), 28)) / 2;
};

export interface Sky {
  box: HTMLElement; // what the places are relative to
  width: number;
  height: number;
  points: StarPoint[];
  figures: Figure[];
}

/** The sky behind the page, for the glass in front of it. */
export const SkyContext = createContext<Sky | null>(null);

/** Gives every star its place in the box, which may not be there yet. */
export function useSky(sky: HomeTopics | null, box: HTMLElement | null): Sky | null {
  const [size, setSize] = useState<{ width: number; height: number } | null>(null);

  useEffect(() => {
    if (!box) return;
    const observer = new ResizeObserver(([entry]) => setSize({ width: Math.round(entry.contentRect.width), height: Math.round(entry.contentRect.height) }));
    observer.observe(box);
    return () => observer.disconnect();
  }, [box]);

  return useMemo(() => {
    if (!box || !size || !sky?.stars.length) return null;
    const boxes = placeBoxes(sky.constellations.map(c => c.id), size.width, size.height);
    const place = new Map<string, Point>();
    const drawn = sky.constellations.flatMap(({ id, title }) => {
      const b = boxes.get(id);
      if (!b) return [];
      const stars = sky.stars.filter(s => s.storyline === id);
      const at = scatter(stars.map(s => s.id), b);
      stars.forEach((s, i) => place.set(s.id, at[i]));
      return [{ id, title, box: b, lines: join(at) }];
    });
    const times = sky.stars.map(s => new Date(`${s.day}T12:00:00`).getTime());
    const first = Math.min(...times);
    const span = Math.max(...times) - first || 1;
    const data = sky.stars.flatMap((star, i): StarPoint[] => {
      const own = place.get(star.id);
      if (!own && star.storyline) return [];
      const [x, y] = own ?? [EDGE + ((times[i] - first) / span) * (size.width - 2 * EDGE), EDGE + hashToUnit(star.id) * (size.height - 2 * EDGE)];
      return [{ star, x: Math.round(x * 10) / 10, y: Math.round(y * 10) / 10, r: radiusOf(star), bright: star.highlight || !!own }];
    });
    return { ...size, box, points: data, figures: drawn };
  }, [sky, box, size]);
}
